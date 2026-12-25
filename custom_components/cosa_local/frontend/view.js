/* Checks the backend's answer about one device, so that nothing incomplete is shown as a current setting. */
import { InvalidAnswer } from './failures.js';
import { PROFILES } from './program-model.js';

const DURATIONS = [15, 30, 45, 60, 75, 90];

/** The answer itself when it is complete, what can be shown without a device, or null. Throws when it is wrong. */
export function checkedView(answer) {
  if (!answer || typeof answer !== 'object') return null;
  if (answer.available !== true) return withoutDevice(answer);
  if (!hasProgram(answer)) throw new InvalidAnswer('invalid program');
  if (answer.control !== undefined && !isControl(answer.control)) throw new InvalidAnswer('invalid control state');
  return answer;
}

/** Home Assistant runs the weekly program; the thermostat itself is in manual mode then. */
export const isRunByHomeAssistant = view => view.mode === 'manual' && view.control?.program_by_ha === true;

function withoutDevice(answer) {
  const { status, room, health, last_action, simulation } = answer;
  return { available: false, simulation: simulation === true, status: status || {}, room: room || {}, health, last_action };
}

function hasProgram({ rows, revision, profiles }) {
  return Array.isArray(rows) && rows.length === 7 && rows.every(row => typeof row === 'string' && /^\d{96}$/.test(row))
    && typeof revision === 'string' && /^[a-f0-9]{64}$/.test(revision)
    && PROFILES.every(name => typeof profiles?.[name] === 'number' && Number.isFinite(profiles[name]));
}

function isControl(control) {
  const areBooleans = (object, names) => names.every(name => typeof object?.[name] === 'boolean');
  return Boolean(control) && PROFILES.includes(control.option) && Number.isFinite(control.target)
    && DURATIONS.includes(control.duration)
    && areBooleans(control, ['detection', 'window_detected', 'ventilation', 'heating'])
    && areBooleans(control.capabilities, ['normal', 'ventilation_on', 'ventilation_off']);
}
