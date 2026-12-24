/* The week on a phone: a bar for each day. A quarter of an hour would be 3 pixels wide there, so a day is chosen as a
   whole and edited in program-day.js. */
import { h } from './dom.js';
import { blocks, timeLabel } from './program-model.js';

const HOURS = [0, 6, 12, 18, 24];

export function weekBars(panel, rows, editable) {
  const { draft, t } = panel;
  return h('div.weekBars', { key: 'week' },
    t.days.map((name, day) => h('button.weekDay', {
      id: 'grid-day-' + day,
      'aria-pressed': day === draft.day,
      'aria-label': `${name}: ${dayText(t, rows[day])}`,
      disabled: !editable,
      onclick: () => {
        draft.showDay(day);
        panel.render();
      },
    },
    h('span', null, t.shortDays[day]),
    profileBar(rows[day], draft.base && draft.isDirty() ? draft.base[day] : null))),
    h('div.weekAxis', { 'aria-hidden': 'true' }, HOURS.map(hour => h('span', null, String(hour).padStart(2, '0')))));
}

export const dayText = (t, row) => blocks(row)
  .map(({ start, end, profile }) => `${timeLabel(start)}–${timeLabel(end)} ${t.profile[profile]}`).join(', ');

/** ``before``: what the thermostat has; the hours that differ are underlined. */
export function profileBar(row, before = null) {
  return h('span.profileBar', null,
    blocks(row).map(({ start, end, profile }) => h('span.part.' + profile, { style: `flex-grow: ${end - start};` })),
    before && before !== row && h('span.changedParts', null, blocks(marks(row, before)).map(({ start, end }) => h('span', {
      class: row[start] === before[start] ? '' : 'changed', style: `flex-grow: ${end - start};`,
    }))));
}

const marks = (row, before) => [...row].map((code, i) => (code === before[i] ? '2' : '3')).join('');
