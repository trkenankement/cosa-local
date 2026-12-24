/* The frame around the tabs: title, connection state, device list, tabs and messages. */
import { h } from './dom.js';
import { entryLabels } from './entries.js';
import { glyph } from './icons.js';
import { CSS } from './styles.js';
import { deviceTab } from './tab-device.js';
import { generalTab } from './tab-general.js';
import { programTab } from './tab-program.js';
import { statisticsTab } from './tab-statistics.js';

const DRAW_TAB = { general: generalTab, program: programTab, statistics: statisticsTab, device: deviceTab };
export const TABS = Object.keys(DRAW_TAB);

export function drawPanel(panel) {
  const page = panel.admin ? pageContent(panel) : [h('p', null, panel.t.shell.denied)];
  return [
    spokenMessages(panel),
    panel.cache.get('style', [], () => h('style', null, CSS)),
    panel.narrow && h('div.header', null, h('ha-menu-button', { hass: panel.hass, narrow: panel.narrow })),
    h('main', null, masthead(panel), page),
  ].flat();
}

function pageContent(panel) {
  const { t, feedback, resync } = panel;
  feedback.beginDrawing();
  const tab = DRAW_TAB[panel.tab](panel); // first: it tells which messages found their place
  const message = readMessage(panel);
  return [
    isSimulation(panel) && h('p.notice.simNotice', null, t.shell.simulationNotice),
    deviceList(panel),
    tabList(panel),
    h('div.status', {
      id: 'panelMessage', class: isFailure(message) ? 'error' : '', 'aria-hidden': 'true',
    }, messageText(t, message)),
    resync.notice(!feedback.offersResync()),
    feedback.aboveTab(),
    h('div.tabPanel', { key: 'tab-' + panel.tab, id: 'tabpanel', role: 'tabpanel', 'aria-labelledby': 'tab-' + panel.tab }, tab),
    footer(panel),
  ];
}

function isSimulation({ view, entries, entry }) {
  return view?.simulation === true || entries.find(item => item.entry_id === entry)?.simulation === true;
}

function masthead(panel) {
  const { t, admin, busy, resync } = panel;
  return h('div.top.masthead', null,
    h('div', null, h('h1', null, t.shell.title)),
    h('div.mastRight', null,
      connectionPill(panel),
      admin && h('button.refresh', {
        id: 'refresh', 'aria-label': t.shell.refresh, title: t.shell.refresh, disabled: busy || resync.isRunning,
        onclick: () => void panel.reload(),
      }, glyph('refresh'))));
}

/** A simulation is never shown as a green "Local". */
function connectionPill(panel) {
  const { pill } = panel.t.shell;
  const [text, tone] = connectionState(panel);
  return h('span.localStatus', { class: tone }, glyph('wifi'), pill[text]);
}

function connectionState(panel) {
  const { view, busy, resync } = panel;
  const { connected, live_ready: ready } = view?.status ?? {};
  if (panel.isPending() && (resync.isRunning || connected === true)) return ['waiting', 'waiting'];
  if (isSimulation(panel)) return ['simulation', 'sim'];
  if (!view) return busy ? ['reading', 'waiting'] : ['noData', 'offline']; // says nothing about the device yet
  if (connected !== true) return ['disconnected', 'offline'];
  return ready === true ? ['local', ''] : ['waitingForData', 'waiting'];
}

function deviceList(panel) {
  const { entries, entry, busy, temperatures, t: { shell } } = panel;
  if (entries.length < 2) return null;
  const names = entryLabels(entries, shell);
  return h('label.entrySelector', null, shell.chooseDevice, h('select', {
    id: 'device-select', value: entry, disabled: busy || temperatures.isActive(),
    onchange: event => panel.chooseDevice(event.target.value),
  }, entries.map((item, i) => h('option', { key: item.entry_id, value: item.entry_id }, names[i]))));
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
  return h('div.tabs', { role: 'tablist', onkeydown: move }, TABS.map(name => h('button', {
    id: 'tab-' + name,
    role: 'tab',
    'aria-controls': 'tabpanel',
    'aria-selected': panel.tab === name,
    tabindex: panel.tab === name ? 0 : -1,
    onclick: () => panel.go(name),
  }, panel.t.shell.tabs[name])));
}

/** Name of the message about reading, if any. The cards of two tabs and the notice about an unconfirmed setting
    already explain why nothing can be read. */
function readMessage(panel) {
  const { view, busy, tab, message } = panel;
  const explained = panel.isPending() || (['general', 'device'].includes(tab) && !(view?.available && view.control));
  if (isFailure(message) && explained) return null;
  return message ?? (!view && busy && !explained ? 'loading' : null);
}

const isFailure = message => message !== null && !['empty', 'loading'].includes(message);
const messageText = ({ shell }, message) => shell.failure[message] ?? shell[message] ?? '';

function footer({ view, t: { shell } }) {
  const version = view?.version ? ` · v${view.version}` : '';
  return h('div.footer', null, (view?.simulation ? shell.simulation : shell.localFooter) + version);
}

/** Two regions for screen readers that stay in place, otherwise they are not read out: news, and failures at once. */
function spokenMessages(panel) {
  // Also what a card already explains on screen, except while an unconfirmed setting explains everything.
  const isNews = panel.admin && isFailure(panel.message) && !panel.isPending();
  const message = isNews ? panel.message : panel.admin ? readMessage(panel) : null;
  const text = messageText(panel.t, message);
  const parts = [panel.feedback.spoken(), isFailure(message) ? ['', text] : [text, ''], panel.resync.spoken()];
  const join = index => parts.map(part => part[index]).filter(Boolean).join(' ');
  return [
    h('div.sr-only', { key: 'polite', role: 'status', 'aria-live': 'polite' }, panel.announcement || join(0)),
    h('div.sr-only', { key: 'urgent', role: 'alert' }, join(1)),
  ];
}
