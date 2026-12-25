/* Building blocks shared by the tabs. */
import { h } from './dom.js';
import { glyph } from './icons.js';

export const LIMITS = { low: 5, high: 32 }; // °C, of the thermostat

/** One line of a card: icon and name on the left, the value (text or a control) on the right. ``note`` explains the name. */
export function row(icon, label, value, note) {
  return h('div.deviceRow', null,
    glyph(icon),
    h('div.deviceLabel', null, h('span', null, label), note && h('div.small', null, note)),
    h('div.deviceValue', null, value));
}

/** A coloured box with an icon. ``tone``: '', 'warn' or 'error'. */
export function noticeBox(tone, icon, attributes, ...content) {
  return h('div.notice', { class: tone, ...attributes }, glyph(icon), h('div.messageBody', null, content));
}

/** A folded part. Whether it is open is kept in the panel, not in the element, so a redraw cannot close it. */
export function foldable(panel, key, label, ...content) {
  const open = panel.open[key] === true;
  const toggle = event => {
    event.preventDefault();
    panel.open[key] = !open;
    panel.render();
  };
  return h('details.compactDetails', { key: 'section-' + key, open }, h('summary', { onclick: toggle }, label), h('div.body', null, content));
}

/** A list of [value, text] choices. */
export function choice(panel, { id, label, options, value, disabled = false, onchange, ...attributes }) {
  return h('select', {
    id,
    'aria-label': label,
    value: String(value),
    disabled: panel.busy || disabled,
    onchange: event => onchange(event.target.value),
    ...attributes,
  }, options.map(([key, text]) => h('option', { key: String(key), value: String(key) }, text)));
}

/** A button that sends one command to the thermostat. ``isDone``: the thermostat is like this already. */
export function commandButton(panel, { id, type = 'button', operation, parameters = {}, allowed, isDone, content, ...attributes }) {
  return h(type, {
    id,
    disabled: panel.busy || !allowed,
    'aria-busy': panel.feedback.isBusyWith(id) ? 'true' : undefined,
    onclick: () => {
      if (!isDone) void panel.commands.control(operation, parameters, { button: id });
    },
    ...attributes,
  }, content);
}

/** The − and + buttons of a temperature with something in between. ``setting`` is explained in temperature-input.js. */
export function temperatureSteps(panel, setting, { idPrefix, shown, allowed, decrease, increase }, between) {
  const now = `${panel.t.common.now} ${panel.format.celsius(shown)}`;
  const button = (sign, label, id, step) => {
    const next = Math.round(Math.min(LIMITS.high, Math.max(LIMITS.low, shown + step)) * 10) / 10;
    return h('button', {
      id: idPrefix + id,
      'aria-label': `${label}, ${now}`,
      disabled: panel.busy || !allowed || next === shown,
      onclick: () => panel.temperatures.change(setting, next),
    }, sign);
  };
  return [button('−', decrease, 'dec', -panel.dialStep), between, button('+', increase, 'inc', panel.dialStep)];
}
