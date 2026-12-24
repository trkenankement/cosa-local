/* Choices about this screen that stay for the user's next visit in this browser. They are never sent anywhere. */
import { recall, remember } from './storage.js';

export const DIAL_STEPS = [0.1, 0.2, 0.5, 1];
export const PERIODS = [1, 'yesterday', 7, 30, 'month', 'previous', 365];
export const TOLERANCES = [0.3, 0.5, 0.7, 1]; // the ones the backend knows

const DEFAULTS = { dialStep: DIAL_STEPS[0], period: 7, tolerance: 0.5 };

export function restorePreferences(panel) {
  const kept = recall('prefs') ?? {};
  const known = (list, name) => (list.includes(kept[name]) ? kept[name] : DEFAULTS[name]);
  panel.dialStep = known(DIAL_STEPS, 'dialStep');
  panel.stats.period = known(PERIODS, 'period');
  panel.stats.tolerance = known(TOLERANCES, 'tolerance');
}

/** A range of dates is not kept: next week it would be the wrong one. */
export function keepPreferences(panel) {
  const { dialStep, stats: { period, tolerance } } = panel;
  const kept = recall('prefs');
  remember('prefs', {
    user: panel.hass.user.id, dialStep, period: PERIODS.includes(period) ? period : kept?.period ?? DEFAULTS.period, tolerance,
  });
}
