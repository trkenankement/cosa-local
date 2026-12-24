/* Overview: the target temperature on the dial, what decides it, and ventilation. */
import { commandButton, noticeBox, row, temperatureSteps } from './components.js';
import { h } from './dom.js';
import { glyph } from './icons.js';
import { PROFILES, nextTransition, plannedNow, timeLabel } from './program-model.js';
import { TARGET } from './temperature-input.js';
import { noDeviceCard } from './no-device.js';

export function generalTab(panel) {
  const { view, feedback, t } = panel;
  const control = view?.available && view.control;
  if (!control) return noDeviceCard(panel);
  return [
    control.window_detected && noticeBox('', 'window', { id: 'windowOpen' },
      h('b', null, t.general.windowOpen), h('p', null, t.general.windowOpenNote)),
    h('div.columns', null,
      targetCard(panel, view),
      h('div.stack', null, modeCard(panel, view), ventilationCard(panel, control), feedback.at('vent'))),
  ];
}

/** After an unconfirmed write the controls stay in place, only locked. */
function isLockedForNow(panel, view) {
  return panel.isPending() && ['manual', 'schedule'].includes(view.mode);
}

// ---- the target

function targetCard(panel, view) {
  const { t, feedback, dial, format } = panel;
  const { control } = view;
  const { capabilities } = control;
  const target = dial.shown(control.target);
  const allowed = capabilities.manual_target === true;
  const room = control.temperature ?? view.room?.temperature;
  const effect = targetEffect(panel, view);
  return h('section.surface.hero', { 'aria-label': t.general.readings },
    dial.draw({
      value: target, room, profile: control.option, allowed,
      content: [
        h('span.muted', null, t.general.targetShort),
        h('span.target', null, format.degrees(target)),
        h('span.roomNow', null, t.general.roomShort, ' ', h('b', null, format.celsius(room))),
      ],
    }),
    allowed || isLockedForNow(panel, view)
      ? [targetSteps(panel, target, allowed), stateLine(panel, control), feedback.at('dial'), effect && h('p.small.targetEffect', null, effect)]
      : [
        stateLine(panel, control),
        isOtherMode(view) ? h('p.small', null, t.general.targetOtherMode)
          : capabilities.normal && h('p.small', null, t.general.targetLocked),
      ]);
}

function targetSteps(panel, shown, allowed) {
  const { t } = panel;
  return h('div.dialSteps', null, temperatureSteps(panel, TARGET, {
    idPrefix: 'target-', shown, allowed, decrease: t.general.decreaseTarget, increase: t.general.increaseTarget,
  }, h('span.small.sending', { 'aria-hidden': 'true' }, panel.temperatures.isSending(TARGET) ? t.common.sending : '')));
}

function stateLine({ t: { general }, format }, { heating, window_detected: windowOpen, ventilation, humidity }) {
  const text = heating ? general.heating : windowOpen ? general.notHeatingWindow : ventilation ? general.notHeatingVentilation : general.idle;
  return h('div.stateLine', null,
    h('div.heatingLine', { class: heating ? 'active' : '' }, glyph(windowOpen && !heating ? 'window' : 'flame'), text),
    Number.isFinite(humidity) && h('div.muted', null, `${general.humidity} ${format.percent(Math.round(humidity))}`));
}

/** What else happens when the user changes the target temperature. */
function targetEffect({ t }, { mode, control }) {
  if (PROFILES.includes(control.target_profile)) return t.general.changesProfile(t.profile[control.target_profile]);
  if (mode === 'schedule') return t.general.stopsProgram;
  return control.option === 'custom' ? '' : t.general.switchesToCustom;
}

// ---- the weekly program, or one profile until the user says otherwise

/** Station or auto: the mode can be left from here, but the target belongs to the thermostat. */
function isOtherMode(view) {
  return !['schedule', 'manual', 'ventilation'].includes(view.mode);
}

function modeCard(panel, view) {
  const { t: { general }, feedback } = panel;
  return h('section.surface.modeCard', null,
    h('h2', { id: 'modeHeading' }, general.modeHeading),
    h('div.modeGroup', { role: 'radiogroup', 'aria-labelledby': 'modeHeading' },
      modeOption(panel, view, {
        id: 'mode-schedule', operation: 'schedule', parameters: {}, slot: 'mode', active: view.mode === 'schedule', icon: 'calendar',
        title: general.weeklyProgram, note: programNow(panel, view),
      }),
      h('p.small.modeNote', null, modeText(panel, view)),
      h('div.profileButtons', null, PROFILES.map(profile => profileOption(panel, view, profile)))),
    feedback.at('mode'),
    feedback.at('profiles'));
}

function profileOption(panel, view, profile) {
  const { t, format } = panel;
  const { option } = view.control;
  const isNow = view.mode === 'schedule' && option === profile;
  return modeOption(panel, view, {
    id: 'profile-' + profile, operation: 'manual', parameters: { profile }, slot: 'profiles',
    active: view.mode === 'manual' && option === profile, icon: profile, tone: profile,
    title: t.profile[profile],
    note: format.celsius(view.profiles[profile]) + (isNow ? ` · ${t.general.now}` : ''),
  });
}

// Radio semantics, but only Tab and Enter/Space activate: arrow keys never write to the device.
function modeOption(panel, view, { id, operation, parameters, slot, active, icon, tone = '', title, note }) {
  return h('button.option', {
    id,
    class: tone,
    role: 'radio',
    'aria-checked': active,
    'aria-busy': panel.feedback.isBusyWith(id) ? 'true' : undefined,
    disabled: panel.busy || !canChangeMode(view),
    onclick: () => {
      if (!active) void panel.commands.control(operation, parameters, { slot, button: id });
    },
  }, glyph(icon), h('span.optionText', null, h('b', null, title), ' ', h('span.muted', null, note)), active && glyph('check', 'selectedMark'));
}

/** "Now Home · next: 23:00 Sleep" */
function programNow({ hass, t }, view) {
  const zone = hass?.config?.time_zone;
  const now = plannedNow(view.rows, zone);
  const next = nextTransition(view.rows, zone);
  if (!now) return t.general.programUnknown;
  const name = t.profile[now.profile];
  const current = view.mode === 'schedule' ? t.general.nowIs(name) : t.general.nowWouldBe(name);
  if (!next) return current;
  const day = next.day === now.day ? '' : `${t.shortDays[next.day]} `;
  return `${current} · ${t.general.next}: ${day}${timeLabel(next.slot)} ${t.profile[next.profile]}`;
}

/** What choosing a profile means now, or why the settings of this card are locked. */
function modeText(panel, view) {
  const { general, mode } = panel.t;
  const { capabilities, window_detected: windowOpen } = view.control;
  if (windowOpen && !capabilities.normal && !panel.isPending()) return general.lockedByWindow;
  if (view.mode === 'ventilation') return general.lockedByVentilation;
  if (!capabilities.normal && !panel.isPending()) {
    return isOtherMode(view) && canChangeMode(view) ? general.otherMode(mode[view.mode] ?? mode.unknown) : general.limits;
  }
  return view.mode === 'manual' ? general.chosenByHand : general.profileNote;
}

function canChangeMode({ control: { capabilities } }) {
  return capabilities.mode_change ?? capabilities.normal;
}

// ---- ventilation

function ventilationCard(panel, control) {
  const { t: { general }, t } = panel;
  const { capabilities, ventilation, duration } = control;
  const needsDetection = !ventilation && capabilities.normal && !capabilities.ventilation_on && !control.detection;
  const label = ventilation ? general.stopVentilation : general.startVentilation(`${duration} ${t.unit.minutes}`);
  return h('section.surface.ventCard', null, row('wind', general.ventilation, commandButton(panel, {
    type: ventilation ? 'button.primary' : 'button',
    id: 'ventilation',
    operation: ventilation ? 'ventilation_off' : 'ventilation_on',
    allowed: ventilation ? capabilities.ventilation_off : capabilities.ventilation_on,
    'aria-label': `${general.ventilation}: ${label}`,
    'aria-describedby': 'ventilationNote',
    content: label,
  }), h('span', { id: 'ventilationNote' }, ventilation ? ventilationState(panel, control.rollback_at)
    : needsDetection ? general.ventilationNeedsDetection : general.ventilationNote)));
}

function ventilationState({ t: { common, general }, format }, end) {
  const time = typeof end === 'string' ? new Date(end) : null;
  if (!time || Number.isNaN(time.valueOf())) return common.on;
  return general.ventilationUntil(format.time(time, { hour: '2-digit', minute: '2-digit' }));
}
