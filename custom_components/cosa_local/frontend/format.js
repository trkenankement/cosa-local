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
    return this.turkish ? '%' + this.number(value, '', digits) : this.number(value, '%', digits);
  }

  share(value) {
    return isNumber(value) ? this.percent(value * 100) : '—';
  }

  duration(seconds) {
    return isNumber(seconds) ? this.units.duration(Math.floor(seconds / 3600), Math.floor((seconds % 3600) / 60)) : '—';
  }

  time(date, options = {}) {
    try {
      return date.toLocaleTimeString(this.language, { ...options, ...(this.zone ? { timeZone: this.zone } : {}) });
    } catch {
      return '—'; // a time zone that this browser does not know
    }
  }

  /** Date and time of a Unix time stamp in seconds. */
  dateTime(seconds) {
    if (!seconds) return '—';
    return new Date(seconds * 1000).toLocaleString(this.turkish ? 'tr-TR' : 'en-GB', { timeZone: this.zone });
  }
}
