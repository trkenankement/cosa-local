/* Device: settings of the thermostat, the boiler's water temperature and the state. Technical details are folded. */
import { boilerCalculation, boilerCard } from './boiler-card.js';
import { choice, commandButton, foldable, noticeBox, row } from './components.js';
import { h } from './dom.js';
import { heatingBand } from './heating-band.js';
import { noDeviceCard } from './no-device.js';
import { DIAL_STEPS } from './prefs.js';
import { PROFILES } from './program-model.js';

const DURATIONS = [15, 30, 45, 60, 75, 90];
const SIGNAL = [[-60, 'good'], [-75, 'fair'], [-Infinity, 'weak']]; // dBm

export function deviceTab(panel) {
  const { view } = panel;
  const live = view?.available === true;
  const locked = live && lockNotice(panel);
  return [
    live ? locked : noDeviceCard(panel),
    h('div.columns', null,
      h('div.stack', null, settings(panel, live, Boolean(locked) || panel.isPending()), live && statusCard(panel, view.control)),
      h('div.stack', null,
        live && boilerCard(panel),
        view?.last_action && lastAction(panel, view.last_action),
        view && technical(panel))),
  ];
}

/** Why settings are locked; nothing when they are writable. The notice above all tabs explains an unconfirmed setting. */
function lockNotice(panel) {
  const { view, t: { device: { banner } } } = panel;
  const { capabilities, ventilation, window_detected: windowOpen } = view.control ?? {};
  if (panel.isPending() || !view.control || capabilities.normal === true) return null;
  // The mode is ventilation as well while a window is open.
  const [icon, title, text] = windowOpen ? ['window', banner.window, banner.windowBody]
    : view.mode === 'ventilation' || ventilation === true ? ['wind', banner.ventilation, banner.ventilationBody] : ['lock', banner.locked, banner.lockedBody];
  return noticeBox('', icon, { class: 'deviceBanner' }, h('b.bannerTitle', null, title), h('p', { id: 'lockReason' }, text));
}

// ---- settings; all but the last are written to the thermostat

function settings(panel, live, locked) {
  const { view, t, feedback } = panel;
  const lockedBy = locked ? 'lockReason' : undefined;
  return h('section.surface.deviceSettings', null,
    h('h2', null, t.device.settings),
    h('div.deviceRows', null,
      live && view.control && [windowDetection(panel, view.control, lockedBy), ventilationTime(panel, view.control, lockedBy)],
      live && heatingBand(panel, lockedBy)),
    feedback.at('device'),
    h('div.deviceRows.panelPrefs', null, stepSize(panel)));
}

function windowDetection(panel, { detection, capabilities }, lockedBy) {
  const { t } = panel;
  const allowed = capabilities.normal;
  return row('window', t.device.detection, h('div.settingValue', null,
    h('span', null, detection ? t.common.on : t.common.off),
    commandButton(panel, {
      type: 'button.toggle',
      id: 'window-detection',
      operation: 'window_detection',
      parameters: { enabled: !detection },
      allowed,
      role: 'switch',
      'aria-label': t.device.detection,
      'aria-checked': detection,
      'aria-describedby': panel.busy || !allowed ? lockedBy : undefined,
    })), t.device.detectionNote);
}

function ventilationTime(panel, { duration, capabilities }, lockedBy) {
  const { t } = panel;
  const allowed = capabilities.normal;
  return row('timer', t.device.duration, choice(panel, {
    id: 'window-duration',
    label: t.device.duration,
    options: DURATIONS.map(minutes => [minutes, `${minutes} ${t.unit.minutes}`]),
    value: duration,
    disabled: !allowed,
    onchange: value => void panel.commands.control('window_duration', { minutes: Number(value) }),
    'aria-describedby': panel.busy || !allowed ? lockedBy : undefined,
  }));
}

/** Kept in this browser only. */
function stepSize(panel) {
  const { t: { device }, format } = panel;
  return row('gear', device.dialStep, choice(panel, {
    id: 'dial-step',
    label: device.dialStep,
    options: DIAL_STEPS.map(step => [step, format.celsius(step)]),
    value: panel.dialStep,
    onchange: value => {
      panel.dialStep = Number(value);
      panel.keepPreferences();
      panel.render();
    },
  }), device.dialStepNote);
}

// ---- state

function statusCard(panel, control) {
  const { t: { device } } = panel;
  const known = (value, yes, no) => (value === true ? yes : value === false ? no : '—');
  return h('section.surface.deviceInformation', null,
    h('h2', null, device.status),
    h('div.deviceRows', null,
      row('wifi', device.connection, connectionText(panel)),
      control && [
        row('battery', device.power, device.powerSource[control.powerSource] ?? '—'),
        row('signal', device.signal, signalText(panel, control.rssi)),
        row('window', device.window, known(control.window_detected, device.windowDetected, device.windowNotDetected)),
        // Read-only: the receiver ignores remote writes, so this points to the menu of the thermostat.
        row('lock', device.childLock, known(control.child_lock, device.childLocked, device.childUnlocked), device.childHint),
      ]));
}

function signalText({ t: { device } }, rssi) {
  return Number.isFinite(rssi) ? device.signalLevel[SIGNAL.find(([from]) => rssi >= from)[1]] : '—';
}

function connectionText({ view, t: { device } }) {
  if (view.status?.connected !== true) return device.disconnected;
  return view.status.live_ready === true ? device.connected : device.connectedNoData;
}

function lastAction({ t, format }, action) {
  const text = t.device.lastAction;
  const name = profile => (PROFILES.includes(profile) ? t.profile[profile] : '—');
  return h('section.surface.lastAction', null,
    h('h2', null, text.heading),
    h('p', null, `${name(action.previous)} → ${name(action.profile)}`),
    h('p.small', null, [format.dateTime(action.at), action.scheduled ? text.scheduled : text.guard, text.confirmed].join(' · ')));
}

// ---- technical details

function technical(panel) {
  const { view, t: { device: { technical: text } } } = panel;
  const group = (title, rows) => rows && h('div', null, h('h3', null, title), rows);
  return h('section.surface.folded', null, foldable(panel, 'technical', text.heading,
    group(text.connection, connectionRows(panel)),
    group(text.boiler, view.available && boilerCalculation(panel)),
    h('p.small', null, text.localNote)));
}

function connectionRows({ view, t, format }) {
  const { technical: text } = t.device;
  const { health, control, status } = view;
  const lastSetting = status?.pending_write === true ? text.waiting : status?.initialized === true ? text.confirmed : '—';
  return [
    health && [
      row('timer', text.uptime, Number.isFinite(health.uptime) ? format.longDuration(health.uptime) : '—'),
      row('calendar', text.since, format.dateTime(health.connected_at)),
      row('wifi', text.disconnects, String(health.disconnects ?? '—')),
      row('check', text.lastCommand, format.dateTime(health.last_confirmed_at)),
      row('refresh', text.latency, Number.isFinite(health.latency_ms) ? format.number(health.latency_ms / 1000, t.unit.seconds) : '—'),
      row('info', text.lastProblem, health.problem
        ? `${health.problem === 'disconnected' ? text.disconnected : text.unconfirmed} · ${format.dateTime(health.problem_at)}` : text.none),
      row('gear', text.firmware, `${health.receiver_firmware || '—'} / ${health.thermostat_firmware || '—'}`),
    ],
    control && row('signal', text.signal, format.number(control.rssi, 'dBm', 0)),
    row('shield', text.lastSetting, lastSetting),
  ];
}
