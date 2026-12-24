/* Building blocks shared by the tabs. */
import { h } from './dom.js';
import { glyph } from './icons.js';

const LIMITS = { low: 5, high: 32 }; // °C, of the thermostat

/** One line of a card: icon and name on the left, the value (text or a control) on the right. */
export function row(icon, label, value) {
  return h('div.deviceRow', null,
    h('div.deviceLabel', null, glyph(icon), label),
    h('div.deviceValue', null, value));
}

/** A folded part. Whether it is open is kept in the panel, not in the element, so a redraw cannot close it. */
export function foldable(panel, key, label, ...content) {
  const open = panel.open[key] === true;
  const toggle = event => {
    event.preventDefault();
    panel.open[key] = !open;
    panel.render();
  };
  return h('details.compactDetails', { key: 'section-' + key, open }, h('summary', { onclick: toggle }, label), content);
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
