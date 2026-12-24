/* Columns over time: heating per hour, day or month. The mouse, a finger or the arrow keys pick a column and its values
   appear beside it; the same numbers are also there as a table. */
import { h } from './dom.js';
import { range } from './program-model.js';

const DAY = 86400000;
const LONGEST_BY_DAY = 62; // more columns than that are too thin on a phone
const HOUR = 3600;
const STEPS = [300, 600, 900, 1200, 1800, 3600, 7200, 18000, 36000, 72000, 180000, 360000, 720000]; // seconds between lines
const MOST_LINES = 4;

const isDay = label => /^\d{4}-\d{2}-\d{2}$/.test(label);
const isMonth = label => /^\d{4}-\d{2}$/.test(label);

/** One column for every hour, day or month between the first and the last record, also for those without records. */
export function columnsOf(parts) {
  const labels = parts.map(part => part.label);
  if (!labels.length) return [];
  const all = labels.every(isDay) ? daysBetween(labels[0], labels.at(-1))
    : labels.every(isMonth) ? monthsBetween(labels[0], labels.at(-1))
      : range(0, 24).map(hour => String(hour).padStart(2, '0') + ':00');
  const known = new Map(parts.map(part => [part.label, part]));
  const columns = all.map(label => known.get(label) ?? { label, seconds: 0, valid: 0 });
  return labels.every(isDay) && columns.length > LONGEST_BY_DAY ? byMonth(columns) : columns;
}

function daysBetween(first, last) {
  const from = Date.parse(first);
  return range(0, Math.round((Date.parse(last) - from) / DAY) + 1).map(i => new Date(from + i * DAY).toISOString().slice(0, 10));
}

function monthsBetween(first, last) {
  const number = label => Number(label.slice(0, 4)) * 12 + Number(label.slice(5)) - 1;
  return range(number(first), number(last) + 1)
    .map(month => `${Math.floor(month / 12)}-${String((month % 12) + 1).padStart(2, '0')}`);
}

function byMonth(days) {
  const months = new Map();
  for (const { label, seconds, valid, room, target } of days) {
    const name = label.slice(0, 7);
    const sum = months.get(name) ?? { label: name, seconds: 0, valid: 0, room: 0, target: 0 };
    sum.seconds += seconds;
    sum.valid += valid;
    sum.room += valid ? room * valid : 0;
    sum.target += valid ? target * valid : 0;
    months.set(name, sum);
  }
  return [...months.values()].map(sum => ({
    ...sum, room: sum.valid ? sum.room / sum.valid : null, target: sum.valid ? sum.target / sum.valid : null,
  }));
}

/** "14:00–15:00", "17 Ara", "Aralık 2026"; ``short`` below the columns. */
export function columnName(format, label, short = false) {
  if (isDay(label)) return format.date(label, { day: 'numeric', month: 'short' });
  if (isMonth(label)) return format.date(label + '-01', short ? { month: 'short' } : { month: 'long', year: 'numeric' });
  const hour = Number(label.slice(0, 2));
  return short ? label.slice(0, 2) : `${label}–${String(hour + 1).padStart(2, '0')}:00`;
}

/** ``running``: the label of the column that still grows, if any. */
export function columnChart(panel, columns, { label, running }) {
  const { format, stats, t: { unit } } = panel;
  const highest = Math.max(60, ...columns.map(column => column.seconds));
  const step = STEPS.find(seconds => highest / seconds <= MOST_LINES) ?? STEPS.at(-1);
  const top = Math.ceil(highest / step) * step;
  const every = Math.ceil(columns.length / namesThatFit(panel));
  const pick = name => {
    if (stats.picked === name) return;
    stats.picked = name;
    panel.render();
  };
  const lineName = seconds => (top <= HOUR ? `${seconds / 60} ${unit.minutes}` : `${format.number(seconds / HOUR, '', step % HOUR ? 1 : 0)} ${unit.hours}`);
  return h('div.chart', { key: 'chart' },
    range(0, Math.round(top / step) + 1).map(i => h('div.gridLine', { style: `bottom: ${(100 * i * step) / top}%;`, 'aria-hidden': 'true' },
      h('span', null, i ? lineName(i * step) : '0'))),
    h('div.columnsArea', {
      id: 'chart',
      role: 'listbox',
      tabindex: 0,
      'aria-label': label,
      'aria-orientation': 'horizontal',
      'aria-activedescendant': columns.some(column => column.label === stats.picked) ? 'column-' + stats.picked : undefined,
      onkeydown: event => pickByKey(event, columns, stats.picked, pick),
      onpointerleave: event => { if (event.pointerType === 'mouse') pick(null); },
      onfocusout: () => pick(null),
    }, columns.map((column, i) => h('div.column', {
      id: 'column-' + column.label,
      role: 'option',
      class: column.label === running ? 'running' : '',
      'aria-selected': column.label === stats.picked,
      'aria-label': description(panel, column).join(', '),
      onpointerenter: event => { if (event.pointerType === 'mouse') pick(column.label); },
      onclick: () => pick(column.label),
    },
    h('i', { style: `height: ${(100 * column.seconds) / top}%;` }),
    i % every === 0 && h('span.columnName', { class: i > columns.length / 2 ? 'late' : '', 'aria-hidden': 'true' }, columnName(format, column.label, true))))),
    tip(panel, columns));
}

/** Fewer with a large font. */
function namesThatFit({ isPhone }) {
  const fontSize = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  return Math.max(2, Math.floor(((isPhone ? 5 : 8) * 16) / fontSize));
}

function pickByKey(event, columns, picked, pick) {
  const at = columns.findIndex(column => column.label === picked);
  const last = columns.length - 1;
  const next = {
    ArrowLeft: at < 0 ? last : Math.max(0, at - 1), ArrowRight: at < 0 ? 0 : Math.min(last, at + 1), Home: 0, End: last,
  }[event.key];
  if (event.key === 'Escape') pick(null);
  if (next === undefined) return;
  event.preventDefault();
  pick(columns[next].label);
}

function description({ format, t: { statistics } }, { label, seconds, valid, room, target }) {
  const name = columnName(format, label);
  if (!valid) return [name, statistics.notRecorded];
  return [name, format.duration(seconds), statistics.roomAndTarget(format.celsius(room), format.celsius(target))];
}

function tip(panel, columns) {
  const at = columns.findIndex(column => column.label === panel.stats.picked);
  if (at < 0) return null;
  const [name, value, note] = description(panel, columns[at]);
  const middle = (100 * (at + 0.5)) / columns.length;
  const side = middle < 50 ? `left: ${middle}%;` : `right: ${100 - middle}%;`;
  return h('div.chartTip', { style: side, 'aria-hidden': 'true' }, h('b', null, value), h('span', null, name), note && h('span', null, note));
}

export function columnTable({ format, t: { statistics } }, columns) {
  const names = [statistics.table.period, statistics.table.heating, statistics.table.room, statistics.table.target];
  return h('table', { id: 'stats-values' },
    h('thead', null, h('tr', null, names.map(name => h('th', { scope: 'col' }, name)))),
    h('tbody', null, columns.filter(column => column.valid > 0).map(({ label, seconds, room, target }) => h('tr', { key: label },
      h('th', { scope: 'row' }, columnName(format, label)),
      [format.duration(seconds), format.celsius(room), format.celsius(target)].map(value => h('td', null, value))))));
}
