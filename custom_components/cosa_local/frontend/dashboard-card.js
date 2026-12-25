/* The dashboard card, and the window that opens on a tap on the thermostat anywhere in Home Assistant:
   what Home Assistant's own do not show, above all today's program.
   Settings go through the climate entity and the ventilation buttons, so Home Assistant's permissions count.
   Local modules only: no external requests. */
import { TargetDial } from './dial.js';
import { h, patch } from './dom.js';
import { Formatter } from './format.js';
import { glyph } from './icons.js';
import { SLOTS, blocks, timeLabel } from './program-model.js';
import { BASE } from './styles.js';
import { CARD } from './styles-card.js';
import { GENERAL } from './styles-general.js';
import { textsFor } from './texts.js';

const NAME = 'cosa-local-card';
const DETAILS = 'cosa-local-details'; // named by the climate entity
const WINDOW = 'window'; // the size of the card in there; not offered for dashboards
const STEP = 0.5; // °C
const SEND_AFTER = 900; // ms after the last tap, so several taps are one command
const FORGET_AFTER = 15000; // ms until a target that was not confirmed is no longer shown
const READ_EVERY = 60000;
const PRESETS = ['schedule', 'home', 'sleep', 'away'];
const ALL_PRESETS = [...PRESETS, 'custom'];

class CosaLocalCard extends HTMLElement {
  #hass;
  #config;
  #drawing = [];
  #details = null; // today's program; only administrators get it
  #refused = false;
  #reading = false;
  #found = null;
  #timer = null;
  #wanted = null; // target not confirmed yet
  #sendTimer;
  #forgetTimer;
  #dial = new TargetDial(this.#dialHost());

  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
  }

  // ---- called by Home Assistant

  setConfig(config) {
    if (!config || (config.size !== undefined && !['large', 'small', WINDOW].includes(config.size))) throw new Error('size: large | small');
    this.#config = config;
    this.#details = null;
    this.#render();
    void this.#read();
  }

  set hass(value) {
    const before = this.#hass;
    this.#hass = value;
    const entity = this.#config?.entity;
    if (before && this.#config && before.states[entity] === value.states[entity] && before.language === value.language
      && before.themes === value.themes && this.#buttonStates(before) === this.#buttonStates(value)) return;
    if (this.#wanted !== null && this.#state?.attributes.temperature === this.#wanted) this.#forgetWanted();
    this.classList.toggle('dark', value.themes?.darkMode === true);
    this.#render();
    if (before?.states[entity] !== value.states[entity]) void this.#read();
  }

  getCardSize() { return this.#isSmall ? 1 : 6; }

  getGridOptions() { return { columns: 12, min_columns: 6, rows: 'auto' }; }

  static getStubConfig(hass) {
    const known = Object.values(hass.entities ?? {}).find(item => item.platform === 'cosa_local' && item.entity_id.startsWith('climate.'));
    return { entity: known?.entity_id ?? '', size: 'large' };
  }

  static getConfigForm() {
    const { card } = textsFor(document.querySelector('home-assistant')?.hass?.language);
    return {
      schema: [
        { name: 'entity', required: true, selector: { entity: { filter: { integration: 'cosa_local', domain: 'climate' } } } },
        { name: 'size', selector: { select: { mode: 'dropdown', options: ['large', 'small'].map(value => ({ value, label: card[value] })) } } },
      ],
      computeLabel: ({ name }) => card[name],
    };
  }

  connectedCallback() {
    this.#timer = setInterval(() => void this.#read(), READ_EVERY);
    void this.#read();
  }

  disconnectedCallback() {
    clearInterval(this.#timer);
    if (this.#sendTimer) this.#send(); // the user chose it, so it is not lost by leaving the page
    this.#forgetWanted();
  }

  // ---- state

  get #isSmall() { return this.#config?.size === 'small'; }

  get #isWindow() { return this.#config?.size === WINDOW; }

  get #state() { return this.#hass?.states[this.#config?.entity]; }

  /** The two ventilation buttons of the same thermostat. Looked up again only when the list of entities changed:
      Home Assistant sets ``hass`` on every state change of the whole house. */
  #buttons(hass = this.#hass) {
    const { entities } = hass;
    const { entity } = this.#config;
    if (this.#found?.entities === entities && this.#found.entity === entity) return this.#found;
    const device = entities?.[entity]?.device_id;
    const own = device ? Object.values(entities).filter(item => item.device_id === device && item.platform === 'cosa_local') : [];
    const find = key => own.find(item => item.translation_key === key)?.entity_id;
    this.#found = { entities, entity, start: find('ventilation_start'), stop: find('ventilation_stop') };
    return this.#found;
  }

  #buttonStates(hass) {
    const { start, stop } = this.#buttons(hass);
    return [start, stop].map(id => hass.states[id]?.state === 'unavailable').join();
  }

  async #read() {
    if (!this.isConnected || document.hidden || this.#reading || this.#refused || !this.#state || !this.#hass.user?.is_admin) return;
    const entity = this.#config.entity;
    this.#reading = true;
    try {
      const answer = await this.#hass.callWS({ type: 'cosa_local/card', entity_id: entity });
      if (entity === this.#config.entity) this.#details = answer.available ? answer : null;
    } catch (error) {
      this.#details = null; // the rest of the card works without it
      this.#refused = error?.code === 'unauthorized';
    }
    this.#reading = false;
    this.#render();
  }

  // ---- settings

  /** What the dial of the panel needs, so that both are the same dial. */
  #dialHost() {
    const card = this;
    return {
      dialStep: STEP,
      get t() { return textsFor(card.#hass.language); },
      get format() { return new Formatter(card.#hass); },
      get view() { return { control: { target: card.#state.attributes.temperature } }; },
      commands: { isPossible: () => !card.#isLocked },
      temperatures: {
        shown: (_place, reported) => card.#wanted ?? reported,
        isWaiting: () => Boolean(card.#sendTimer),
        takeBack: () => card.#forgetWanted(),
        change: (_place, value) => card.#want(value),
        sendNow: () => card.#send(),
      },
      render: () => card.#render(),
    };
  }

  get #isLocked() {
    const { temperature, preset_mode: preset } = this.#state.attributes;
    return !Number.isFinite(temperature) || preset === 'ventilation';
  }

  #change(step) {
    const shown = this.#target;
    const next = step > 0 ? Math.floor(shown / STEP + 1 + 1e-6) * STEP : Math.ceil(shown / STEP - 1 - 1e-6) * STEP;
    this.#want(next);
  }

  #want(value) {
    const { min_temp: low = 5, max_temp: high = 32 } = this.#state.attributes;
    this.#wanted = Math.min(high, Math.max(low, value));
    clearTimeout(this.#sendTimer);
    clearTimeout(this.#forgetTimer);
    this.#sendTimer = setTimeout(() => this.#send(), SEND_AFTER);
    this.#render();
  }

  get #target() { return this.#wanted ?? this.#state.attributes.temperature; }

  #send() {
    clearTimeout(this.#sendTimer);
    this.#sendTimer = null;
    if (this.#wanted === null || this.#wanted === this.#state?.attributes.temperature) {
      this.#forgetWanted();
      return;
    }
    this.#forgetTimer = setTimeout(() => this.#forgetWanted(), FORGET_AFTER);
    void this.#call('climate', 'set_temperature', { temperature: this.#wanted });
  }

  #forgetWanted() {
    clearTimeout(this.#sendTimer);
    clearTimeout(this.#forgetTimer);
    this.#sendTimer = null;
    this.#wanted = null;
    if (this.isConnected) this.#render();
  }

  /** Home Assistant itself shows why a call was refused. */
  async #call(domain, service, data, entity = this.#config.entity) {
    try {
      await this.#hass.callService(domain, service, { entity_id: entity, ...data });
    } catch {
      this.#forgetWanted();
    }
  }

  #openPanel = () => {
    if (!this.#hass.user?.is_admin) {
      this.dispatchEvent(new CustomEvent('hass-more-info', { bubbles: true, composed: true, detail: { entityId: this.#config.entity } }));
      return;
    }
    const go = () => {
      history.pushState(null, '', '/cosa-local');
      window.dispatchEvent(new CustomEvent('location-changed', { detail: { replace: false } }));
    };
    if (!this.#isWindow || !history.state?.dialog) {
      go();
      return;
    }
    // Going back is how Home Assistant closes a window; the page changes after that.
    window.addEventListener('popstate', () => setTimeout(go), { once: true });
    history.back();
  };

  // ---- drawing

  #render() {
    if (!this.#config || !this.#hass) return;
    const next = [h('style', null, this.#isWindow ? BASE + GENERAL + CARD : BASE + CARD),
      this.#isWindow ? h('section', null, this.#content()) : h('ha-card', null, this.#content())];
    patch(this.shadowRoot, this.#drawing, next);
    this.#drawing = next;
  }

  #content() {
    const state = this.#state;
    const { card } = textsFor(this.#hass.language);
    if (!state) return h('div.cardBody', null, h('p.muted', null, card.missing));
    if (['unavailable', 'unknown'].includes(state.state)) {
      return h('div.cardBody', null, h('header', null, h('b', null, this.#name)), h('p.muted', { role: 'status' }, card.unavailable));
    }
    if (this.#isWindow) return this.#window();
    return this.#isSmall ? this.#small() : this.#large();
  }

  get #name() {
    const { entity, name } = this.#config;
    return name || this.#state.attributes.friendly_name || entity;
  }

  /** Colours follow the profile that decides now. */
  get #profile() {
    const preset = this.#state.attributes.preset_mode;
    return this.#details?.profile ?? (PRESETS.includes(preset) || preset === 'custom' ? preset : '');
  }

  #large() {
    const t = textsFor(this.#hass.language);
    const format = new Formatter(this.#hass);
    const { attributes } = this.#state;
    const heating = attributes.hvac_action === 'heating';
    const text = heating ? t.general.heating : attributes.preset_mode === 'ventilation' ? t.card.ventilating : t.card.idle;
    return h('div.cardBody', null,
      h('header', null, h('b', null, this.#name), h('span.heatState', { class: heating ? 'active' : '' }, glyph('flame'), text)),
      h('div.main', null,
        h('button.room', { 'aria-label': t.card.openPanel, onclick: this.#openPanel },
          h('span.small', null, t.general.roomShort),
          h('span.roomValue', null, format.number(attributes.current_temperature), h('span.degree', null, '°C')),
          Number.isFinite(attributes.current_humidity)
            && h('span.small', null, `${t.general.humidity} ${format.percent(Math.round(attributes.current_humidity))}`)),
        this.#steps(t, format)),
      this.#plan(t, format),
      this.#presets(t, format),
      this.#footer(t));
  }

  /** The window: the dial of the panel, then the rest of the card. */
  #window() {
    const t = textsFor(this.#hass.language);
    const format = new Formatter(this.#hass);
    const { attributes } = this.#state;
    const target = this.#dial.shown(this.#target);
    const heating = attributes.hvac_action === 'heating';
    const ventilating = attributes.preset_mode === 'ventilation';
    const text = heating ? t.general.heating : ventilating ? t.general.notHeatingVentilation : t.general.idle;
    const end = ventilating ? new Date(this.#details?.ventilation_estimate ?? NaN) : null;
    const stopsProgram = attributes.preset_mode === 'schedule' && !this.#isLocked;
    return h('div.cardBody.window', null,
      h('div.hero', null,
        this.#dial.draw({
          value: target, room: attributes.current_temperature, profile: this.#profile || 'custom', allowed: !this.#isLocked,
          content: [
            h('span.muted', null, t.general.targetShort),
            h('span.target', { class: this.#wanted === null ? '' : 'waiting' }, format.degrees(target)),
            h('span.roomNow', null, t.general.roomShort, ' ', h('b', null, format.celsius(attributes.current_temperature))),
          ],
        }),
        h('div.dialSteps', null, this.#step(t, format, -1), h('span.sending'), this.#step(t, format, 1)),
        h('div.stateLine', null,
          h('div.heatingLine', { class: heating ? 'active' : '' }, glyph('flame'), text),
          end > Date.now() && h('div.muted', { id: 'ventilation-end' }, t.general.ventilationUntil(format.time(end, { hour: '2-digit', minute: '2-digit', second: '2-digit' }))),
          Number.isFinite(attributes.current_humidity)
            && h('div.muted', null, `${t.general.humidity} ${format.percent(Math.round(attributes.current_humidity))}`),
          this.#heatedToday && h('div.muted', null, this.#heatedToday)),
        stopsProgram && h('p.small.targetEffect', null, t.general.stopsProgram)),
      this.#plan(t, format),
      this.#presets(t, format),
      this.#footer(t));
  }

  #small() {
    const t = textsFor(this.#hass.language);
    const format = new Formatter(this.#hass);
    const { attributes } = this.#state;
    const next = attributes.preset_mode !== 'ventilation' && this.#next(t, format);
    return h('div.cardBody.oneLine', null,
      h('button.room', { 'aria-label': t.card.openPanel, onclick: this.#openPanel },
        h('span.roundIcon', { class: attributes.hvac_action === 'heating' ? 'active' : '' }, glyph('flame')),
        h('span.lineText', null,
          h('b', null, `${format.celsius(attributes.current_temperature)} · ${this.#name}`),
          h('span.small', null, next || this.#presetName(t)))),
      this.#steps(t, format));
  }

  #steps(t, format) {
    return h('div.steps', { class: this.#profile },
      this.#step(t, format, -1),
      h('span.targetNow', { class: this.#wanted === null ? '' : 'waiting' },
        !this.#isSmall && h('span.small', null, t.general.targetShort), h('b', null, format.degrees(this.#target))),
      this.#step(t, format, 1));
  }

  #step(t, format, step) {
    const { min_temp: low, max_temp: high } = this.#state.attributes;
    const target = this.#target;
    return h('button.step', {
      'aria-label': `${step < 0 ? t.general.decreaseTarget : t.general.increaseTarget}, ${t.common.now} ${format.celsius(target)}`,
      disabled: this.#isLocked || target === (step < 0 ? low : high),
      onclick: () => this.#change(step),
    }, step < 0 ? '−' : '+');
  }

  #plan(t, format) {
    if (!this.#details) return null;
    const { today } = this.#details;
    const parts = blocks(today);
    const [hour, minute] = format.time(new Date(), { hour: '2-digit', minute: '2-digit' }).split(':').map(Number);
    const label = parts.map(part => `${timeLabel(part.start)} ${t.profile[part.profile]}`).join(', ');
    return h('button.plan', { 'aria-label': `${t.card.today}: ${label}`, onclick: this.#openPanel },
      h('span.dayBar', null,
        parts.map(part => h('i', { class: part.profile, style: `flex:${part.end - part.start}` })),
        h('span.nowMark', { style: `left:${((hour * 4 + minute / 15) / SLOTS) * 100}%` })),
      h('span.dayAxis', null, ['00', '06', '12', '18', '24'].map(text => h('span', null, text))),
      h('span.planText', null, this.#state.attributes.preset_mode === 'ventilation'
        ? t.mode.ventilation
        : [h('i.dot', { class: this.#profile }), this.#planText(t, format)]));
  }

  #planText(t, format) {
    const { program, profile, program_by_ha: byHomeAssistant } = this.#details;
    if (program) return [t.general.nowIs(t.profile[profile]), this.#next(t, format)].filter(Boolean).join(' · ');
    const time = byHomeAssistant && this.#nextTime(t);
    return t.card.byHand(t.profile[profile] ?? t.profile.unknown) + (time ? ` · ${t.card.until(time)}` : '');
  }

  #nextTime(t) {
    const next = this.#details?.next_change;
    if (!next) return '';
    const today = (new Date(new Date().toLocaleString('en-US', { timeZone: this.#hass.config.time_zone })).getDay() + 6) % 7;
    return (next.day === today ? '' : `${t.shortDays[next.day]} `) + timeLabel(next.slot);
  }

  #next(t, format) {
    const time = this.#details?.program && this.#nextTime(t);
    if (!time) return '';
    const { profile } = this.#details.next_change;
    return `${t.general.next}: ${time} ${t.profile[profile]} ${format.degrees(this.#details.profiles[profile])}`;
  }

  #presetName(t) {
    const preset = this.#state.attributes.preset_mode;
    return preset === 'schedule' ? t.general.weeklyProgram : t.profile[preset] ?? t.mode[preset] ?? '';
  }

  #presets(t, format) {
    const { preset_mode: preset } = this.#state.attributes;
    const isProgram = preset !== 'ventilation' && (this.#details ? this.#details.program : preset === 'schedule');
    return h('div.presets', { role: 'group', 'aria-label': t.general.modeHeading }, (this.#isWindow ? ALL_PRESETS : PRESETS).map(name => {
      const active = name === 'schedule' ? isProgram : !isProgram && preset === name;
      return h('button', {
        id: 'preset-' + name, class: name, 'aria-pressed': active, disabled: preset === 'ventilation',
        onclick: () => {
          if (!active) void this.#call('climate', 'set_preset_mode', { preset_mode: name });
        },
      },
      glyph(name === 'schedule' ? 'calendar' : name),
      h('span', null, name === 'schedule' ? t.card.program : t.profile[name]),
      name !== 'schedule' && this.#details && h('span.small', null, format.degrees(this.#details.profiles[name])));
    }));
  }

  get #heatedToday() {
    const heat = this.#details?.heat_today;
    if (!Number.isFinite(heat)) return '';
    return textsFor(this.#hass.language).card.heatedToday(new Formatter(this.#hass).duration(heat));
  }

  #footer(t) {
    const { start, stop } = this.#buttons();
    const running = this.#state.attributes.preset_mode === 'ventilation';
    const entity = running ? stop : start;
    const minutes = this.#details?.ventilation_minutes;
    const first = !this.#isWindow ? h('span.small', null, this.#heatedToday)
      : this.#hass.user?.is_admin && h('button.openPanel', { onclick: this.#openPanel }, t.card.openPanel);
    if (!entity && !this.#heatedToday && !this.#isWindow) return null;
    return h('footer', null,
      first,
      entity && h('button', {
        id: 'ventilation', disabled: this.#hass.states[entity]?.state === 'unavailable',
        onclick: () => void this.#call('button', 'press', {}, entity),
      }, glyph('wind'), running ? t.card.stopVentilation : minutes ? t.card.ventilate(minutes) : t.card.ventilateShort));
  }
}

/** What Home Assistant shows on a tap on the thermostat; it hands over ``hass`` and ``stateObj``. */
class CosaLocalDetails extends HTMLElement {
  #card = document.createElement(NAME);
  #entity;

  connectedCallback() { this.append(this.#card); }

  set hass(value) { this.#card.hass = value; }

  set stateObj({ entity_id: entity }) {
    if (entity === this.#entity) return;
    this.#entity = entity;
    this.#card.setConfig({ entity, size: WINDOW });
  }
}

// After an update the page may still hold the card of the version before.
if (!customElements.get(NAME)) {
  customElements.define(NAME, CosaLocalCard);
  customElements.define(DETAILS, CosaLocalDetails);
  const { card } = textsFor(navigator.language);
  (window.customCards ??= []).push({
    type: NAME, name: 'Cosa Local', description: card.description, preview: true,
    documentationURL: 'https://github.com/trkenankement/cosa-local',
  });
}
