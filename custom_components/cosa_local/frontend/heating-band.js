/* Heating band: how far below the target heating starts and how far above it stops. The row shows the device's
   values; the editor opens below it and writes only when Save is pressed. */
import { choice, row } from './components.js';
import { h } from './dom.js';

const STEPS = Array.from({ length: 10 }, (_, i) => (i + 1) / 10); // 0.1 to 1.0 °C

/** ``editor`` of the panel: { isOpen, values: { low, high } or null, madeOn: the device's values it was made from }. */
export const closedBandEditor = () => ({ isOpen: false, values: null, madeOn: null });

export function heatingBand(panel, lockedBy) {
  const { view, t: { band, common }, busy } = panel;
  const { pidWindowLow: low, pidWindowHigh: high } = view.pid ?? {};
  if (!Number.isFinite(low) || !Number.isFinite(high)) return [];
  const label = bandText(panel, { low, high });
  // Off the grid (set elsewhere): show it, do not offer a write that would be refused.
  if (!isOnGrid(low) || !isOnGrid(high)) {
    return [row('gear', band.label, h('div.lockValue', null, h('span', null, label), h('span.lockHint', null, band.notEditable)))];
  }
  const device = { low: round(low), high: round(high) };
  const editor = currentEditor(panel, device);
  const disabled = busy || !isWritable(panel);
  const toggle = () => {
    panel.band = editor.isOpen ? closedBandEditor() : { ...editor, isOpen: true };
    panel.render();
  };
  return [
    row('gear', band.label, h('div.settingValue', null, h('span', null, label), h('button.pillAction.compactAction', {
      id: 'pid-edit',
      disabled,
      'aria-expanded': editor.isOpen,
      'aria-controls': 'pidEditor',
      'aria-describedby': disabled ? lockedBy : undefined,
      onclick: toggle,
    }, common.change))),
    editor.isOpen && bandEditor(panel, device, editor),
  ];
}

function isWritable({ view }) {
  return view.available === true && view.control?.capabilities?.normal === true && view.status?.pending_write !== true;
}

/** Closed while the settings are locked, and without values that the device has by now. */
function currentEditor(panel, device) {
  const editor = panel.band;
  if (editor.values && isSame(editor.values, device)) editor.values = null;
  if (!isWritable(panel)) editor.isOpen = false;
  return editor;
}

function bandEditor(panel, device, editor) {
  const { t: { band, common }, busy, format } = panel;
  const values = editor.values ?? device;
  const outdated = editor.values !== null && !isSame(editor.madeOn, device);
  // Arrow keys fire change on a closed list: only the draft changes, nothing is written.
  const list = (key, label) => h('label', null, h('span', null, label), choice(panel, {
    id: 'pid-' + key,
    label,
    options: STEPS.map(step => [step, format.celsius(step)]),
    value: values[key],
    onchange: value => {
      panel.band = { isOpen: true, values: { ...values, [key]: Number(value) }, madeOn: editor.values ? editor.madeOn : device };
      panel.render();
    },
  }));
  const cancel = () => {
    panel.band = closedBandEditor();
    panel.render();
  };
  const save = () => {
    editor.isOpen = false;
    void panel.commands.control('pid_window', editor.values, { okText: band.saved(bandText(panel, editor.values)) });
  };
  return h('div.pidEditor', { id: 'pidEditor' },
    h('div.pidGrid', null, list('low', band.low), list('high', band.high)),
    h('p.small', null, band.help),
    outdated && h('p.notice', null, band.changedOnDevice),
    h('div.actions', null,
      h('button.pillAction', { id: 'pid-cancel', disabled: busy, onclick: cancel }, common.cancel),
      h('button.primary', { id: 'pid-save', disabled: busy || !editor.values || outdated, onclick: save }, common.save)));
}

const bandText = ({ format }, { low, high }) => `−${format.number(low)} / +${format.number(high)} °C`;
const round = value => Math.round(value * 10) / 10;
const isSame = (a, b) => a.low === b.low && a.high === b.high;
const isOnGrid = value => value >= 0.1 - 1e-9 && value <= 1 + 1e-9 && Math.abs(value * 10 - Math.round(value * 10)) < 1e-6;
