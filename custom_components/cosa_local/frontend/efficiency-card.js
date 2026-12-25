/* Estimated efficiency and savings; the method is described in docs/verim-ve-tasarruf.md. */
import { foldable, row } from './components.js';
import { h } from './dom.js';

const HARDLY = 0.5; // percent of the gas: not worth touching the boiler
const isNumber = value => typeof value === 'number' && Number.isFinite(value);

export function efficiencyCard(panel, estimate) {
  const { t: { efficiency, unit }, format } = panel;
  const card = (...content) => h('section.surface', { id: 'stats-efficiency' }, h('h2', null, efficiency.heading), content);
  if (!estimate?.available) {
    const why = { outdoor_history: efficiency.needsOutdoor, no_heating: efficiency.noHeating };
    return card(h('p.small', null, why[estimate?.reason] ?? efficiency.none));
  }
  const percent = value => format.percent(value, 1);
  return card(
    estimate.preliminary && h('p.small', null, efficiency.preliminary(format.number(estimate.hours, unit.hours, 0))),
    saving(panel, estimate.flow ?? {}, percent),
    isNumber(estimate.per_kelvin) && row('home', efficiency.cooler, efficiency.lessHeat(percent(estimate.per_kelvin)), efficiency.coolerNote),
    isNumber(estimate.schedule) && row('calendar', efficiency.schedule, percent(estimate.schedule)),
    isNumber(estimate.cycling_loss) && row('info', efficiency.cycling, efficiency.cyclingValue(format.number(estimate.cycling_loss, '', 1))),
    method(panel, estimate));
}

function saving({ t: { efficiency } }, flow, percent) {
  const [now, then] = [percent(flow.efficiency_now), percent(flow.efficiency_recommended)];
  if (!isNumber(flow.saving)) return isNumber(flow.efficiency_recommended) && row('info', efficiency.recommended, then);
  if (Math.abs(flow.saving) < HARDLY) {
    return [h('div.verdict', null, efficiency.alreadyGood), h('p', null, efficiency.alreadyGoodNote(now, then))];
  }
  if (flow.saving < 0) {
    return [h('div.verdict', null, efficiency.moreGas), h('p', null, efficiency.moreGasNote(percent(-flow.saving), now, then))];
  }
  return [h('div.statVal.big', null, percent(flow.saving)), h('p', null, efficiency.saving(percent(flow.saving), now, then))];
}

function method(panel, estimate) {
  const { t: { efficiency, unit }, format } = panel;
  const { signature } = estimate;
  const source = estimate.gains_source === 'measured' ? efficiency.gainsMeasured : efficiency.gainsAssumed;
  return foldable(panel, 'efficiency', efficiency.how,
    row('info', efficiency.outdoor, `${format.number(estimate.hours, unit.hours, 0)} · ${format.celsius(estimate.outdoor)}`),
    row('info', efficiency.gains, `${format.number(estimate.gains, 'K')} · ${source}`),
    row('info', efficiency.degreeHours, format.number(estimate.degree_hours, unit.kelvinHours, 0)),
    signature && row('info', efficiency.signature, [
      efficiency.slope(format.number(signature.slope * 100, '%/K')),
      `R² ${format.number(signature.r2, '', 2)}`,
      format.number(signature.days, unit.days, 0),
    ].join(' · ')),
    h('p.small', null, efficiency.method));
}
