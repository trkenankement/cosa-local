/* A question before something the user may not want, as a window over the page. The browser keeps the keyboard inside,
   closes it with Escape and gives the focus back afterwards. */
import { h } from './dom.js';

export class Dialogs {
  #panel;
  #question = null;

  constructor(panel) {
    this.#panel = panel;
  }

  get isOpen() {
    return this.#question !== null;
  }

  /** ``lines``: the paragraphs below the title. The answer is true only for the confirming button. */
  ask({ title, lines = [], confirm, danger = false }) {
    this.forget();
    return new Promise(done => {
      this.#question = { title, lines, confirm, danger, done };
      this.#panel.render();
    });
  }

  /** Without an answer it counts as no. */
  forget() {
    this.#answer(false);
  }

  #answer(yes) {
    const question = this.#question;
    if (!question) return;
    this.#question = null;
    this.#element()?.close();
    this.#panel.render();
    question.done(yes);
  }

  #element() {
    return this.#panel.shadowRoot.getElementById('dialog');
  }

  /** After drawing: an element in the page is not a window yet. */
  show() {
    const element = this.#element();
    if (element && !element.open) element.showModal();
  }

  draw() {
    if (!this.#question) return null;
    const { title, lines, confirm, danger } = this.#question;
    return h('dialog.dialog', {
      id: 'dialog', 'aria-labelledby': 'dialog-title', 'aria-describedby': 'dialog-text', onclose: () => this.forget(),
    },
    h('h2', { id: 'dialog-title' }, title),
    h('div', { id: 'dialog-text' }, lines.map(line => h('p', null, line))),
    h('div.actions', null,
      h('button.quiet', { id: 'dialog-cancel', autofocus: danger, onclick: () => this.#answer(false) }, this.#panel.t.common.cancel),
      h(danger ? 'button.danger' : 'button.primary', {
        id: 'dialog-ok', autofocus: !danger, onclick: () => this.#answer(true),
      }, confirm)));
  }
}
