/* The frame around the tabs: device, connection state, tabs and messages. */
import { h } from './dom.js';
import { entryLabels } from './entries.js';
import { glyph } from './icons.js';
import { hasNotConnected, noDeviceCard, whyNotLoaded } from './no-device.js';
import { CSS } from './styles.js';
import { deviceTab } from './tab-device.js';
import { generalTab } from './tab-general.js';
import { programTab } from './tab-program.js';
import { statisticsTab } from './tab-statistics.js';

const DRAW_TAB = { general: generalTab, program: programTab, statistics: statisticsTab, device: deviceTab };
export const TABS = Object.keys(DRAW_TAB);

export function drawPanel(panel) {
  return [
    spokenMessages(panel),
    panel.cache.get('style', [], () => h('style', null, CSS)),
    h('header.top', null, topRow(panel), panel.admin && tabList(panel)),
    h('main', null, panel.admin ? pageContent(panel) : h('p', null, panel.t.shell.denied)),
    panel.dialogs.draw(),
  ].flat();
}

function pageContent(panel) {
  const { t, feedback, resync } = panel;
  feedback.beginDrawing();
  const tab = panel.isLoaded ? DRAW_TAB[panel.tab](panel) : notLoadedCard(panel); // first: it tells which messages found their place
  const message = readMessage(panel);
  return [
    isSimulation(panel) && h('p.notice.simNotice', null, t.shell.simulationNotice),
    message && h('p.notice', {
      id: 'panelMessage', class: isFailure(message) ? 'error' : '', 'aria-hidden': 'true',
    }, messageText(panel, message)),
    !feedback.isExplained() && resync.notice(),
    feedback.aboveTab(),
    h('div.tabPanel', { key: 'tab-' + panel.tab, id: 'tabpanel', role: 'tabpanel', 'aria-labelledby': 'tab-' + panel.tab }, tab),
    footer(panel),
  ];
}

/** Instead of every tab: nothing can be read or changed. */
function notLoadedCard(panel) {
  return noDeviceCard(panel, panel.tab === 'program' && panel.draft.isDirty() && panel.t.result.draftKept);
}

function isSimulation({ view, entries, entry }) {
  return view?.simulation === true || entries.find(item => item.entry_id === entry)?.simulation === true;
}

function topRow(panel) {
  const { t, admin, busy, resync } = panel;
  return h('div.bar1', null,
    panel.narrow && h('ha-menu-button', { hass: panel.hass, narrow: panel.narrow }),
    h('div.name', null, deviceName(panel)),
    connectionPill(panel),
    admin && h('button.round', {
      id: 'refresh', 'aria-label': t.shell.refresh, title: t.shell.refresh, disabled: busy || resync.isRunning,
      onclick: () => void panel.reload(),
    }, glyph('refresh')));
}

/** With several devices the name is a list to choose from. */
function deviceName(panel) {
  const { entries, entry, busy, temperatures, t: { shell } } = panel;
  const names = entryLabels(entries, { localDevice: shell.localDevice, simulation: shell.pill.simulation });
  if (entries.length < 2) {
    return names.length ? h('h1', { title: names[0] }, names[0]) : h('h1', null, shell.title);
  }
  return [
    h('h1.sr-only', null, shell.title),
    h('div.entrySelector', null, h('select', {
      id: 'device-select', 'aria-label': shell.chooseDevice, value: entry, disabled: busy || temperatures.isActive(),
      onchange: event => void panel.chooseDevice(event.target.value),
    }, entries.map((item, i) => h('option', { key: item.entry_id, value: item.entry_id }, names[i])))),
  ];
}

/** A simulation is never shown as a green "Connected". */
function connectionPill(panel) {
  const [text, tone] = connectionState(panel);
  return h('span.localStatus', { class: tone }, h('span', null, panel.t.shell.pill[text]));
}

function connectionState(panel) {
  const { view, busy, resync } = panel;
  if (panel.hass?.connected === false) return ['noHomeAssistant', 'offline'];
  const { connected, live_ready: ready } = view?.status ?? {};
  if (panel.isPending() && (resync.isRunning || connected === true)) return ['waiting', 'waiting'];
  if (isSimulation(panel)) return ['simulation', 'sim'];
  if (!view) return busy ? ['reading', 'waiting'] : ['noData', 'offline']; // says nothing about the device yet
  if (connected !== true) return ['disconnected', 'offline'];
  return ready === true ? ['connected', ''] : ['waitingForData', 'waiting'];
}

function tabList(panel) {
  const move = event => {
    const at = TABS.indexOf(panel.tab);
    const next = {
      ArrowRight: TABS[(at + 1) % TABS.length],
      ArrowLeft: TABS[(at + TABS.length - 1) % TABS.length],
      Home: TABS[0],
      End: TABS[TABS.length - 1],
    }[event.key];
    if (!next) return;
    event.preventDefault();
    panel.go(next);
    panel.focusTab();
  };
  return h('div.tabs', { role: 'tablist', 'aria-label': panel.t.shell.title, onkeydown: move }, TABS.map(name => h('button', {
    id: 'tab-' + name,
    role: 'tab',
    'aria-controls': 'tabpanel',
    'aria-selected': panel.tab === name,
    tabindex: panel.tab === name ? 0 : -1,
    onclick: () => panel.go(name),
  }, panel.t.shell.tabs[name])));
}

/** Name of the message about reading, if any. The cards of three tabs and the notice about an unconfirmed setting
    already explain why nothing can be read. */
function readMessage(panel) {
  const { view, busy, tab, message } = panel;
  const explained = panel.isPending() || !panel.isLoaded || (tab !== 'statistics' && !(view?.available && (view.control || tab === 'program')));
  if (isFailure(message) && explained) return null;
  return message ?? (!view && busy && !explained ? 'loading' : null);
}

const isFailure = message => message !== null && !['empty', 'loading'].includes(message);

function messageText(panel, message) {
  const { view, t: { shell, noDevice } } = panel;
  if (message === 'notLoaded' && !panel.isLoaded) return whyNotLoaded(panel).title;
  const isGone = message === 'unavailable' && view && view.status?.connected !== true;
  if (isGone) return hasNotConnected(view) ? noDevice.notConnected : noDevice.offline;
  return shell.failure[message] ?? shell[message] ?? '';
}

function footer({ view, t: { shell } }) {
  const version = view?.version ? ` · v${view.version}` : '';
  return h('div.footer', null, (view?.simulation ? shell.simulation : shell.localFooter) + version);
}

/** Two regions for screen readers that stay in place, otherwise they are not read out: news, and failures at once. */
function spokenMessages(panel) {
  // Also what a card already explains on screen, except while an unconfirmed setting explains everything.
  const isNews = panel.admin && isFailure(panel.message) && !panel.isPending();
  const message = isNews ? panel.message : panel.admin ? readMessage(panel) : null;
  const text = messageText(panel, message);
  const parts = [panel.feedback.spoken(), isFailure(message) ? ['', text] : [text, ''], panel.resync.spoken()];
  const join = index => parts.map(part => part[index]).filter(Boolean).join(' ');
  return [
    h('div.sr-only', { key: 'polite', role: 'status', 'aria-live': 'polite' }, panel.announcement || join(0)),
    h('div.sr-only', { key: 'urgent', role: 'alert' }, join(1)),
  ];
}
