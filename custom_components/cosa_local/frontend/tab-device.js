/* Device: settings of the thermostat, its state and technical details. */
import { boilerCard } from './boiler-card.js';
import { choice, commandButton, foldable, row } from './components.js';
import { h } from './dom.js';
import { heatingBand } from './heating-band.js';
import { PROFILES } from './program-model.js';

const DURATIONS = [15, 30, 45, 60, 75, 90];
const DIAL_STEPS = [0.1, 0.2];

export function deviceTab(panel) {
  const { view } = panel;
  const live = view?.available === true;
  const banner = lockBanner(panel);
  const settings = live && thermostatSettings(panel, Boolean(banner) || panel.isPending());
  return [
    banner,
    h('div.deviceGrid', { class: live ? 'split' : '' },
      settings,
      statusCard(panel, live ? view.control : null),
      live && boilerCard(panel)),
    preferences(panel),
    view?.last_action && lastAction(panel, view.last_action),
    view?.health && healthCard(panel, view.health),
    advanced(panel),
  ];
}

// ---- why settings are locked; null when they are writable

function lockBanner(panel) {
  const { view, busy, message, t: { device: { banner }, shell, common } } = panel;
  const { capabilities, ventilation } = view?.control ?? {};
  if (!view && busy) return bannerBox(banner.reading);
  if (!view?.available) {
    const retry = h('button.pillAction', { id: 'device-retry', disabled: busy, onclick: () => void panel.reload() }, common.tryAgain);
    return bannerBox(view ? banner.unreachable : shell.failure[message] ?? shell.failure.unavailable, banner.unreachableBody, retry);
  }
  // The notice above all tabs explains an unconfirmed setting.
  if (panel.isPending() || !view.control || capabilities?.normal === true) return null;
  return view.mode === 'ventilation' || ventilation === true
    ? bannerBox(banner.ventilation, banner.ventilationBody)
    : bannerBox(banner.locked, banner.lockedBody);
}

function bannerBox(title, body, button) {
  return h('div.notice.deviceBanner', null,
    h('div.bannerText', null,
      h('div.bannerTitle', { id: body ? undefined : 'lockReason' }, title),
      body && h('p', { id: 'lockReason' }, body)),
    button);
}

// ---- settings written to the thermostat

function thermostatSettings(panel, locked) {
  const { view, t, feedback } = panel;
  const lockedBy = locked ? 'lockReason' : undefined;
  const rows = [
    view.control && [windowDetection(panel, view.control, lockedBy), ventilationTime(panel, view.control, lockedBy)],
    heatingBand(panel, lockedBy),
  ].flat(Infinity).filter(Boolean);
  if (!rows.length) return null;
  return h('section.surface.deviceSettings', null,
    h('h2', null, t.device.settings), h('div.deviceRows', null, rows), feedback.at('device'));
}

function windowDetection(panel, { detection, capabilities }, lockedBy) {
  const { t } = panel;
  const allowed = capabilities.normal;
  return row('shield', t.device.detection, h('div.settingValue', null,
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
    })));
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

// ---- state

function statusCard(panel, control) {
  const { t: { device }, format } = panel;
  const known = (value, yes, no) => (value === true ? yes : value === false ? no : '—');
  return h('section.surface.deviceInformation', null,
    h('h2', null, device.status),
    h('div.deviceRows', null,
      row('wifi', device.connection, connectionText(panel)),
      control && [
        row('power', device.power, device.powerSource[control.powerSource] ?? '—'),
        row('signal', device.signal, format.number(control.rssi, 'dBm', 0)),
        row('window', device.window, known(control.window_detected, device.windowDetected, device.windowNotDetected)),
        row('lock', device.childLock, childLock(device, control.child_lock)),
      ]));
}

function connectionText({ view, t: { device } }) {
  if (!view) return '—';
  if (view.status?.connected !== true) return device.disconnected;
  return view.status.live_ready === true ? device.connected : device.connectedNoData;
}

/** Read-only: the receiver ignores remote writes, so this points to the menu of the thermostat. */
function childLock(device, locked) {
  const state = locked === true ? device.childLocked : locked === false ? device.childUnlocked : device.childUnknown;
  return h('div.lockValue', null, h('span', null, state), h('span.lockHint', null, device.childHint));
}

/** Kept in the panel only, used by the dial on the overview. */
function preferences(panel) {
  const { t: { device }, format } = panel;
  return h('section.surface.panelSettings', null,
    h('h2', null, device.preferences),
    h('div.panelPrefs.deviceRows', null,
      row('gear', device.dialStep, choice(panel, {
        id: 'dial-step',
        label: device.dialStep,
        options: DIAL_STEPS.map(step => [step, format.celsius(step)]),
        value: panel.dialStep,
        onchange: value => {
          panel.dialStep = Number(value);
          panel.render();
        },
      })),
      h('p.small', null, device.preferencesNote)));
}

function lastAction({ t, format }, action) {
  const text = t.device.lastAction;
  const name = profile => (PROFILES.includes(profile) ? t.profile[profile] : '—');
  return h('section.surface', null,
    h('h2', null, text.heading),
    h('p', null, format.dateTime(action.at)),
    h('p', null, `${name(action.previous)} → ${name(action.profile)}`),
    h('p', null, action.scheduled ? text.scheduled : text.guard),
    h('p.small', null, text.confirmed));
}

function healthCard({ t, format }, health) {
  const text = t.device.health;
  const problem = health.problem === 'disconnected' ? text.disconnected : text.unconfirmed;
  const lines = [
    [text.since, format.dateTime(health.connected_at)],
    [text.uptime, health.uptime === null || health.uptime === undefined
      ? '—' : `${Math.floor(health.uptime / 60)} ${t.unit.minutes}`],
    [text.disconnects, String(health.disconnects)],
    [text.lastCommand, format.dateTime(health.last_confirmed_at)],
    [text.latency, health.latency_ms === null || health.latency_ms === undefined ? '—' : `${health.latency_ms} ms`],
    [text.lastProblem, health.problem ? `${problem} · ${format.dateTime(health.problem_at)}` : '—'],
    [text.firmware, `${health.receiver_firmware || '—'} / ${health.thermostat_firmware || '—'}`],
  ];
  return h('section.surface', null,
    h('h2', null, text.heading), lines.map(([label, value]) => row('info', label, value)), h('p.small', null, text.note));
}

function advanced(panel) {
  const { view, t } = panel;
  const text = t.device.advanced;
  const status = view?.status ?? {};
  const lastSetting = status.pending_write === true ? text.waiting : status.initialized === true ? text.confirmed : '—';
  return foldable(panel, 'advanced', text.heading,
    h('div.deviceRows', null,
      row('gear', text.mode, view?.available ? t.mode[view.mode] ?? t.mode.unknown : '—'),
      row('info', text.data, status.live_ready === true ? text.ready : text.notReady),
      row('shield', text.lastSetting, lastSetting)),
    h('p', null, text.localNote),
    view && !view.simulation && h('div.notice', null, text.localOnly));
}
