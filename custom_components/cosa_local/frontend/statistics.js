/* Reading the locally stored statistics: the chosen period, the last answer and the CSV file. */
import { wholePeriod } from './chart.js';
import { reportFailure } from './failures.js';

const DAY = 86400000;
const LONGEST_RANGE = 367;
const REFRESH = 60000;
const ENOUGH = 3600; // seconds of records before shares mean anything

export class Statistics {
  #panel;
  #request = null;
  #answer = null;
  #answerFor = null; // the device, period and tolerance the answer belongs to
  #readAt = 0;

  constructor(panel) {
    this.#panel = panel;
    this.resetPeriod();
  }

  tolerance = 0.5; // comfort: how far from the target still counts as warm enough, °C
  picked = null; // label of the column whose values are shown

  resetPeriod() {
    this.period = 7;
    this.dates = {}; // as typed
    this.range = {}; // as chosen
  }

  forget() {
    this.#request = null;
    this.#answer = null;
    this.#readAt = 0;
    this.picked = null;
  }

  get isReading() {
    return this.#request !== null;
  }

  /** The answer for what is chosen now, otherwise null. Another tolerance changes one card only, so until its answer
      is here the previous one stays; ``shownTolerance`` tells which it is. */
  get current() {
    const wanted = this.#key();
    return ['entry', 'period', 'start', 'end'].every(name => this.#answerFor?.[name] === wanted[name]) ? this.#answer : null;
  }

  get shownTolerance() {
    return this.#answerFor?.tolerance ?? this.tolerance;
  }

  isOld() {
    return Date.now() - this.#readAt >= REFRESH;
  }

  choose(period) {
    this.period = period;
    this.picked = null;
    this.#readAgain();
  }

  chooseTolerance(tolerance) {
    this.tolerance = tolerance;
    this.#readAgain();
  }

  #readAgain() {
    this.#readAt = 0;
    this.#panel.keepPreferences();
    this.#panel.render();
    void this.read();
  }

  restoreDates(start, end) {
    this.dates = { start, end };
    this.range = { start, end };
    this.period = 'custom';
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

  /** What the backend is asked for: today and yesterday chosen as a date are shown by the hour as well. */
  get asked() {
    const { start, end } = this.range;
    if (this.period !== 'custom' || start !== end) return this.period;
    if (start === this.#today()) return 1;
    return start === this.#yesterday() ? 'yesterday' : 'custom';
  }

  isOneDay() {
    return [1, 'yesterday'].includes(this.asked) || (this.period === 'custom' && this.range.start === this.range.end);
  }

  /** Whether the hour, day or month of a column still goes on. */
  isNow(label) {
    if (!this.isPeriodOpen()) return false;
    return label.includes(':') ? label.slice(0, 2) === this.#panel.format.time(new Date()).slice(0, 2) : this.#today().startsWith(label);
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

  #yesterday() {
    return new Date(Date.parse(this.#today()) - DAY).toISOString().slice(0, 10);
  }

  retry() {
    this.#answer = null;
    this.#readAt = 0;
    this.#panel.render();
    void this.read();
  }

  #key() {
    const { start, end } = this.period === 'custom' ? this.range : {};
    return { entry: this.#panel.entry, period: this.asked, start, end, tolerance: this.tolerance };
  }

  async read() {
    const panel = this.#panel;
    if (!panel.admin || !panel.entry || panel.tab !== 'statistics') return;
    const visit = panel.epoch;
    const key = this.#key();
    if (this.#request?.visit === visit && isSame(this.#request.key, key)) return;
    // An earlier device or date range may still be waiting for an answer.
    const request = { visit, key };
    this.#request = request;
    panel.render();
    let answer;
    try {
      answer = await panel.read({
        type: 'cosa_local/statistics', entry_id: panel.entry, days: key.period, tolerance: key.tolerance,
        ...(key.period === 'custom' ? { start: key.start, end: key.end } : {}),
      });
    } catch (error) {
      answer = { available: false, failure: reportFailure('reading the statistics', error) };
    }
    if (this.#request !== request) return;
    this.#request = null;
    if (panel.isCurrent(visit) && isSame(key, this.#key())) {
      this.#answer = answer;
      this.#answerFor = key;
      this.#readAt = Date.now();
    }
    if (panel.isConnected && panel.tab === 'statistics') panel.render();
  }

  async clear() {
    const panel = this.#panel;
    const { t: { statistics }, entry, dialogs } = panel;
    const agreed = await dialogs.ask({
      title: statistics.clearQuestion, lines: [statistics.clearNote], confirm: statistics.clear, danger: true,
    });
    if (!agreed || panel.busy || panel.entry !== entry) return;
    const visit = panel.beginWork();
    panel.render();
    try {
      await panel.hass.callWS({ type: 'cosa_local/statistics/clear', entry_id: entry, confirm: true });
      if (panel.isCurrent(visit)) {
        this.#answer = null;
        this.#readAt = 0;
        panel.feedback.say('ok', statistics.cleared, { slot: 'storage', tab: 'statistics' });
        await this.read();
      }
    } catch (error) {
      reportFailure('clearing the statistics', error);
      if (panel.isCurrent(visit)) panel.feedback.say('error', statistics.clearFailed, { slot: 'storage', tab: 'statistics' });
    }
    if (panel.isCurrent(visit)) {
      panel.busy = false;
      panel.render();
    }
  }

  /** For a spreadsheet in the user's language: Turkish ones expect a semicolon and a decimal comma. */
  download(answer) {
    if (this.isReading || this.current !== answer) return;
    const { format, t: { statistics: { csv, notRecorded } } } = this.#panel;
    const parts = wholePeriod(recordedPeriods(answer), answer.without_records)
      .filter(({ label, valid }) => valid || !label.includes(':') || answer.without_records?.includes(label));
    const value = number => (Number.isFinite(number) ? format.plain(number) : '');
    const lines = [
      [csv.period, csv.heating, csv.recorded, csv.room, csv.target],
      ...parts.map(({ label, seconds, valid, room, target }) => [
        label, valid ? value(Math.round(seconds)) : notRecorded, value(Math.round(valid)), value(room), value(target),
      ]),
    ];
    const text = lines.map(line => line.join(format.turkish ? ';' : ',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\uFEFF' + text], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `cosa-${this.#fileDates(parts)}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  #fileDates(parts) {
    if (this.asked === 1) return this.#today();
    if (this.asked === 'yesterday') return this.#yesterday();
    return [...new Set([parts[0].label, parts.at(-1).label])].join('_');
  }
}

const isSame = (a, b) => JSON.stringify(a) === JSON.stringify(b);
export const isEnough = seconds => !Number.isFinite(seconds) || seconds >= ENOUGH;

/** The hours, days or months of an answer that have records. */
export function recordedPeriods(answer) {
  if (!Array.isArray(answer.series)) return [];
  return answer.series.filter(part => typeof part?.label === 'string' && Number.isFinite(part.seconds) && part.valid > 0);
}
