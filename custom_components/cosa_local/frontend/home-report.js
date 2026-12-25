/* Reading the home's heat report. It covers all records, not the period chosen above it, and changes slowly. */
import { reportFailure } from './failures.js';

const REFRESH = 10 * 60000;

export class HomeReport {
  #panel;
  #request = null;
  #readAt = 0;

  answer = null; // null: not read yet

  constructor(panel) {
    this.#panel = panel;
  }

  forget() {
    this.#request = null;
    this.#readAt = 0;
    this.answer = null;
  }

  isOld() {
    return this.#request === null && Date.now() - this.#readAt >= REFRESH;
  }

  async read() {
    const panel = this.#panel;
    if (!panel.admin || !panel.entry || panel.tab !== 'statistics' || this.#request) return;
    const { entry } = panel;
    const request = this.#request = {};
    let answer;
    try {
      answer = await panel.read({ type: 'cosa_local/home_report', entry_id: entry });
    } catch (error) {
      answer = { available: false, failure: reportFailure('reading the heat report', error) };
    }
    if (this.#request !== request) return; // another device or user meanwhile
    this.#request = null;
    this.#readAt = Date.now();
    this.answer = answer?.available || !this.answer?.available ? answer : this.answer; // a missed read keeps the last one
    if (panel.isConnected && panel.tab === 'statistics') panel.render();
  }
}
