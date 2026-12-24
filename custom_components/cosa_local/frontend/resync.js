/* A write without confirmation locks the settings until the thermostat has told its state. This asks it to. */
import { noticeBox } from './components.js';
import { h } from './dom.js';
import { reportFailure } from './failures.js';

export class Resync {
  static TIMING = { limit: 60000, pause: 1500 };

  #panel;
  #run = null;
  #failed = false;
  #cannotAsk = false; // an entry of the old setup method: it cannot log in again by itself

  constructor(panel) {
    this.#panel = panel;
  }

  get isRunning() {
    return this.#run !== null;
  }

  forget() {
    this.#run = null;
    this.#failed = false;
    this.#cannotAsk = false;
  }

  async start() {
    const panel = this.#panel;
    if (this.#run || panel.busy || !panel.admin || !panel.entry) return;
    const visit = panel.epoch;
    const run = { until: Date.now() + Resync.TIMING.limit };
    const isActive = () => this.#run === run && panel.isCurrent(visit);
    this.#run = run;
    this.#failed = false;
    this.#cannotAsk = false;
    panel.render();
    const asked = await this.#ask();
    while (isActive()) {
      await panel.readAgain(visit);
      if (!isActive()) break;
      if (panel.view?.status?.pending_write !== true && panel.view?.available) break;
      if (!asked || Date.now() > run.until) {
        this.#failed = true;
        break;
      }
      await new Promise(done => setTimeout(done, Resync.TIMING.pause));
    }
    if (this.#run !== run) return;
    this.#run = null;
    if (!panel.isCurrent(visit)) return;
    panel.feedback.settle();
    panel.render();
    if (this.#failed) panel.shadowRoot.getElementById('pendingNotice')?.scrollIntoView({ block: 'nearest' });
  }

  // False: nobody can ask the thermostat now, reading again is all there is.
  async #ask() {
    try {
      await this.#panel.read({ type: 'cosa_local/resync', entry_id: this.#panel.entry });
      return true;
    } catch (error) {
      if (error?.code === 'not_needed') return true;
      reportFailure('asking the thermostat', error);
      this.#cannotAsk = error?.code === 'approval_required';
      return false;
    }
  }

  // ---- drawing

  button(id) {
    const { resync, resyncing } = this.#panel.t.pending;
    return h('button.primary', {
      id,
      disabled: this.#panel.busy || this.isRunning,
      'aria-busy': this.isRunning ? 'true' : undefined,
      onclick: () => void this.start(),
    }, this.isRunning ? resyncing : resync);
  }

  #text() {
    const { pending } = this.#panel.t;
    if (this.isRunning) return pending.reconnecting;
    if (this.#isOffline()) return pending.offline;
    return this.#failed ? this.#failure() : pending.body;
  }

  #isOffline() {
    return !this.isRunning && this.#panel.view?.status?.connected !== true;
  }

  /** Why the settings are locked, inside the message about the command that was not confirmed. */
  explanation() {
    return h('div', { id: 'pendingNotice' }, h('p', { id: 'lockReason' }, this.#text()));
  }

  notice() {
    if (!this.#panel.isPending()) return null;
    return noticeBox('warn', 'timer', { id: 'pendingNotice' },
      h('b.bannerTitle', null, this.#panel.t.pending.title),
      h('p', { id: 'lockReason' }, this.#text()),
      !this.#isOffline() && this.button('resync'));
  }

  #failure() {
    const { cannotAsk, noAnswer } = this.#panel.t.pending;
    return this.#cannotAsk ? cannotAsk : noAnswer;
  }

  /** Read out by a screen reader: [politely, at once]. */
  spoken() {
    const { reconnecting } = this.#panel.t.pending;
    return [this.isRunning ? reconnecting : '', this.#failed && this.#panel.isPending() ? this.#failure() : ''];
  }
}
