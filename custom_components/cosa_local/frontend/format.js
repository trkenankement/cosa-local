/* Numbers, durations and times in the user's language and Home Assistant's time zone. */
import { isTurkish, textsFor } from './texts.js';

const isNumber = value => typeof value === 'number' && Number.isFinite(value);

export class Formatter {
  constructor(hass) {
    this.language = hass?.language || 'en';
    this.turkish = isTurkish(hass?.language);
    this.zone = hass?.config?.time_zone;
    this.units = textsFor(hass?.language).unit;
  }

  #digits(value, digits) {
    return value.toLocaleString(this.language, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  /** Negative numbers use the typographic minus (U+2212). */
  number(value, unit = '', digits = 1) {
    if (!isNumber(value)) return '—';
    return this.#digits(value, digits).replace(/^-/, '\u2212') + (unit ? ' ' + unit : '');
  }

  celsius(value, digits = 1) {
    return this.number(value, '°C', digits);
  }

  /** Short form on the dial. */
  degrees(value) {
    return isNumber(value) ? this.#digits(value, 1) + '°' : '—';
  }

  /** A difference with its sign: +1,5 K / −2,0 K. */
  difference(value) {
    if (!isNumber(value)) return '—';
    return (value > 0 ? '+' : value < 0 ? '\u2212' : '') + this.number(Math.abs(value), 'K');
  }

  percent(value, digits = 0) {
    if (!isNumber(value)) return '—';
    const number = this.number(value, '', digits);
    return this.turkish ? '%' + number : number + '%';
  }

  /** ``currency`` is Home Assistant's, for example TRY. */
  money(value, currency) {
    if (!isNumber(value)) return '—';
    try {
      return value.toLocaleString(this.language, { style: 'currency', currency, maximumFractionDigits: 0 }).replace(/^-/, '\u2212');
    } catch {
      return this.number(value, currency, 0); // not a currency of this browser
    }
  }

  /** A change with its sign: −%12 / −12%. */
  change(value) {
    if (!isNumber(value)) return '—';
    const rounded = Math.round(value * 100);
    return (rounded < 0 ? '\u2212' : rounded > 0 ? '+' : '') + this.percent(Math.abs(rounded));
  }

  /** First and last day: 15 Kas – 14 Ara, ``year`` for spans of different years. */
  span([first, last], year = false) {
    const day = value => this.date(value, { day: 'numeric', month: 'short' });
    return `${day(first)} – ${day(last)}${year ? ` ${last.slice(0, 4)}` : ''}`;
  }

  share(value) {
    return isNumber(value) ? this.percent(value * 100) : '—';
  }

  duration(seconds) {
    return isNumber(seconds) ? this.units.duration(Math.floor(seconds / 3600), Math.floor((seconds % 3600) / 60)) : '—';
  }

  /** Also days, for how long a connection has lasted. */
  longDuration(seconds) {
    const days = Math.floor(seconds / 86400);
    if (!days) return this.duration(seconds);
    return `${days} ${this.units.days} ${Math.floor((seconds % 86400) / 3600)} ${this.units.hours}`;
  }

  /** 24 hours in every language, like the weekly program. */
  time(date, options = {}) {
    try {
      return date.toLocaleTimeString(this.language, { ...options, hourCycle: 'h23', ...(this.zone ? { timeZone: this.zone } : {}) });
    } catch {
      return '—'; // a time zone that this browser does not know
    }
  }

  /** A date without time (YYYY-MM-DD), so without a time zone. */
  date(day, options) {
    return new Date(day + 'T00:00:00Z').toLocaleDateString(this.language, { ...options, timeZone: 'UTC' });
  }

  fullDate(day) {
    return this.date(day, { day: 'numeric', month: 'long', year: 'numeric' });
  }

  /** For a file: at most two decimals, no separators between thousands. */
  plain(value) {
    return String(Math.round(value * 100) / 100).replace('.', this.turkish ? ',' : '.');
  }

  /** Only the time when it was today; ``seconds`` is a Unix time stamp. */
  dayTime(seconds) {
    const date = new Date(seconds * 1000);
    const day = value => value.toLocaleDateString('sv-SE', { timeZone: this.zone });
    const time = this.time(date, { hour: '2-digit', minute: '2-digit' });
    if (day(date) === day(new Date())) return time;
    return `${date.toLocaleDateString(this.language, { day: 'numeric', month: 'short', timeZone: this.zone })} ${time}`;
  }

  /** Date and time of a Unix time stamp in seconds. */
  dateTime(seconds) {
    if (!seconds) return '—';
    return new Date(seconds * 1000).toLocaleString(this.turkish ? 'tr-TR' : 'en-GB', { timeZone: this.zone });
  }
}
