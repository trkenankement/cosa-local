/* Overview: room, target temperature, mode, profiles and ventilation. */
import { commandButton, temperatureSteps } from './components.js';
import { h } from './dom.js';
import { glyph } from './icons.js';
import { PROFILES } from './program-model.js';
import { TARGET } from './temperature-input.js';

export function generalTab(panel) {
  const { view, feedback } = panel;
  const control = view?.available && view.control;
  if (!control) return [readings(panel), noControls(panel)];
  return [
    readings(panel),
    targetCard(panel, view),
    modeCard(panel, view),
    feedback.at('mode'),
    profileButtons(panel, view),
    feedback.at('profiles'),
    ventilationCard(panel, control),
    feedback.at('vent'),
  ];
}

/** After an unconfirmed write the controls stay in place, only locked. */
function isLockedForNow(panel, view) {
  return panel.isPending() && ['manual', 'schedule'].includes(view.mode);
}

function readings({ t, format, view }) {
  const room = view?.room ?? view?.control ?? {};
  const humidity = Number.isFinite(room.humidity) ? Math.round(room.humidity) : null;
  const tile = (label, value) => h('div.tile', null, h('div.label', null, label), h('div.value', null, value));
  return h('section.roomGrid', { 'aria-label': t.general.readings },
    tile(t.general.room, format.celsius(room.temperature)),
    tile(t.general.humidity, humidity === null ? '—' : format.turkish ? `%${humidity}` : `${humidity}%`));
}

function noControls({ t, view, busy, message }) {
  const { general } = t;
  const reason = view?.status?.connected === true ? general.noControlData
    : view ? general.unreachable
      : busy ? general.checking : t.shell.failure[message] ?? t.shell.failure.unavailable;
  return h('section.surface.controlEmpty', null, h('h2', null, general.controls), h('p', null, reason));
}

function targetCard(panel, view) {
  const { t, feedback, temperatures } = panel;
  const { control } = view;
  const { capabilities } = control;
  const target = temperatures.shown(TARGET, control.target);
  const effect = targetEffect(panel, view);
  return h('section.surface.hero', null,
    dial(panel, target, control.option),
    capabilities.manual_target === true || isLockedForNow(panel, view)
      ? [
        targetSteps(panel, target, capabilities.manual_target === true),
        feedback.at('dial'),
        effect && h('p.small.targetEffect', null, effect),
      ]
      : isOtherMode(view) ? h('p.small', null, t.general.targetOtherMode)
        : capabilities.normal && h('p.small', null, t.general.targetLocked),
    h('div.heatingLine', { class: control.heating ? 'active' : '' },
      glyph('flame'), control.heating ? t.general.heating : t.general.idle));
}

function targetSteps(panel, shown, allowed) {
  const { t, format } = panel;
  return h('div.dialSteps', null, temperatureSteps(panel, TARGET, {
    idPrefix: 'target-', shown, allowed, decrease: t.general.decreaseTarget, increase: t.general.increaseTarget,
  }, panel.temperatures.isSending(TARGET)
    ? h('span.small.sending', null, t.common.sending)
    : h('span.small', null, t.general.step(format.celsius(panel.dialStep)))));
}

/** What else happens when the user changes the target temperature. */
function targetEffect({ t }, { mode, control }) {
  if (PROFILES.includes(control.target_profile)) return t.general.changesProfile(t.profile[control.target_profile]);
  return mode === 'manual' && control.option === 'custom' ? '' : t.general.switchesToCustom;
}

function dial({ t, format }, target, option) {
  const label = `${t.general.target}: ${format.degrees(target)} · ${t.profile[option]}`;
  const text = (y, cls, content) => h('text.' + cls, { x: 160, y, 'text-anchor': 'middle' }, content);
  return h('div.dial', null, h('svg', { viewBox: '0 0 320 272', role: 'img', 'aria-label': label },
    dialTicks(target),
    text(142, 'dialLabel', t.general.target),
    text(197, 'target', format.degrees(target)),
    text(227, 'dialProfile', t.profile[option])));
}

function dialTicks(target) {
  const share = Math.max(0, Math.min(1, (target - 5) / 27)); // 5 to 32 °C
  return Array.from({ length: 49 }, (_, i) => {
    const angle = ((135 + (270 * i) / 48) * Math.PI) / 180;
    const major = i % 4 === 0;
    const at = radius => [160 + radius * Math.cos(angle), 151 + radius * Math.sin(angle)];
    const [x1, y1] = at(major ? 121 : 129);
    const [x2, y2] = at(138);
    return h('line.tick', { class: i / 48 <= share ? 'lit' : '', x1, y1, x2, y2, 'stroke-width': major ? 3.8 : 2.2 });
  });
}

/** Station or auto: the mode can be left from here, but the target belongs to the thermostat. */
function isOtherMode(view) {
  return !['schedule', 'manual', 'ventilation'].includes(view.mode);
}

function modeCard(panel, view) {
  const { t } = panel;
  const { option } = view.control;
  return h('section.surface.modeCard', null,
    h('h2', { id: 'modeHeading' }, t.general.modeHeading),
    h('div.modeGroup', { role: 'radiogroup', 'aria-labelledby': 'modeHeading' },
      modeRow(panel, view, 'schedule', t.general.weeklyProgram, 'calendar', {}),
      modeRow(panel, view, 'manual', t.mode.manual, 'hand', { profile: option })),
    h('p.modeNote', null, modeText(panel, view)),
    h('p.modeNote.profileNote', null, t.general.profileNote));
}

/** Why the settings of this card are not as usual. */
function modeText(panel, view) {
  const { general, mode } = panel.t;
  const { capabilities, window_detected: windowOpen } = view.control;
  if (view.mode === 'ventilation' || capabilities.normal || panel.isPending()) return null;
  if (windowOpen) return general.windowOpen;
  return isOtherMode(view) && canChangeMode(view) ? general.otherMode(mode[view.mode] ?? mode.unknown) : general.limits;
}

// Radio semantics, but only Tab and Enter/Space activate: arrow keys never write to the device.
function modeRow(panel, view, mode, label, icon, parameters) {
  const active = view.mode === mode;
  const id = 'mode-' + mode;
  return h('button.modeRow', {
    id,
    role: 'radio',
    'aria-checked': active,
    'aria-busy': panel.feedback.isBusyWith(id) ? 'true' : undefined,
    disabled: panel.busy || !canChangeMode(view),
    onclick: () => {
      if (!active) void panel.commands.control(mode, parameters, { slot: 'mode', button: id });
    },
  }, glyph(icon), h('span', null, label), h('i.radio', null));
}

function canChangeMode({ control: { capabilities } }) {
  return capabilities.mode_change ?? capabilities.normal;
}

function profileButtons(panel, view) {
  const { t, format } = panel;
  const { option } = view.control;
  return h('div.profileButtons', null, PROFILES.map(profile => {
    const temperature = format.celsius(view.profiles[profile]);
    return commandButton(panel, {
      type: 'button.' + profile,
      id: 'profile-' + profile,
      operation: 'manual',
      parameters: { profile },
      allowed: canChangeMode(view),
      isDone: view.mode === 'manual' && option === profile, // not disabled: that would take the keyboard focus away
      'aria-pressed': option === profile,
      'aria-label': `${t.profile[profile]} ${temperature}`,
      content: [
        glyph(profile),
        h('span.presetTitle', null, t.profile[profile]),
        h('b', null, temperature),
        option === profile && glyph('check', 'selectedMark'),
      ],
    });
  }));
}

function ventilationCard(panel, control) {
  const { t, format } = panel;
  const { capabilities, ventilation, rollback_at: end } = control;
  const needsDetection = !ventilation && capabilities.normal && !capabilities.ventilation_on && !control.detection;
  const endTime = ventilation && typeof end === 'string' ? new Date(end) : null;
  return h('section.surface.ventCard', null,
    h('div', null,
      h('div.ventTitle', null, glyph('wind'), t.general.ventilation),
      h('p', null, ventilation ? t.common.on : t.common.off),
      endTime && !Number.isNaN(endTime.valueOf())
        && h('p', null, `${t.general.ventilationEnd}: ${format.time(endTime, { hour: '2-digit', minute: '2-digit' })}`),
      needsDetection && h('p.small', { id: 'ventilationReason' }, t.general.ventilationNeedsDetection)),
    commandButton(panel, {
      type: ventilation ? 'button.pillAction.active' : 'button.pillAction',
      id: 'ventilation',
      operation: ventilation ? 'ventilation_off' : 'ventilation_on',
      allowed: ventilation ? capabilities.ventilation_off : capabilities.ventilation_on,
      'aria-describedby': needsDetection ? 'ventilationReason' : undefined,
      content: ventilation ? t.general.stopVentilation : t.general.startVentilation,
    }));
}
