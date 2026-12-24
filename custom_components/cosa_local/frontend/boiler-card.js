/* Boiler flow temperature: the integration's advice and the value the user has set on the boiler. The panel never
   writes to the boiler; it only records value and preference in entities of Home Assistant. */
import { foldable, row } from './components.js';
import { h } from './dom.js';
import { reportFailure } from './failures.js';

const LIMITS = { low: 30, high: 80 };

export function boilerCard(panel) {
  const { view, t: { boiler }, feedback } = panel;
  const flow = view?.flow;
  if (!flow || !Number.isFinite(flow.flow)) return null;
  const isFixed = flow.boiler_mode === 'fixed';
  const writesItself = !Number.isFinite(flow.manual); // to a boiler entity, so there is nothing to enter by hand
  const content = writesItself ? automaticPart : isFixed ? fixedPart : followPart;
  return h('section.surface.flowAdvice', null,
    h('h2', null, boiler.heading),
    flow.hand_blocked && h('p.notice', null, boiler.handBlocked),
    flow.mode_uncertain && h('p.notice', null, boiler.modeUncertain),
    flow.output_blocked && h('p.notice', null, boiler.outputBlocked),
    flow.stale && h('p.small', null, boiler.stale),
    view.mode_entity && modeSwitch(panel, flow, isFixed),
    content(panel, flow, isFixed),
    feedback.at('boiler'));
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
  return h('div.modeSwitch', { role: 'group', 'aria-label': boiler.modeLabel },
    button('follow', boiler.follow, !isFixed), button('fixed', boiler.fixed, isFixed));
}

function automaticPart(panel, flow, isFixed) {
  const { boiler } = panel.t;
  return [
    isFixed && h('p.small', null, boiler.fixedAutomatic),
    isFixed && flow.adequacy === 'short' && h('div.notice', { role: 'status' }, boiler.tooLowAutomatic),
    h('div.deviceRows', null, calculation(panel, flow)),
  ];
}

function fixedPart(panel, flow) {
  const { t: { boiler }, format } = panel;
  const isKnown = Number.isFinite(flow.boiler_set);
  return [
    !isKnown && h('p.notice', null, boiler.askValue),
    h('div.deviceRows', null,
      row('gear', boiler.fixedValue, valueSteps(panel, flow)),
      isKnown && row('timer', boiler.adequacy, boiler.adequate[flow.adequacy] ?? boiler.adequate.unknown)),
    isKnown && flow.adequacy === 'short' && tooLow(panel, flow),
    details(panel, flow, row('check', boiler.adviceInfo, whole(format, flow.manual))),
  ];
}

function tooLow(panel, flow) {
  const { t: { boiler }, format } = panel;
  const current = whole(format, flow.boiler_set);
  const next = Number.isFinite(flow.raise_to) ? whole(format, flow.raise_to) : null;
  return [
    h('div.notice', { role: 'status' }, boiler.tooLow(current, next)),
    next && h('button', {
      id: 'boiler-raise', disabled: !canRecord(panel), onclick: () => void setValue(panel, flow.raise_to),
    }, boiler.didRaise(next)),
  ];
}

function followPart(panel, flow) {
  const { t: { boiler }, format } = panel;
  const advice = whole(format, flow.manual);
  const isSet = Number.isFinite(flow.boiler_set);
  const canFollow = !flow.stale && isInRange(flow.manual) && (!isSet || flow.advice);
  const record = () => {
    if (window.confirm(boiler.recordQuestion(advice))) void setValue(panel, flow.manual);
  };
  return [
    h('div.deviceRows', null, row('flame', boiler.advice, advice), row('gear', boiler.current, valueSteps(panel, flow))),
    ['raise', 'lower'].includes(flow.advice) && h('div.notice', null, boiler[flow.advice](advice)),
    canFollow && h('button', { id: 'boiler-followed', disabled: !canRecord(panel), onclick: record }, boiler.didFollow(advice)),
    details(panel, flow),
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

function details(panel, flow, ...first) {
  const { boiler } = panel.t;
  return foldable(panel, 'boiler', boiler.how,
    h('p.small', null, boiler.explanation), h('div.deviceRows', null, first, calculation(panel, flow)));
}

function calculation({ t: { boiler }, format }, flow) {
  return [
    row('flame', boiler.live, format.celsius(flow.flow)),
    row('signal', boiler.curve, format.celsius(flow.curve)),
    row('home', boiler.roomCorrection, format.difference(flow.room_correction)),
    row('refresh', boiler.learnedShift, format.difference(flow.trim)),
    row('wind', boiler.outdoor, format.celsius(flow.outdoor)),
    Number.isFinite(flow.cold_outdoor) && row('calendar', boiler.coldest, format.celsius(flow.cold_outdoor)),
    row('info', boiler.condensing, flow.condensing ? boiler.condensingYes : boiler.condensingNo),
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
