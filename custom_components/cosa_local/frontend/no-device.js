/* What stands in place of the controls while the thermostat's state is unknown: why, and what the user can do. */
import { h } from './dom.js';
import { glyph } from './icons.js';

export const SETTINGS = '/config/integrations/integration/cosa_local';

/** ``note``: something of this tab that the user may worry about. */
export function noDeviceCard(panel, note) {
  const { view, busy } = panel;
  const { title, lines, icon = 'wifi', actions = [] } = !view && busy ? { title: panel.t.general.checking, lines: [] } : explain(panel);
  return h('section.surface.noDevice', { id: 'no-device' },
    glyph(icon), h('h2', null, title), lines.filter(Boolean).map(line => h('p', null, line)),
    note && h('p', null, note), view && readings(panel), h('div.actions', null, actions));
}

/** Never seen since Home Assistant started: this can be a new thermostat or one that is only off. */
export const hasNotConnected = view => view?.status?.connected !== true && Boolean(view?.health) && !view.health.connected_at;

function explain(panel) {
  const { view, message, busy, t: { noDevice, shell, common } } = panel;
  const retry = (type = 'button.primary') => h(type, {
    id: 'device-retry', disabled: busy, onclick: () => void panel.reload(),
  }, common.tryAgain);
  if (!view) return { title: shell.failure[message] ?? shell.failure.unavailable, lines: [], actions: [retry()] };
  if (view.status?.connected === true) return { title: noDevice.noData, lines: [noDevice.noDataNote], icon: 'timer', actions: [retry()] };
  if (hasNotConnected(view)) {
    return {
      title: noDevice.notConnected, lines: [noDevice.firstTime, noDevice.before],
      actions: [h('a.button', { id: 'open-settings', href: SETTINGS }, noDevice.openSettings), retry('button')],
    };
  }
  return { title: noDevice.offline, lines: [lastSeen(panel), noDevice.offlineNote], actions: [retry()] };
}

function lastSeen({ view, format, t: { noDevice } }) {
  const { problem, problem_at: at } = view.health ?? {};
  return problem === 'disconnected' && at ? noDevice.lostAt(format.dayTime(at)) : null;
}

/** The room is known a little earlier than the settings. */
function readings({ view: { room }, format, t: { general } }) {
  const known = [
    Number.isFinite(room?.temperature) && [general.room, format.celsius(room.temperature)],
    Number.isFinite(room?.humidity) && [general.humidity, format.percent(Math.round(room.humidity))],
  ].filter(Boolean);
  return known.length > 0 && h('div.facts', { 'aria-label': general.readings, role: 'group' },
    known.map(([label, value]) => h('div.fact', null, h('span.muted', null, label), h('b', null, value))));
}
