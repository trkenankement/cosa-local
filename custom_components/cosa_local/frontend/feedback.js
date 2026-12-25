/* What became of the last command: 'busy' and 'ok' for a moment at the control that was used, 'error' until it is
   closed or no longer true. A place for messages in a tab is called a slot. */
import { h } from './dom.js';
import { glyph } from './icons.js';

const SUCCESS_SHOWN = 3000;
const LONG_WAIT = 5; // seconds until the message says what it is waiting for
const NOTHING_SENT = ['stale', 'cosa_unavailable']; // only then trying again cannot send a command twice
const OPEN_QUESTIONS = ['unconfirmed', 'lost']; // sent, but nobody knows yet whether it was applied
const ABOUT_THE_STATE = ['not_applied', 'half_applied']; // no longer true once somebody changes the thermostat

export class Feedback {
  current = null;
  #panel;
  #timer;
  #isInCard = false; // the card about the missing thermostat tells it
  #drawnInSlot = false;

  constructor(panel) {
    this.#panel = panel;
  }

  say(tone, text, where = {}) {
    clearTimeout(this.#timer);
    this.current = { tab: this.#panel.tab, ...where, tone, text, reveal: tone === 'error' };
    if (tone === 'busy') this.#count(this.current, 0);
  }

  /** Shows how long the thermostat has been taking. */
  #count(said, seconds) {
    said.seconds = seconds;
    this.#timer = setTimeout(() => {
      if (this.current !== said) return;
      this.#count(said, seconds + 1);
      if (seconds + 1 >= LONG_WAIT) this.#panel.render();
    }, 1000);
  }

  /** What to say while a command is under way: ``short`` at first, later what it is waiting for. */
  waitText(short) {
    const { seconds = 0 } = this.current ?? {};
    return seconds < LONG_WAIT ? short : this.#panel.t.result.waiting(seconds);
  }

  drop() {
    clearTimeout(this.#timer);
    this.current = null;
  }

  dropSuccess() {
    if (this.current?.tone === 'ok') this.drop();
  }

  dropAt(slot) {
    if (this.current?.slot === slot) this.drop();
  }

  isBusyWith(button) {
    return Boolean(button) && this.current?.tone === 'busy' && this.current.button === button;
  }

  isSaving(operation) {
    return this.current?.tone === 'busy' && this.current.operation === operation;
  }

  succeed(text, command) {
    if (command.tab !== this.#panel.tab) {
      this.drop();
      return;
    }
    this.say('ok', text, { ...command, state: settingsOf(this.#panel.view) });
    this.#timer = setTimeout(() => {
      this.drop();
      this.#panel.render();
    }, SUCCESS_SHOWN);
  }

  fail(reported, command, answer) {
    const { t: { result }, view, format } = this.#panel;
    const half = this.#panel.isPending() || !view?.available || !view.control ? null : command.half?.(view) ?? null;
    const code = half === null || reported === 'stale' ? reported : 'half_applied';
    const text = result[code](result.subject[command.operation], format.celsius(half));
    // Some targets take two commands: with the first one applied, or the state unknown, something may have been sent.
    const nothingSent = NOTHING_SENT.includes(answer) && !['unconfirmed', 'half_applied'].includes(code)
      && view?.program_revision !== undefined && !(command.half && !view.available);
    const draftKept = command.operation === 'program' && this.#panel.draft.isDirty();
    this.say('error', draftKept ? `${text} ${result.draftKept}` : text, {
      ...command,
      code,
      canRetry: nothingSent && Boolean(command.retry),
      state: stateFor(command.operation, view),
      wanted: code === 'conflict' ? null : command.wanted, // for the user to check, whatever program the device has
    });
  }

  /** After each read: a success goes when the state moves on. An error goes when the wanted state is there after all
      or somebody has changed the thermostat since, and an open question gets its answer. */
  settle() {
    const { view } = this.#panel;
    const said = this.current;
    if (said?.tone === 'ok' && said.state !== settingsOf(view)) {
      this.drop();
      return;
    }
    if (said?.tone !== 'error' || !said.wanted || !view?.available || !view.control || this.#panel.isPending()) return;
    const open = OPEN_QUESTIONS.includes(said.code);
    if (said.wanted(view)) {
      if (open) this.succeed(said.okText, said);
      else this.drop();
    } else if (open) {
      this.fail('not_applied', said);
      this.current.reveal = false; // no jump: the user may be reading elsewhere
    } else if (ABOUT_THE_STATE.includes(said.code)) {
      const state = stateFor(said.operation, view);
      said.state ||= state; // it was not known yet
      if (said.state !== state) this.drop();
    }
  }

  // ---- drawing

  beginDrawing() {
    this.#drawnInSlot = false;
    this.#isInCard = false;
  }

  /** The message that belongs to a control; to be drawn right after it. ``help`` is added to an error. */
  at(slot, help) {
    if (this.current?.slot !== slot || this.current.tab !== this.#panel.tab || !this.#isShown()) return null;
    this.#drawnInSlot = true;
    return this.#box(true, help);
  }

  /** For the card that stands in place of the controls: what became of the last command, so that one box says it all.
      ``note``: what the card adds, unless the message says it too. */
  inCard(note) {
    this.#isInCard = true;
    const said = this.current;
    if (said?.tone === 'error' && said.tab === this.#panel.tab) return [h('p', { id: 'lastError' }, said.text), !said.text.includes(note) && noteLine(note)];
    return [this.#panel.isPending() && this.#panel.resync.explanation(), noteLine(note)];
  }

  /** There is an error at this place in the tab. */
  isErrorAt(slot) {
    const said = this.current;
    return said?.tone === 'error' && said.slot === slot && said.tab === this.#panel.tab;
  }

  /** The message above the tab, when its control is not on screen. */
  aboveTab() {
    const isInCard = this.#isInCard && this.current?.tone === 'error';
    return this.current && !isInCard && !this.#drawnInSlot && this.#isShown() ? this.#box(false) : null;
  }

  /** Whether a box on the page already says why the settings are locked. */
  isExplained() {
    return this.#isInCard || this.explainsPending();
  }

  /** Whether the message at the control also explains the lock and offers to ask the thermostat: one box, one button. */
  explainsPending() {
    return this.#drawnInSlot && this.current?.tone === 'error'
      && ['unconfirmed', 'conflict'].includes(this.current.code) && this.#panel.isPending();
  }

  /** Read out by a screen reader: [politely, at once]. */
  spoken() {
    const said = this.current;
    if (!said) return ['', ''];
    if (said.tone === 'error') return ['', said.text];
    if (said.tone === 'busy' && said.seconds >= LONG_WAIT) return [this.#panel.t.result.waitingLong, '']; // not every second
    return [said.tab === this.#panel.tab ? said.text : '', ''];
  }

  revealError() {
    if (!this.current?.reveal) return;
    this.current.reveal = false;
    this.#panel.shadowRoot.getElementById('panelStatus')?.scrollIntoView({ block: 'nearest' });
  }

  #isShown() {
    const { tone, quiet, tab, code } = this.current;
    if (tone === 'busy' && quiet) return false;
    if (tab === this.#panel.tab) return true;
    // On other tabs only errors, and not what the notice about the unconfirmed setting says anyway.
    return tone === 'error' && !(code === 'unconfirmed' && this.#panel.isPending());
  }

  #box(atControl, help) {
    const { tone, text } = this.current;
    if (tone !== 'error') {
      return h('div.status', { id: 'panelStatus', class: tone, 'aria-hidden': 'true' },
        tone === 'ok' && glyph('check'), h('span.statusText', null, tone === 'busy' ? this.waitText(text) : text));
    }
    const { close } = this.#panel.t.result;
    const { resync } = this.#panel;
    return h('div.status', { id: 'panelStatus', class: tone },
      glyph('info'),
      h('div.messageBody', null,
        h('span.statusText', null, text),
        atControl && this.explainsPending() ? [resync.explanation(), resync.button('resync-here')] : this.#retryButton(),
        help),
      h('button.round.statusClose', {
        id: 'status-close', 'aria-label': close, title: close, onclick: () => this.#close(),
      }, glyph('close')));
  }

  #retryButton() {
    const { canRetry, retry, operation, value } = this.current;
    const { tryAgain, tryAgainWith } = this.#panel.t.common;
    const isUseless = operation === 'program' && !this.#panel.draft.canSave(); // compare first, or the draft is gone
    if (!canRetry || isUseless || this.#panel.isPending()) return null;
    return h('button', {
      id: 'status-retry', disabled: !this.#panel.commands.isPossible(), onclick: () => void retry(),
    }, value ? tryAgainWith(value) : tryAgain);
  }

  #close() {
    this.drop();
    this.#panel.render();
  }
}

const noteLine = note => note && h('p', null, note);

/** What a failed command was about. */
function stateFor(operation, view) {
  if (!view?.available || !view.control) return '';
  const { mode, rows, profiles, pid, control: { option, target, duration, detection } } = view;
  const running = [mode, option, target, profiles.custom];
  return JSON.stringify({
    program: rows, temperature: profiles, window_detection: detection, window_duration: duration, pid_window: pid,
  }[operation] ?? running);
}

/** The settings a user can change, without readings such as the room temperature. */
function settingsOf(view) {
  const control = view?.available && view.control;
  if (!control) return '';
  const { option, target, duration, detection, ventilation } = control;
  return JSON.stringify([view.mode, view.rows, view.profiles, view.pid, option, target, duration, detection, ventilation]);
}
