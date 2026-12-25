/* One day of the program as a list of its blocks. Tapping one opens its times and profile; this is how the program is
   edited on a phone, and beside the timetable on a wide screen. */
import { choice, foldable } from './components.js';
import { h } from './dom.js';
import { glyph } from './icons.js';
import { PROFILES, SLOTS, blocks, range, timeLabel } from './program-model.js';

export function dayEditor(panel, editable) {
  const { draft, t } = panel;
  const { day } = draft;
  const row = draft.rows[day];
  const parts = blocks(row, draft.blockEdit?.now);
  return h('section.surface.dayEditor', { 'aria-labelledby': 'day-heading' },
    h('h2', { id: 'day-heading' }, t.days[day]),
    h('div.dayBlocks', null, parts.map((block, i) => [
      blockRow(panel, block, i, editable),
      draft.blockEdit?.now.start === block.start && blockEditor(panel, blocks(row).length, editable),
    ])),
    addRange(panel, editable),
    copyDay(panel, editable));
}

function blockRow(panel, block, index, editable) {
  const { draft, view, t, format } = panel;
  const isOpen = draft.blockEdit?.now.start === block.start;
  return h('button.blockRow', {
    key: 'block-' + index,
    id: 'block-' + index,
    class: block.profile,
    disabled: !editable,
    'aria-expanded': isOpen,
    onclick: () => draft.toggleBlock(block),
  },
  h('span.strip', null),
  h('span.blockTime', null,
    h('b', null, `${timeLabel(block.start)} – ${timeLabel(block.end)}`), ' ', h('span.muted', null, t.profile[block.profile])),
  h('span', null, format.celsius(view.profiles[block.profile])),
  glyph(isOpen ? 'close' : 'pen'));
}

function blockEditor(panel, count, editable) {
  const { draft, t } = panel;
  const { start: from, end: to, now } = draft.blockEdit;
  const isFirst = from === 0;
  const isLast = to === SLOTS;
  return h('div.blockEditor', { key: 'block-editor' },
    h('div.pair', null,
      timeField(panel, 'block-start', t.program.start, now.start, isFirst ? [0] : range(0, now.end),
        value => draft.changeBlock({ start: value }), !editable || isFirst),
      timeField(panel, 'block-end', t.program.end, now.end, isLast ? [SLOTS] : range(now.start + 1, SLOTS + 1),
        value => draft.changeBlock({ end: value }), !editable || isLast)),
    profileChoice(panel, 'block-profile-', now.profile, editable, profile => draft.changeBlock({ profile })),
    count > 1 && h('button.quiet.danger', { id: 'block-remove', disabled: !editable, onclick: () => draft.removeBlock() }, t.program.removeBlock));
}

function timeField(panel, id, label, value, slots, onchoose, disabled) {
  return h('label.field', null, label, choice(panel, {
    id, label, value, disabled, options: slots.map(slot => [slot, timeLabel(slot)]), onchange: slot => onchoose(Number(slot)),
  }));
}

function profileChoice({ t }, idPrefix, current, editable, onchoose) {
  return h('div.chips', { role: 'group', 'aria-label': t.program.profileLabel }, PROFILES.map(profile => h('button', {
    id: idPrefix + profile, class: profile, disabled: !editable, 'aria-pressed': profile === current, onclick: () => onchoose(profile),
  }, h('i.dot', null), t.profile[profile])));
}

function addRange(panel, editable) {
  const { draft, t: { program } } = panel;
  const days = draft.rangeDays ?? new Set([draft.day]);
  const change = values => {
    Object.assign(draft, values);
    panel.feedback.dropAt('range'); // the mistake may be corrected by this
    panel.render();
  };
  const add = () => {
    if (!draft.addRange()) return;
    panel.open.range = false;
    panel.render();
  };
  return foldable(panel, 'range', program.range,
    dayChips(panel, 'range-day-', days, rangeDays => change({ rangeDays })),
    h('div.pair', null,
      timeField(panel, 'range-start', program.start, draft.rangeStart, range(0, SLOTS), rangeStart => change({ rangeStart })),
      timeField(panel, 'range-end', program.end, draft.rangeEnd, range(1, SLOTS + 1), rangeEnd => change({ rangeEnd }))),
    profileChoice(panel, 'range-profile-', draft.rangeProfile, true, rangeProfile => change({ rangeProfile })),
    panel.feedback.at('range'),
    h('div.actions', null, h('button.primary', { id: 'range-apply', disabled: !editable, onclick: add }, program.addRange)));
}

function copyDay(panel, editable) {
  const { draft, t: { program } } = panel;
  const chooseTargets = days => {
    draft.copyDays = days;
    panel.feedback.dropAt('copy');
    panel.render();
  };
  return foldable(panel, 'copy', program.copy,
    dayChips(panel, 'copy-day-', draft.copyDays, chooseTargets, draft.day),
    panel.feedback.at('copy'),
    h('div.actions', null, h('button.primary', { id: 'copy-apply', disabled: !editable, onclick: () => draft.copyDay() }, program.copyApply)));
}

function dayChips(panel, idPrefix, days, onchoose, excluded) {
  const toggle = day => {
    const chosen = new Set(days);
    if (!chosen.delete(day)) chosen.add(day);
    onchoose(chosen);
  };
  return h('div.days', null, panel.t.shortDays.map((name, day) => h('button', {
    id: idPrefix + day,
    'aria-label': panel.t.days[day],
    disabled: day === excluded,
    'aria-pressed': days.has(day) && day !== excluded,
    onclick: () => toggle(day),
  }, name)));
}
