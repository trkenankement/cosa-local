/* What became of the last command: 'busy' and 'ok' for a moment at the control that was used, 'error' until it is
   closed or no longer true. A place for messages in a tab is called a slot. */
import { h } from './dom.js';
import { glyph } from './icons.js';

const SUCCESS_SHOWN = 3000;
const OPEN_QUESTIONS = ['unconfirmed', 'lost']; // sent, but nobody knows yet whether it was applied

export class Feedback {
  current = null;
  #panel;
  #timer;
  #drawnInSlot = false;

  constructor(panel) {
    this.#panel = panel;
  }

  say(tone, text, where = {}) {
    clearTimeout(this.#timer);
    this.current = { tab: this.#panel.tab, ...where, tone, text, reveal: tone === 'error' };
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

  fail(reported, command) {
    const { t: { result }, view, format } = this.#panel;
    const half = this.#panel.isPending() || !view?.available || !view.control ? null : command.half?.(view) ?? null;
    const code = half === null || reported === 'stale' ? reported : 'half_applied';
    const text = result[code](result.subject[command.operation], format.celsius(half));
    const draftKept = command.operation === 'program' && this.#panel.draft.isDirty();
    this.say('error', draftKept ? `${text} ${result.draftKept}` : text, {
      ...command,
      code,
      wanted: code === 'conflict' ? null : command.wanted, // for the user to check, whatever program the device has
    });
  }

  /** After each read: a success goes when the state moves on. An error goes when the wanted state is there after all,
      and an open question gets its answer. */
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
    }
  }

  // ---- drawing

  beginDrawing() {
    this.#drawnInSlot = false;
  }

  /** The message that belongs to a control; to be drawn right after it. */
  at(slot) {
    if (this.current?.slot !== slot || this.current.tab !== this.#panel.tab || !this.#isShown()) return null;
    this.#drawnInSlot = true;
    return this.#box(true);
  }

  /** The message above the tab, when its control is not on screen. */
  aboveTab() {
    return this.current && !this.#drawnInSlot && this.#isShown() ? this.#box(false) : null;
  }

  /** Whether the message at the control already offers to ask the thermostat. */
  offersResync() {
    return this.#drawnInSlot && this.current?.tone === 'error'
      && ['unconfirmed', 'conflict'].includes(this.current.code) && this.#panel.isPending();
  }

  /** Read out by a screen reader: [politely, at once]. */
  spoken() {
    const said = this.current;
    if (!said) return ['', ''];
    if (said.tone === 'error') return ['', said.text];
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

  #box(atControl) {
    const { tone, text } = this.current;
    const message = h('span.statusText', null, text);
    if (tone !== 'error') {
      return h('div.status', { id: 'panelStatus', class: tone, 'aria-hidden': 'true' }, message);
    }
    const { close } = this.#panel.t.result;
    return h('div.status', { id: 'panelStatus', class: tone },
      message,
      atControl && this.offersResync() && this.#panel.resync.button('resync-here'),
      h('button.statusClose', {
        id: 'status-close', 'aria-label': close, title: close, onclick: event => this.#close(event),
      }, glyph('close')));
  }

  #close(event) {
    this.drop();
    this.#panel.render();
    const byKeyboard = event.detail === 0;
    if (byKeyboard) this.#panel.focusTab(); // the button is gone; keep a place on the page
  }
}

/** The settings a user can change, without readings such as the room temperature. */
function settingsOf(view) {
  const control = view?.available && view.control;
  if (!control) return '';
  const { option, target, duration, detection, ventilation } = control;
  return JSON.stringify([view.mode, view.rows, view.profiles, view.pid, option, target, duration, detection, ventilation]);
}
