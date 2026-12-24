/* Reading the locally stored statistics: the chosen period, the last answer and the CSV file. */
import { reportFailure } from './failures.js';

const DAY = 86400000;
const LONGEST_RANGE = 367;
const TOLERANCE = 0.5; // comfort: how far from the target still counts as warm enough
const REFRESH = 60000;
const ENOUGH = 3600; // seconds of records before shares mean anything

export class Statistics {
  #panel;
  #request = null;
  #answer = null;
  #answerFor = null; // the period and device the answer belongs to
  #readAt = 0;

  constructor(panel) {
    this.#panel = panel;
    this.resetPeriod();
  }

  tolerance = TOLERANCE;

  resetPeriod() {
    this.period = 7;
    this.dates = {}; // as typed
    this.range = {}; // as chosen
  }

  forget() {
    this.#request = null;
    this.#answer = null;
    this.#readAt = 0;
  }

  get isReading() {
    return this.#request !== null;
  }

  /** The answer for what is chosen now, otherwise null. */
  get current() {
    return this.#answerFor === this.#key() ? this.#answer : null;
  }

  isOld() {
    return Date.now() - this.#readAt >= REFRESH;
  }

  choose(period) {
    this.period = period;
    this.#readAt = 0;
    this.#panel.render();
    void this.read();
  }

  chooseDates() {
    const { start, end } = this.dates;
    const { feedback, t: { statistics } } = this.#panel;
    const problem = this.#problemOf(start, end);
    if (problem) {
      feedback.say('error', statistics.dates[problem], { slot: 'dates' });
      this.#panel.render();
      return;
    }
    feedback.dropAt('dates');
    this.range = { start, end };
    this.choose('custom');
  }

  #problemOf(start, end) {
    const days = (Date.parse(end) - Date.parse(start)) / DAY;
    if (!Number.isFinite(days)) return 'missing';
    if (days < 0) return 'reversed';
    if (end > this.#today()) return 'future';
    return days >= LONGEST_RANGE ? 'tooLong' : null;
  }

  /** The chosen period still goes on, so more records will follow. */
  isPeriodOpen() {
    if (this.period === 'custom') return this.range.end >= this.#today();
    return !['yesterday', 'previous'].includes(this.period);
  }

  #today() {
    const timeZone = this.#panel.hass.config?.time_zone;
    return new Intl.DateTimeFormat('sv-SE', { timeZone }).format(new Date()); // YYYY-MM-DD
  }

  retry() {
    this.#answer = null;
    this.#readAt = 0;
    this.#panel.render();
    void this.read();
  }

  #key() {
    const { start, end } = this.period === 'custom' ? this.range : {};
    return JSON.stringify([this.#panel.entry, this.period, start, end]);
  }

  async read() {
    const panel = this.#panel;
    if (!panel.admin || !panel.entry || panel.tab !== 'statistics') return;
    const visit = panel.epoch;
    const key = this.#key();
    if (this.#request?.visit === visit && this.#request.key === key) return;
    // An earlier device or date range may still be waiting for an answer.
    const request = { visit, key };
    this.#request = request;
    panel.render();
    let answer;
    try {
      answer = await panel.read({
        type: 'cosa_local/statistics', entry_id: panel.entry, days: this.period, tolerance: this.tolerance,
        ...(this.period === 'custom' ? this.range : {}),
      });
    } catch (error) {
      answer = { available: false, failure: reportFailure('reading the statistics', error) };
    }
    if (this.#request !== request) return;
    this.#request = null;
    if (panel.isCurrent(visit) && key === this.#key()) {
      this.#answer = answer;
      this.#answerFor = key;
      this.#readAt = Date.now();
    }
    if (panel.isConnected && panel.tab === 'statistics') panel.render();
  }

  async clear() {
    const panel = this.#panel;
    const { t: { statistics }, entry } = panel;
    if (!window.confirm(statistics.clearQuestion)) return;
    const visit = panel.beginWork();
    panel.render();
    try {
      await panel.hass.callWS({ type: 'cosa_local/statistics/clear', entry_id: entry, confirm: true });
      if (panel.isCurrent(visit)) {
        this.#answer = null;
        this.#readAt = 0;
        await this.read();
      }
    } catch (error) {
      reportFailure('clearing the statistics', error);
      if (panel.isCurrent(visit)) window.alert(statistics.clearFailed);
    }
    if (panel.isCurrent(visit)) {
      panel.busy = false;
      panel.render();
    }
  }

  download(answer) {
    if (this.isReading || this.current !== answer) return;
    const lines = [
      ['period', 'demand_seconds', 'observed_seconds', 'room_c', 'target_c'],
      ...recordedPeriods(answer).map(({ label, seconds, valid, room, target }) => [label, seconds, valid, room, target]),
    ];
    const file = new Blob([lines.map(line => line.join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = `cosa-${this.period}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

export const isEnough = seconds => !Number.isFinite(seconds) || seconds >= ENOUGH;

/** The hours, days or months of an answer that have records. */
export function recordedPeriods(answer) {
  if (!Array.isArray(answer.series)) return [];
  return answer.series.filter(part => typeof part?.label === 'string' && Number.isFinite(part.seconds) && part.valid > 0);
}
