/* Weekly program: the timetable, the tools to edit it and the draft's save bar. */
import { choice, foldable, temperatureSteps } from './components.js';
import { h } from './dom.js';
import { programGrid } from './program-grid.js';
import { PROFILES, SLOTS, isProgram, nextTransition, range, timeLabel } from './program-model.js';
import { templates } from './program-templates.js';
import { profileSetting } from './temperature-input.js';

const NARROW = '(max-width:650px)';

export function programTab(panel) {
  const { view, draft, t } = panel;
  if (!view?.available) {
    return [
      h('p.notice', null, draft.isDirty() ? t.program.draftOffline : t.program.notReadYet),
      templates(panel, { editable: false }),
    ];
  }
  draft.follow(view);
  const writable = isProgram(view.rows) && view.editable === true;
  const editable = writable && !panel.busy; // busy only disables, it does not change the layout
  const narrow = window.matchMedia?.(NARROW).matches;
  const rangePart = writable && rangePicker(panel, editable, narrow);
  return [
    programCard(panel, { writable, editable, rangePart: narrow && rangePart }),
    h('p.programMeta', null, `${t.program.lastRead}: ${panel.readTime()} · ${t.program.mode}: ${t.mode[view.mode] ?? t.mode.unknown}`),
    !narrow && rangePart,
    writable && dayCopier(panel, editable),
    templates(panel, { editable, folded: writable }),
  ];
}

function programCard(panel, { writable, editable, rangePart }) {
  const { view, draft, feedback, t } = panel;
  const rows = draft.isDirty() ? draft.rows : view.rows;
  const next = nextTransition(view.rows, panel.hass?.config?.time_zone);
  return h('section.surface.programCard', null,
    h('h2', null, t.program.heading),
    h('p', null, next
      ? `${t.program.nextChange}${t.shortDays[next.day]} ${timeLabel(next.slot)} · ${t.profile[next.profile]}`
      : t.program.readFromDevice),
    draft.isRestored && draft.isDirty() && h('p.notice.restoredNote', null, t.program.restored),
    profileLegend(panel),
    programGrid(panel, rows, editable),
    h('p.small.touchHint', null, t.program.phoneHint),
    rangePart,
    paintButtons(panel, editable),
    h('p.draftMeta.selectionCount', null, t.program.selected + draft.chosen.size),
    selectionButtons(panel, editable),
    saveBar(panel, editable),
    feedback.at('program'),
    draft.isOutdated(view) && [
      h('p.notice', null, t.program.changedOnDevice),
      h('button', { id: 'draft-compare', disabled: !editable, onclick: () => draft.compare() }, t.program.compare),
    ],
    !writable && !panel.isPending() && h('p.notice', null, lockText(panel)),
    h('p.programFoot', null, t.program.legendNote));
}

/** Why the program is read-only: the specific cause when the server names one. */
function lockText({ view, t }) {
  return t.program.lock[view.lock_reason] ?? t.program.lock[view.reason] ?? t.shell.failure.unavailable;
}

/** The colours of the grid mean nothing without their temperatures, so they sit right above it. */
function profileLegend(panel) {
  const { view, t, format, temperatures, feedback } = panel;
  if (!view.control) return null;
  const edited = panel.editedProfile;
  const chip = profile => {
    const label = t.program.profileTemperature[profile];
    const shown = temperatures.shown(profileSetting(profile), view.profiles[profile]);
    return h('button.legendChip', {
      id: 'legend-' + profile,
      class: profile,
      'aria-expanded': edited === profile,
      'aria-label': t.program.openToEdit(label, format.celsius(view.profiles[profile])),
      onclick: () => {
        panel.editedProfile = edited === profile ? null : profile;
        panel.render();
      },
    }, h('i.dot', null), h('span', null, t.profile[profile]), h('b', null, format.celsius(shown)));
  };
  return [
    h('div.profileLegend', null, PROFILES.map(chip)),
    edited && h('div.legendEditor', { class: edited },
      h('div.label', null, t.program.profileTemperature[edited]),
      profileSteps(panel, edited),
      h('p.small', null, t.program.profileNote)),
    edited && feedback.at('legend'),
  ];
}

function profileSteps(panel, profile) {
  const { view, t, format, temperatures } = panel;
  const setting = profileSetting(profile);
  const shown = temperatures.shown(setting, view.profiles[profile]);
  const label = t.program.profileTemperature[profile];
  return h('div.stepper', null,
    temperatureSteps(panel, setting, {
      idPrefix: `temp-${profile}-`, shown, allowed: view.control.capabilities.normal,
      decrease: `${t.common.decrease}: ${label}`, increase: `${t.common.increase}: ${label}`,
    }, h('span.privateState', null, format.celsius(shown))),
    temperatures.isSending(setting) && h('span.sending', null, t.common.sending));
}

function paintButtons({ draft, t }, editable) {
  return h('div.draftActions.draftPaint', null, PROFILES.map(profile => h('button', {
    id: 'paint-' + profile,
    class: profile,
    'data-paint': profile,
    disabled: !editable || !draft.chosen.size,
    onclick: () => draft.paint(profile),
  }, h('i.dot', null), t.profile[profile])));
}

function selectionButtons({ draft, t: { program } }, editable) {
  const button = (id, label, onclick) => h('button', { id, disabled: !editable, onclick }, label);
  return h('div.draftActions', null,
    button('quick-weekdays', program.weekdays, () => draft.selectDays([0, 1, 2, 3, 4])),
    button('quick-weekend', program.weekend, () => draft.selectDays([5, 6])),
    button('quick-clear', program.clearSelection, () => draft.select([])),
    h('button', {
      id: 'draft-undo', disabled: !editable || !draft.undoSteps.length, onclick: () => draft.undo(),
    }, program.undo));
}

function saveBar(panel, editable) {
  const { draft, feedback, t } = panel;
  const saving = feedback.isSaving('program');
  const discard = () => {
    if (window.confirm(t.program.discardQuestion)) draft.discard();
  };
  return h('div.draftActions.saveBar', null,
    h('span.small', null, `${t.program.changes}: ${draft.changedSlots()}`),
    h('button', { id: 'draft-discard', disabled: panel.busy || !draft.isDirty(), onclick: discard }, t.program.discard),
    h('button.primary', {
      id: 'draft-save',
      disabled: !editable || !draft.canSave(),
      'aria-busy': saving ? 'true' : undefined,
      onclick: () => void draft.save(),
    }, saving ? t.program.saving : t.common.save));
}

/** Selecting by list instead of on the grid; on a phone this is the main way, so it starts open there. */
function rangePicker(panel, editable, narrow) {
  const { draft, t } = panel;
  if (narrow) panel.open.range ??= true;
  const timeList = (key, id, label, slots) => h('label', null, label, choice(panel, {
    id, label, value: draft[key], options: slots.map(slot => [slot, timeLabel(slot)]),
    onchange: value => { draft[key] = Number(value); },
  }));
  return foldable(panel, 'range', t.program.range,
    dayChips(panel, 'range-day-', draft.rangeDays),
    h('div.form', null,
      timeList('rangeStart', 'range-start', t.program.start, range(0, SLOTS)),
      timeList('rangeEnd', 'range-end', t.program.end, range(1, SLOTS + 1))),
    h('div.actions', null, h('button.primary', {
      id: 'range-select', disabled: !editable, onclick: () => selectRange(panel),
    }, t.program.selectRange)),
    panel.feedback.at('range'));
}

function selectRange(panel) {
  const { draft, feedback, t } = panel;
  if (draft.rangeStart >= draft.rangeEnd || !draft.rangeDays.size) {
    feedback.say('error', t.program.invalidRange, { slot: 'range' });
    panel.render();
    return;
  }
  feedback.dropAt('range');
  draft.select([...draft.rangeDays].flatMap(day => range(day * SLOTS + draft.rangeStart, day * SLOTS + draft.rangeEnd)));
  // The next step is choosing the profile: move there and say how much is selected.
  panel.shadowRoot.querySelector('.draftPaint button:not(:disabled)')?.focus();
  panel.announce(t.program.selected + draft.chosen.size + t.program.thenProfile);
}

function dayCopier(panel, editable) {
  const { draft, t } = panel;
  const chooseSource = value => {
    draft.copySource = Number(value);
    draft.copyDays.delete(draft.copySource);
    panel.render();
  };
  return foldable(panel, 'copy', t.program.copy,
    choice(panel, {
      id: 'copy-source', label: t.program.copySource, value: draft.copySource,
      options: t.days.map((name, day) => [day, name]), onchange: chooseSource,
    }),
    dayChips(panel, 'copy-day-', draft.copyDays, draft.copySource),
    h('button', { id: 'copy-apply', disabled: !editable, onclick: () => draft.copyDay() }, t.program.copyApply));
}

function dayChips(panel, idPrefix, days, excluded) {
  const toggle = day => {
    if (!days.delete(day)) days.add(day);
    panel.render();
  };
  return h('div.draftChips', null, panel.t.shortDays.map((name, day) => h('button', {
    id: idPrefix + day,
    disabled: day === excluded,
    'aria-pressed': days.has(day) && day !== excluded,
    onclick: () => toggle(day),
  }, name)));
}
