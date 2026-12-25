/* Cosa Local panel for Home Assistant: the element, reading the device and one visit's state.
   Local modules only: no external requests and no analytics. */
import { Commands } from './commands.js';
import { Dialogs } from './dialogs.js';
import { TargetDial } from './dial.js';
import { Cache, FocusKeeper, patch } from './dom.js';
import { entryToShow, isLoaded, isStarting, knownEntries } from './entries.js';
import { ReadTimeout, reportFailure } from './failures.js';
import { Feedback } from './feedback.js';
import { Formatter } from './format.js';
import { closedBandEditor } from './heating-band.js';
import { OwnTemplates } from './own-templates.js';
import { keepPreferences, restorePreferences } from './prefs.js';
import { ProgramDraft } from './program-draft.js';
import { GridDrag } from './program-grid.js';
import { Resync } from './resync.js';
import { TABS, drawPanel } from './shell.js';
import { HomeReport } from './home-report.js';
import { Statistics } from './statistics.js';
import { forget, recall, remember, rememberedNames } from './storage.js';
import { TemperatureInput } from './temperature-input.js';
import { textsFor } from './texts.js';
import { checkedView } from './view.js';

const POLL = 5000;
const POLL_SOON = 1500; // locked by another command or being loaded: normally a moment
const READ_ENTRIES = 10000; // a device can be renamed, removed, reloaded or switched off
const READ_TIMEOUT = 15000;
const MISSED_POLLS = 3;

class CosaLocalPanel extends HTMLElement {
  static RESYNC = Resync.TIMING;

  #hass;
  #narrow;
  #drawing = [];
  #phone = window.matchMedia('(max-width: 650px)');
  #focus;
  #soonTimer;
  #polling = null;
  #missedPolls = 0;
  #started = false;
  #readAt = null;

  // What is shown
  entries = [];
  entry = null;
  view = null; // last answer about the device
  tab = TABS[0];
  message = null; // about reading: 'empty' or a reason of failures.js
  open = {}; // folded parts
  editedProfile = null;
  dialStep = 0.1;
  band = closedBandEditor();
  announcement = '';
  format = new Formatter();

  busy = false; // a command or a requested read is running
  epoch = 0; // counts visits, devices and commands: answers to an older one are ignored
  lastEntryRetry = 0;
  localizeReason = null; // Home Assistant's own texts why an entry did not start
  pollTimer = null;

  cache = new Cache();
  feedback = new Feedback(this);
  commands = new Commands(this);
  dialogs = new Dialogs(this);
  temperatures = new TemperatureInput(this);
  resync = new Resync(this);
  draft = new ProgramDraft(this);
  gridDrag = new GridDrag(this);
  dial = new TargetDial(this);
  ownTemplates = new OwnTemplates(this);
  stats = new Statistics(this);
  report = new HomeReport(this);

  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.#focus = new FocusKeeper(this.shadowRoot, () => this.focusTab());
  }

  get t() { return textsFor(this.#hass?.language); }

  get admin() { return this.#hass?.user?.is_admin === true; }

  // ---- set by Home Assistant

  get hass() { return this.#hass; }

  set hass(value) {
    const before = this.#hass;
    const wasAdmin = this.admin;
    const wasDark = this.classList.contains('dark');
    this.#hass = value;
    this.classList.toggle('dark', value?.themes?.darkMode === true);
    this.format = new Formatter(value);
    if (before?.user?.id !== value?.user?.id || wasAdmin !== this.admin || before?.connection !== value?.connection) {
      if (value?.user) this.#forgetOtherUsers();
      this.#endVisit();
      this.stats.resetPeriod();
      this.render();
    } else if (before?.language !== value?.language || before?.connected !== value?.connected || wasDark !== this.classList.contains('dark')) this.render();
    const menu = this.shadowRoot.querySelector('ha-menu-button');
    if (menu) menu.hass = value;
    this.#start();
  }

  get narrow() { return this.#narrow; }

  set narrow(value) {
    if (this.#narrow === value) return;
    this.#narrow = value;
    this.render();
  }

  /** Too narrow for the timetable of quarter hours. */
  get isPhone() { return this.#phone.matches; }

  #onResize = () => this.render();

  connectedCallback() {
    this.render();
    this.#phone.addEventListener('change', this.#onResize);
    this.#start();
    this.pollTimer ??= setInterval(() => void this.poll(), POLL);
    window.addEventListener('pagehide', this.#leaving);
    document.addEventListener('visibilitychange', this.#leaving);
  }

  disconnectedCallback() {
    this.#phone.removeEventListener('change', this.#onResize);
    window.removeEventListener('pagehide', this.#leaving);
    document.removeEventListener('visibilitychange', this.#leaving);
    clearInterval(this.pollTimer);
    this.pollTimer = null;
    this.temperatures.sendUnseen();
    this.#endVisit();
    this.shadowRoot.replaceChildren();
    this.#drawing = [];
  }

  #leaving = event => {
    if (event.type === 'pagehide' || document.hidden) this.temperatures.sendNow();
  };

  // ---- a visit: one user, one connection, from opening the panel to leaving it

  #start() {
    if (!this.isConnected || this.#started || !this.admin) return;
    this.#started = true;
    restorePreferences(this);
    void this.#loadEntries();
  }

  #endVisit() {
    this.dialogs.forget();
    this.#forgetSession();
    this.temperatures.forget();
    this.stats.forget();
    this.report.forget();
    this.epoch++;
    this.#polling = null;
    this.#started = false;
    this.busy = false;
    this.entries = [];
    this.entry = null;
    this.view = null;
    this.message = null;
    this.tab = TABS[0];
    this.open = {};
    this.#resetDraft();
  }

  /** What belongs to the shown device. */
  #forgetSession() {
    clearTimeout(this.#soonTimer);
    this.feedback.drop();
    this.resync.forget();
    this.ownTemplates.forget();
  }

  #resetDraft() {
    this.draft.reset();
    this.gridDrag.forget();
    this.dial.forget();
    this.band = closedBandEditor();
  }

  #forgetOtherUsers() {
    const user = this.#hass.user.id;
    for (const name of rememberedNames()) if (!this.admin || recall(name)?.user !== user) forget(name);
  }

  #rememberPlace() {
    const entry = this.entry ?? recall('place')?.entry ?? null;
    remember('place', { user: this.#hass.user.id, entry, tab: this.tab });
  }

  keepPreferences() {
    keepPreferences(this);
  }

  isCurrent(visit) {
    return this.isConnected && this.admin && visit === this.epoch;
  }

  /** Blocks the controls until ``busy`` is set to false. Returns the visit for isCurrent(). */
  beginWork() {
    this.busy = true;
    this.message = null;
    return ++this.epoch;
  }

  /** The thermostat has not confirmed the last setting; everything that writes is locked. */
  isPending() {
    return this.resync.isRunning || this.view?.status?.pending_write === true;
  }

  // ---- devices

  get #entryState() {
    return this.entries.find(item => item.entry_id === this.entry);
  }

  get isLoaded() {
    return isLoaded(this.#entryState);
  }

  async #readEntries(visit) {
    this.lastEntryRetry = Date.now();
    const entries = knownEntries(await this.read({ type: 'cosa_local/entries' }));
    if (!this.isCurrent(visit)) return;
    this.entries = entries;
    if (entries.some(item => item.reason_key)) void this.#readReasons();
  }

  async #readReasons() {
    try {
      this.localizeReason = await this.#hass.loadBackendTranslation?.('exceptions', 'cosa_local') ?? null;
      this.render();
    } catch (error) {
      reportFailure('reading the texts', error); // the reason is shown in English then
    }
  }

  async #loadEntries() {
    if (this.busy || !this.admin) return;
    const visit = this.beginWork();
    const place = recall('place');
    if (TABS.includes(place?.tab)) this.tab = place.tab;
    this.render();
    try {
      await this.#readEntries(visit);
      if (!this.isCurrent(visit)) return;
      this.#selectEntry(place?.entry);
      if (this.entry) await this.#readView(visit);
      else this.message = 'empty';
    } catch (error) {
      if (this.isCurrent(visit)) {
        this.view = null;
        this.message = reportFailure('opening the panel', error);
      }
    }
    this.#endWork(visit);
  }

  #endWork(visit) {
    if (!this.isCurrent(visit)) return;
    this.busy = false;
    this.render();
    this.#readTab();
  }

  /** What only the open tab needs. */
  #readTab() {
    if (!this.entry || !this.isLoaded) return;
    if (this.tab === 'program') void this.ownTemplates.read();
    if (this.tab === 'statistics' && this.stats.isOld()) void this.stats.read();
    if (this.tab === 'statistics' && this.report.isOld()) void this.report.read();
  }

  #selectEntry(remembered) {
    const entry = entryToShow(this.entries, remembered);
    if (entry !== this.entry) {
      this.view = null;
      this.#forgetSession();
      this.stats.forget();
      this.report.forget();
    }
    this.entry = entry;
    this.#restoreDraft();
  }

  /** While the panel is open. Returns whether there is a device to read. */
  async #followEntries(visit) {
    await this.#readEntries(visit);
    if (!this.isCurrent(visit) || this.entries.some(item => item.entry_id === this.entry)) return true;
    this.#selectEntry(null);
    if (!this.entry) this.message = 'empty';
    return this.entry !== null;
  }

  #restoreDraft() {
    this.#resetDraft();
    this.draft.restore();
  }

  async chooseDevice(entry) {
    const { shell } = this.t;
    const mayLeave = !this.draft.isDirty() || await this.dialogs.ask({
      title: shell.discardDraft, lines: [shell.discardDraftNote], confirm: shell.discardAndChange, danger: true,
    });
    if (!mayLeave) {
      this.render(); // the list goes back to the shown device
      return;
    }
    this.draft.reset();
    this.draft.store();
    this.#forgetSession();
    this.entry = entry;
    this.#rememberPlace();
    this.#restoreDraft();
    this.view = null;
    this.stats.forget();
    this.report.forget();
    void this.reload();
  }

  // ---- reading

  async read(message) {
    let timer;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new ReadTimeout()), READ_TIMEOUT);
    });
    try {
      return await Promise.race([this.#hass.callWS(message), timeout]);
    } finally {
      clearTimeout(timer);
    }
  }

  async #readView(visit) {
    if (!this.isCurrent(visit)) return;
    if (!this.isLoaded) {
      this.view = null;
      this.message = 'notLoaded';
      return;
    }
    const answer = await this.read({ type: 'cosa_local/program/get', entry_id: this.entry });
    if (!this.isCurrent(visit)) return;
    const view = checkedView(answer);
    if (view?.available) {
      this.view = view;
      this.draft.follow(view);
      this.#readAt = new Date();
      if (this.message !== 'empty') this.message = null;
    } else if (this.resync.isRunning && this.view?.available) {
      // While the thermostat reconnects on request, the last cards stay (locked) and the notice explains it.
      this.view = { ...this.view, status: { ...this.view.status, ...view?.status, pending_write: true } };
    } else {
      this.view = view;
      this.message = 'unavailable';
    }
  }

  /** After a command. If this read fails, the last known cards stay and the next poll tries again. */
  async readAgain(visit) {
    try { await this.#readView(visit); } catch (error) { this.#readFailed(error); }
  }

  #readFailed(error) {
    const reason = reportFailure('reading the device', error);
    if (reason === 'notLoaded') this.lastEntryRetry = 0; // the next poll asks why
    return reason;
  }

  /** The refresh button. */
  async reload() {
    if (this.busy || !this.admin) return;
    if (!this.entry) {
      await this.#loadEntries();
      return;
    }
    const visit = this.beginWork();
    this.feedback.dropSuccess();
    this.render();
    if (this.tab === 'statistics' && this.isLoaded) void this.stats.read();
    try {
      if (await this.#followEntries(visit)) await this.#readView(visit);
      if (this.isCurrent(visit)) this.feedback.settle();
    } catch (error) {
      const reason = this.#readFailed(error);
      if (this.isCurrent(visit)) this.message = reason;
    }
    this.#endWork(visit);
  }

  async poll() {
    const stopped = this.busy || this.#polling || this.resync.isRunning || this.gridDrag.isActive || this.dial.isActive || document.hidden;
    if (!this.isConnected || !this.admin || stopped) return;
    if (!this.entry) {
      if (Date.now() - this.lastEntryRetry <= READ_ENTRIES) return;
      this.lastEntryRetry = Date.now();
      void this.#loadEntries();
      return;
    }
    const visit = this.epoch;
    const request = {};
    this.#polling = request;
    try {
      const mayHaveChanged = !this.isLoaded || Date.now() - this.lastEntryRetry > READ_ENTRIES;
      if (!mayHaveChanged || await this.#followEntries(visit)) await this.#readView(visit);
      this.#missedPolls = 0;
      if (this.isCurrent(visit)) this.feedback.settle(); // an old state would say nothing about the last command
    } catch (error) {
      const reason = this.#readFailed(error);
      if (this.isCurrent(visit)) this.#missPoll(reason);
    }
    if (this.#polling === request) this.#polling = null;
    if (this.isCurrent(visit) && !this.busy) {
      this.#pollSoon();
      this.render();
    }
    this.#readTab();
  }

  /** One missed poll (a slow or restarting Home Assistant) keeps the last screen; only repeated ones clear it. */
  #missPoll(reason) {
    this.#missedPolls++;
    if (this.#missedPolls < MISSED_POLLS && this.view) return;
    this.view = null;
    this.message = reason;
  }

  #pollSoon() {
    clearTimeout(this.#soonTimer);
    if (this.isPending() || isStarting(this.#entryState)) this.#soonTimer = setTimeout(() => void this.poll(), POLL_SOON);
  }

  readTime() {
    return this.#readAt ? this.format.time(this.#readAt) : '—';
  }

  // ---- drawing

  go(tab) {
    if (tab !== this.tab) this.feedback.dropSuccess();
    this.tab = tab;
    this.#rememberPlace();
    this.render();
    if (tab === 'statistics' && this.isLoaded) void this.stats.read();
    this.#readTab();
  }

  focusTab() {
    this.shadowRoot.querySelector('[role=tab][aria-selected=true]')?.focus({ preventScroll: true });
  }

  render() {
    this.#focus.around(() => {
      const next = drawPanel(this).filter(Boolean);
      patch(this.shadowRoot, this.#drawing, next);
      this.#drawing = next;
    });
    this.dialogs.show();
    this.feedback.revealError();
  }

  /** Read out by a screen reader, although nothing visible says it. */
  announce(text) {
    queueMicrotask(() => {
      this.announcement = text;
      this.render();
      this.announcement = '';
    });
  }
}

if (!customElements.get('cosa-local-panel')) customElements.define('cosa-local-panel', CosaLocalPanel);
