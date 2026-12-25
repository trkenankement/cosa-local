/* Weekly program: the week, the day editor, templates and the draft's save bar. */
import { noticeBox, temperatureSteps } from './components.js';
import { h } from './dom.js';
import { noDeviceCard } from './no-device.js';
import { dayEditor } from './program-day.js';
import { focusCell, programGrid } from './program-grid.js';
import { PROFILES, isProgram, nextTransition, timeLabel } from './program-model.js';
import { templates } from './program-templates.js';
import { changeLines, selectionName, slotNames } from './program-texts.js';
import { weekBars } from './program-week.js';
import { profileSetting } from './temperature-input.js';
import { isRunByHomeAssistant } from './view.js';

export function programTab(panel) {
  const { view, draft, t } = panel;
  if (!view?.available) {
    return [
      noDeviceCard(panel, draft.isDirty() && t.result.draftKept),
      templates(panel, { editable: false }),
    ];
  }
  draft.follow(view);
  draft.holdDay(panel.open.range || panel.open.copy);
  const writable = isProgram(view.rows) && view.editable === true;
  const editable = writable && !panel.busy; // busy only disables, it does not change the layout
  return [
    message(panel, { writable, editable }),
    h('div.programColumns', null,
      weekCard(panel, editable),
      isProgram(view.rows) && dayEditor(panel, editable),
      templates(panel, { editable, folded: writable })),
    h('p.small.programMeta', null, `${t.program.lastRead}: ${panel.readTime()} · ${t.program.mode}: ${modeName(panel)}`),
    saveBar(panel, editable),
  ];
}

function modeName({ view, t }) {
  const name = t.mode[view.mode] ?? t.mode.unknown;
  return isRunByHomeAssistant(view) ? `${name} · ${t.program.runByHomeAssistant}` : name;
}

/** One message at a time, the one to act on first. An unconfirmed setting is explained above all tabs. */
function message(panel, { writable, editable }) {
  const { view, draft, feedback, t: { program } } = panel;
  const isOutdated = draft.isOutdated(view);
  if (feedback.isErrorAt('program')) return feedback.at('program', isOutdated && !panel.isPending() && compareButtons(panel, editable));
  if (panel.isPending()) return null;
  if (!writable) return noticeBox('', 'lock', {}, lockText(panel));
  if (isOutdated) {
    const slots = draft.conflicts(view);
    const text = slots.length ? program.conflict(slots.length, slotNames(panel, slots)) : program.changedOnDevice;
    return noticeBox('warn', 'info', { id: slots.length ? 'conflict' : 'outdated' }, h('span', null, text), compareButtons(panel, editable));
  }
  return draft.isRestored && draft.isDirty() ? h('p.notice.restoredNote', null, program.restored) : null;
}

/** The program on the thermostat changed meanwhile: put the draft on top of it, or choose where both changed. */
function compareButtons({ view, draft, t: { program } }, editable) {
  const button = (id, label, onclick, type = 'button') => h(type, { id, disabled: !editable, onclick }, label);
  if (!draft.conflicts(view).length) {
    return [h('span.small', null, program.compareNote), button('draft-compare', program.compare, () => draft.merge(), 'button.primary')];
  }
  return h('div.actions', null,
    button('conflict-mine', program.keepMine, () => draft.merge(), 'button.primary'),
    button('conflict-device', program.keepDevice, () => draft.merge(true)));
}

/** Why the program is read-only: the specific cause when the server names one. */
function lockText({ view, t }) {
  return t.program.lock[view.lock_reason] ?? t.program.lock[view.reason] ?? t.shell.failure.unavailable;
}

function weekCard(panel, editable) {
  const { view, draft, t } = panel;
  const rows = draft.isDirty() ? draft.rows : view.rows;
  const next = nextTransition(view.rows, panel.hass?.config?.time_zone);
  return h('section.surface.programCard', null,
    h('h2', null, t.program.heading),
    h('p.muted', null, next
      ? `${t.program.nextChange}${t.shortDays[next.day]} ${timeLabel(next.slot)} · ${t.profile[next.profile]}`
      : t.program.readFromDevice),
    panel.isPhone
      ? [weekBars(panel, rows, editable), h('p.small.touchHint', null, t.program.phoneHint)]
      : [programGrid(panel, rows, editable), selectionTools(panel, editable), h('p.small', null, t.program.gridHint)],
    profileLegend(panel));
}

function selectionTools(panel, editable) {
  const { draft, t: { program } } = panel;
  const button = (id, label, onclick) => h('button', { id, disabled: !editable, onclick }, label);
  if (!draft.chosen.size) {
    return h('div.actions', null,
      button('quick-weekdays', program.selectWeekdays, () => draft.selectDays([0, 1, 2, 3, 4])),
      button('quick-weekend', program.selectWeekend, () => draft.selectDays([5, 6])));
  }
  return h('div.selection', null,
    h('b', { id: 'selection-name' }, program.selected(selectionName(panel, draft.chosen))),
    h('div.chips', { role: 'group', 'aria-labelledby': 'selection-name' }, paintButtons(panel, editable),
      h('button.quiet', { id: 'quick-clear', disabled: !editable, onclick: () => draft.select([]) }, program.clearSelection)));
}

function paintButtons(panel, editable) {
  const { draft, t } = panel;
  const paint = (event, profile) => {
    draft.paint(profile);
    const byKeyboard = event.detail === 0;
    if (byKeyboard && !draft.chosen.size) focusCell(panel, draft.focusSlot); // these buttons are gone now
  };
  return PROFILES.map(profile => h('button', {
    id: 'paint-' + profile, class: profile, 'data-paint': profile, disabled: !editable, onclick: event => paint(event, profile),
  }, h('i.dot', null), t.profile[profile]));
}

/** The colours mean nothing without their temperatures; tapping one opens it. */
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
    h('div.chips.profileLegend', null, PROFILES.map(chip)),
    edited && h('div.legendEditor', { class: edited },
      h('b', null, t.program.profileTemperature[edited]),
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
    }, h('span', null, format.celsius(shown))),
    temperatures.isSending(setting) && h('span.small.sending', null, t.common.sending));
}

/** Only there while something can be saved, undone or has just been saved. */
function saveBar(panel, editable) {
  const { draft, feedback, t } = panel;
  const saving = feedback.isSaving('program');
  const isDirty = draft.isDirty();
  const done = !feedback.isErrorAt('program') && feedback.at('program');
  if (!isDirty && !draft.undoSteps.length) return done && h('div.saveBar', { key: 'save-bar' }, done);
  const lines = changeLines(panel, draft.changes());
  const discard = async () => {
    const { program } = t;
    if (await panel.dialogs.ask({ title: program.discardQuestion, lines, confirm: program.discardConfirm, danger: true })) draft.discard();
  };
  return h('div.saveBar', { key: 'save-bar' },
    h('div.changes', null, saving ? feedback.waitText(t.program.savingNote)
      : done || (isDirty ? lines.map(line => h('div', null, line)) : t.program.nothingToSave)),
    h('div.actions', null,
      h('button.quiet', { id: 'draft-undo', disabled: !editable || !draft.undoSteps.length, onclick: () => draft.undo() }, t.program.undo),
      h('button.quiet', { id: 'draft-discard', disabled: panel.busy || !isDirty, onclick: () => void discard() }, t.program.discard),
      h('button.primary', {
        id: 'draft-save',
        disabled: !editable || !draft.canSave(),
        'aria-busy': saving ? 'true' : undefined,
        onclick: () => void draft.save(),
      }, saving ? t.program.saving : t.common.save)));
}
