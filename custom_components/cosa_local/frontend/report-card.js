/* The home's heat report and the gas use; the method is described in docs/isi-karnesi.md. */
import { foldable, row } from './components.js';
import { h } from './dom.js';

const SETTINGS = '/config/integrations/integration/cosa_local';
const HARDLY = 0.01; // a change of less than 1 % says nothing

/** An amount of gas in the unit in which it is entered on the Energy page. */
function amount(format, { unit, per_kwh: perKwh }, kwh) {
  const value = kwh * perKwh;
  return format.number(value, unit, Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 1 ? 1 : 2);
}

// ---- how the home holds heat

export function homeReportCard(panel) {
  const { t: { report }, report: { answer } } = panel;
  if (!answer?.available) return null; // the statistics above already say what is wrong
  return h('section.surface', { id: 'home-report' },
    h('h2', null, report.heading),
    h('div.reportTiles', null, holding(panel, answer.cooling), warming(panel, answer.warming), loss(panel, answer)),
    forecast(panel, answer.forecast),
    foldable(panel, 'report', report.how, h('p.small', null, report.method)));
}

const tile = (id, name, value, note) => h('div.fact', { id },
  h('span.muted', null, name), value && h('b', null, value), h('p.small', null, note));

function holding({ t: { report }, format }, { available, per_hour: perHour, outdoor, missing }) {
  if (!available) return tile('report-holding', report.holding, '', missing ? report.holdingMissing(missing) : report.holdingUnclear);
  return tile('report-holding', report.holding, report.perHour(format.celsius(perHour, 2)), report.holdingNote(format.celsius(outdoor, 0)));
}

function warming({ t: { report, unit }, format }, { available, minutes_per_degree: minutes, count, missing }) {
  if (!available) return tile('report-warming', report.warming, '', report.warmingMissing(missing));
  return tile('report-warming', report.warming, report.perDegree(minutes < 90 ? format.number(minutes, unit.minutes, 0) : format.duration(minutes * 60)), report.warmingNote(count));
}

function loss({ t: { report }, format }, { loss: { available, kwh }, gas, hot_water: hotWater }) {
  if (!available) return tile('report-loss', report.loss, '', gas.status === 'ready' ? report.lossUncovered : report.lossNoGas);
  return tile('report-loss', report.loss, report.perDay(amount(format, gas, kwh)), hotWater.source ? report.lossNote : report.lossWithWater);
}

function forecast({ t: { report }, format }, expected) {
  if (!expected) return null;
  const time = seconds => format.dayTime(seconds);
  return h('p.forecast', { id: 'report-forecast' },
    report.forecast(time(expected.start), time(expected.warm), format.celsius(expected.target)),
    ' ', h('span.small', null, report.forecastNote));
}

// ---- gas

export function gasCard(panel) {
  const { t: { gas }, report: { answer } } = panel;
  if (!answer?.available) return null;
  const { periods, comparison } = answer;
  return h('section.surface.gasCard', { id: 'gas' },
    h('h2', null, comparison?.kind === 'time' ? gas.headingTime : gas.heading),
    comparisonPart(panel, answer),
    periods.length > 0 ? periodTable(panel, answer) : noGas(panel, answer.gas));
}

function comparisonPart({ t: { gas }, format }, { comparison, gas: source, hot_water: hotWater }) {
  if (!comparison) return null;
  if (comparison.kind === 'none') {
    return h('p.small', null, comparison.missing_days ? gas.moreDays(comparison.missing_days) : gas.nextMonth);
  }
  const { total, weather, own, money, first, second } = comparison;
  const words = comparison.kind === 'time' ? gas.time : gas.use;
  const share = format.percent(Math.round(Math.abs(total) * 100));
  const verdict = Math.abs(total) < HARDLY ? words.same : words[total < 0 ? 'less' : 'more'](share);
  const hasWeather = Number.isFinite(weather);
  const isYears = first[1].slice(0, 4) !== second[1].slice(0, 4);
  const ownText = format.change(own)
    + (Number.isFinite(money) && Math.abs(own) >= HARDLY ? ` · ${gas[money < 0 ? 'saved' : 'spent'](format.money(Math.abs(money), source.currency))}` : '');
  return [
    h('div.statVal.big', { id: 'gas-verdict' }, verdict),
    h('p.muted', null, gas.compared(format.span(second, isYears), format.span(first, isYears))),
    hasWeather
      ? [row('wind', gas.weather, format.change(weather)), row('home', gas.own, ownText, gas.ownNote)]
      : h('p.small', null, gas.noWeather),
    hasWeather && comparison.kind === 'gas' && h('p.small', null, waterNote(gas, format, source, hotWater)),
  ];
}

function waterNote(gas, format, source, { kwh_per_day: perDay, source: known }) {
  return known ? gas.water[known](amount(format, source, perDay)) : gas.water.unknown;
}

function periodTable(panel, { periods, gas: source }) {
  const { t: { gas }, format } = panel;
  const hasCost = periods.some(period => period.cost);
  const other = ({ m3, kwh }) => source.unit === 'kWh' ? format.number(m3, 'm³') : format.number(kwh, 'kWh', 0);
  return foldable(panel, 'gas', gas.periods(periods.length),
    h('table', { id: 'gas-periods' },
      h('thead', null, h('tr', null,
        [gas.table.period, gas.table.gas, hasCost && gas.table.cost, gas.table.outdoor].filter(Boolean).map(name => h('th', { scope: 'col' }, name)))),
      h('tbody', null, [...periods].reverse().map(period => {
        return h('tr', { key: period.span[0] },
          h('th', { scope: 'row' }, format.span(period.span), h('span.small.partly', null, period.span[1].slice(0, 4))),
          h('td', null, amount(format, source, period.kwh), source.converted && h('span.small.partly', null, other(period))),
          hasCost && h('td', null, format.money(period.cost, source.currency)),
          h('td', null, format.celsius(period.outdoor)));
      }))),
    h('p.small', null, source.converted
      ? gas.source(source.name || gas.example, format.number(source.factor, 'kWh', 2))
      : gas.sourceOnly(source.name)));
}

function noGas({ t: { gas } }, { status }) {
  if (status === 'off') return null;
  return h('div.gasHint', null,
    h('p.small', null, gas.status[status] ?? gas.status.error),
    status !== 'error' && h('a.button', { href: status === 'no_source' || status === 'empty' ? '/config/energy' : SETTINGS },
      status === 'no_source' || status === 'empty' ? gas.openEnergy : gas.openSettings));
}
