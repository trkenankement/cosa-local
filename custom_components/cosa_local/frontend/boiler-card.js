/* Boiler flow temperature: the integration's advice and the value the user has set on the boiler. The panel never
   writes to the boiler; it only records value and preference in entities of Home Assistant. */
import { noticeBox, row } from './components.js';
import { h } from './dom.js';
import { reportFailure } from './failures.js';
import { SETTINGS } from './no-device.js';

const LIMITS = { low: 30, high: 80 };
const WRITE_STEP = 1; // °C, smaller differences are not written, see flow_ha.py

export function boilerCard(panel) {
  const { view, t: { boiler }, feedback } = panel;
  const flow = view?.flow;
  const card = (...content) => h('section.surface.flowAdvice.stack', null, h('h2', null, boiler.heading), content);
  if (!flow || !Number.isFinite(flow.flow)) return ['waiting', 'no_outdoor'].includes(view?.flow_status) ? card(whyNone(panel)) : null;
  const isFixed = flow.boiler_mode === 'fixed';
  const writesItself = !Number.isFinite(flow.manual); // to a boiler entity, so there is nothing to enter by hand
  const content = writesItself ? automaticPart : isFixed ? fixedPart : followPart;
  return card(
    flow.hand_blocked && h('p.notice.warn', null, boiler.handBlocked),
    flow.mode_uncertain && h('p.notice.warn', null, boiler.modeUncertain),
    flow.output_blocked && h('p.notice.warn', null, boiler.outputBlocked),
    flow.stale && h('p.small', null, boiler.stale),
    view.mode_entity && modeSwitch(panel, flow, isFixed),
    content(panel, flow, isFixed),
    feedback.at('boiler'));
}

/** There is no recommendation (yet): what is missing and where to give it. */
function whyNone({ view, t: { boiler } }) {
  if (view.flow_status === 'waiting') return h('p', null, boiler.waiting);
  return [
    h('p', null, boiler.noOutdoor),
    h('div.actions', null, h('a.button', { id: 'boiler-settings', href: SETTINGS }, boiler.openSettings)),
  ];
}

function modeSwitch(panel, flow, isFixed) {
  const { t: { boiler }, busy } = panel;
  const button = (mode, label, active) => h('button', {
    id: 'boiler-' + mode,
    'aria-pressed': active,
    disabled: busy,
    onclick: () => {
      if (!active || flow.mode_uncertain) void setMode(panel, mode);
    },
  }, label);
  return h('div.segments.modeSwitch', { role: 'group', 'aria-label': boiler.modeLabel },
    button('follow', boiler.follow, !isFixed), button('fixed', boiler.fixed, isFixed));
}

const fact = (label, value, attributes) => h('div.fact', attributes, h('span.muted', null, label), typeof value === 'string' ? h('b', null, value) : value);

function automaticPart(panel, flow, isFixed) {
  const { t: { boiler }, format } = panel;
  return [
    isFixed && h('p.small', null, boiler.fixedAutomatic),
    isFixed && flow.adequacy === 'short' && noticeBox('warn', 'flame', { role: 'status' }, boiler.tooLowAutomatic),
    h('div.facts', null,
      fact(boiler.live, format.celsius(flow.flow)),
      flow.boiler_now !== undefined && fact(boiler.current, whole(format, flow.boiler_now), { id: 'boiler-now' })),
    !isFixed && nextWrite(panel, flow),
  ];
}

/** Other reasons why nothing is written, such as an open window, are explained elsewhere. */
function nextWrite({ t: { boiler }, format }, { flow, boiler_now: now, next_write_at: at }) {
  const isRight = Number.isFinite(now) && Math.abs(now - flow) < WRITE_STEP;
  const text = Number.isFinite(at) ? boiler.nextWrite(format.dayTime(at)) : isRight && boiler.nothingToWrite;
  return text && h('p', { id: 'boiler-next' }, text);
}

function fixedPart(panel, flow) {
  const { t: { boiler }, format } = panel;
  const isKnown = Number.isFinite(flow.boiler_set);
  return [
    !isKnown && h('p.notice', null, boiler.askValue),
    h('div.facts', null, fact(boiler.fixedValue, valueSteps(panel, flow)), fact(boiler.adviceInfo, whole(format, flow.manual))),
    isKnown && row('timer', boiler.adequacy, boiler.adequate[flow.adequacy] ?? boiler.adequate.unknown),
    isKnown && flow.adequacy === 'short' && tooLow(panel, flow),
    h('p.small', null, boiler.explanation),
  ];
}

function tooLow(panel, flow) {
  const { t: { boiler }, format } = panel;
  const current = whole(format, flow.boiler_set);
  const next = Number.isFinite(flow.raise_to) ? whole(format, flow.raise_to) : null;
  return [
    noticeBox('warn', 'flame', { role: 'status' }, boiler.tooLow(current, next)),
    next && h('div.actions', null, h('button', {
      id: 'boiler-raise', disabled: !canRecord(panel), onclick: () => void setValue(panel, flow.raise_to),
    }, boiler.didRaise(next))),
  ];
}

function followPart(panel, flow) {
  const { t: { boiler, common }, format, dialogs } = panel;
  const advice = whole(format, flow.manual);
  const isSet = Number.isFinite(flow.boiler_set);
  const isEnough = isSet && !flow.advice && flow.manual === flow.boiler_set;
  const canFollow = !flow.stale && isInRange(flow.manual) && (!isSet || flow.advice);
  const record = async () => {
    const { entry } = panel;
    const agreed = await dialogs.ask({ title: boiler.recordQuestion(advice), lines: [boiler.recordNote], confirm: common.save });
    if (agreed && panel.entry === entry) void setValue(panel, flow.manual);
  };
  return [
    h('div.facts', null, fact(boiler.advice, advice), fact(boiler.current, valueSteps(panel, flow))),
    ['raise', 'lower'].includes(flow.advice) && h('p', { id: 'boiler-hint' }, boiler[flow.advice](advice)),
    isEnough && h('p', { id: 'boiler-hint' }, boiler.enough(advice)),
    canFollow && h('div.actions', null, h('button.primary', {
      id: 'boiler-followed', disabled: !canRecord(panel), onclick: () => void record(),
    }, boiler.didFollow(advice))),
    h('p.small', null, boiler.explanation),
  ];
}

function valueSteps(panel, flow) {
  const { t: { boiler, common }, format } = panel;
  const current = Number.isFinite(flow.boiler_set) ? flow.boiler_set : null;
  const text = current === null ? '—' : whole(format, current);
  const button = (id, sign, label, step) => {
    const next = current === null ? flow.manual : current + step; // an unknown value starts at the recommended one
    return h('button', {
      id,
      'aria-label': `${label}, ${common.now} ${text}`,
      disabled: !canRecord(panel) || (current === null && flow.stale) || !isInRange(next),
      onclick: () => void setValue(panel, next),
    }, sign);
  };
  return h('div.stepper', null,
    button('boiler-dec', '−', boiler.decrease, -1), h('span.stepValue', null, text), button('boiler-inc', '+', boiler.increase, 1));
}

/** For the technical details of the tab. */
export function boilerCalculation({ view: { flow }, t: { boiler }, format }) {
  if (!flow || !Number.isFinite(flow.flow)) return null;
  return [
    row('flame', boiler.live, format.celsius(flow.flow)),
    row('wind', boiler.outdoor, format.celsius(flow.outdoor)),
    Number.isFinite(flow.cold_outdoor) && row('calendar', boiler.coldest, format.celsius(flow.cold_outdoor)),
    row('info', boiler.curve, format.celsius(flow.curve)),
    row('home', boiler.roomCorrection, format.difference(flow.room_correction)),
    row('refresh', boiler.learnedShift, format.difference(flow.trim)),
    row('check', boiler.condensing, flow.condensing ? boiler.condensingYes : boiler.condensingNo),
  ];
}

const whole = (format, value) => format.celsius(value, Number.isInteger(value) ? 0 : 1);
const isInRange = value => value >= LIMITS.low && value <= LIMITS.high;
const canRecord = ({ view, busy }) => Boolean(view?.boiler_entity) && !busy;

// ---- entities of Home Assistant; nothing here goes to a device

function setValue(panel, value) {
  return save(panel, 'number', 'set_value', { entity_id: panel.view?.boiler_entity, value },
    panel.t.boiler.valueNotSaved, flow => { flow.boiler_set = value; });
}

function setMode(panel, mode) {
  return save(panel, 'select', 'select_option', { entity_id: panel.view?.mode_entity, option: mode },
    panel.t.boiler.modeNotSaved, flow => { flow.boiler_mode = mode; });
}

async function save(panel, domain, service, data, failure, show) {
  if (!data.entity_id || !panel.hass || panel.busy) return;
  const { entry, tab } = panel;
  const visit = panel.beginWork();
  panel.render();
  let saved = true;
  try {
    await panel.hass.callService(domain, service, data);
  } catch (error) {
    reportFailure('saving a boiler setting', error);
    saved = false;
  }
  if (!panel.isCurrent(visit) || panel.entry !== entry) return;
  panel.busy = false;
  if (saved) {
    panel.feedback.drop();
    if (panel.view?.flow) show(panel.view.flow); // at once, the next read confirms it
  } else {
    panel.feedback.say('error', failure, { slot: 'boiler', tab });
  }
  panel.render();
  if (saved) void panel.poll();
}
