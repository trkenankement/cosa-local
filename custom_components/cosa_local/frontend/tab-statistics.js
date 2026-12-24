/* Statistics: how long the boiler was asked to heat, comfort, and an estimate of the savings. */
import { foldable, row } from './components.js';
import { h } from './dom.js';
import { efficiencyCard } from './efficiency-card.js';
import { glyph } from './icons.js';
import { isEnough, recordedPeriods } from './statistics.js';

const PERIODS = [1, 'yesterday', 7, 'month', 'previous', 30, 365];

export function statisticsTab(panel) {
  const { t, stats } = panel;
  const answer = stats.current;
  return [
    periodButtons(panel),
    dateRange(panel),
    stats.period === 'custom' && h('p.small', null, `${stats.range.start} – ${stats.range.end}`),
    answer?.available && stats.isReading && h('p.notice', { role: 'status' }, t.statistics.updating),
    answer?.available ? results(panel, answer) : noResults(panel, answer),
  ];
}

function periodButtons({ t: { statistics }, stats }) {
  return h('div.draftChips', null,
    PERIODS.map(period => h('button', {
      id: 'stats-' + period, 'aria-pressed': stats.period === period, onclick: () => stats.choose(period),
    }, statistics.period[period])),
    h('button.refresh.statsRefresh', {
      id: 'stats-refresh', 'aria-label': statistics.refreshLabel, title: statistics.refresh,
      disabled: stats.isReading, onclick: () => void stats.read(),
    }, glyph('refresh')));
}

function dateRange(panel) {
  const { t: { statistics }, stats } = panel;
  const field = (key, label) => h('label', null, label, h('input', {
    type: 'date', id: 'stats-' + key, value: stats.dates[key] ?? '',
    oninput: event => { stats.dates[key] = event.target.value; },
  }));
  return foldable(panel, 'dates', statistics.customRange, h('div.draftChips', null,
    field('start', statistics.start), field('end', statistics.end),
    h('button', { id: 'stats-custom', onclick: () => stats.chooseDates() }, statistics.show)), panel.feedback.at('dates'));
}

function noResults({ t: { statistics, common, shell }, stats }, answer) {
  if (answer?.simulation) return h('p.notice', null, statistics.simulation);
  if (!answer) {
    return [
      h('div.skeletonBox', { role: 'status', 'aria-busy': 'true', 'aria-label': statistics.reading },
        [1, 2, 3].map(() => h('div.skeleton', null))),
      h('p.notice', null, statistics.reading),
    ];
  }
  const { failure = 'unavailable', reason } = answer;
  const text = reason === 'storage' ? statistics.storageFailed
    : failure === 'unavailable' ? statistics.unavailable : shell.failure[failure];
  return [
    h('p.notice', { role: 'alert' }, text),
    h('button', { id: 'stats-retry', onclick: () => stats.retry() }, common.retry),
  ];
}

function results(panel, answer) {
  const { t: { statistics } } = panel;
  return [
    answer.simulation === true && h('p.notice', { id: 'exampleNote' }, statistics.example),
    demandCard(panel, answer),
    recordedNote(panel, answer),
    answer.recording === false && h('p.notice', null, statistics.recordingOff),
    periodList(panel, answer),
    comfortCard(panel, answer),
    efficiencyCard(panel, answer.efficiency),
    details(panel, answer),
    h('p.small', null, statistics.demandNote),
    storage(panel, answer),
  ];
}

/** Says how much of the period is missing in the results. */
function recordedNote({ t: { statistics }, format }, { coverage, valid }) {
  if (typeof coverage !== 'number' || coverage >= 0.9 || !isEnough(valid)) return null;
  const text = coverage < 0.01 ? statistics.hardlyRecorded(format.duration(valid)) : statistics.partlyRecorded(format.share(coverage));
  return h('p.notice', null, text);
}

/** In place of a share that a few minutes of records cannot give. */
function tooEarly({ t: { statistics }, stats }, answer) {
  if (answer.recording === false || !stats.isPeriodOpen()) return h('p', null, statistics.tooFewRecords);
  return [h('p.collecting', null, h('b', null, statistics.collecting)), h('p.small', null, statistics.collectingNote)];
}

/** What a homeowner asks first: how long did the boiler run? */
function demandCard(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  const { comparison } = answer;
  const previous = stats.period === 1 ? statistics.period.yesterday : statistics.previousMonth;
  return h('section.surface.statHero', null,
    h('div.label', null, statistics.demand),
    h('div.statVal', null, format.duration(answer.heat)),
    isEnough(answer.valid)
      ? h('p', null, statistics.demandShare(format.share(answer.ratio), format.number(answer.starts, '', 0)))
      : tooEarly(panel, answer),
    comparison && h('p.small', null,
      statistics.comparison(previous, format.duration(comparison.heat), format.share(comparison.coverage))));
}

function periodList({ t: { statistics }, format }, answer) {
  const parts = recordedPeriods(answer);
  const longest = Math.max(1, ...parts.map(part => part.seconds));
  const width = seconds => 100 * Math.max(0, Math.min(1, seconds / longest));
  return h('section.surface', null,
    h('h2', null, statistics.byPeriod),
    h('div.statRows', null,
      parts.map(part => h('div.statRow', { key: part.label },
        h('span', null, part.label),
        h('div.statBar', null, h('i', { style: `width: ${width(part.seconds)}%;` })),
        h('span.statRowVal', null,
          h('b', null, format.duration(part.seconds)),
          h('small', null, `${format.celsius(part.room)} / ${format.celsius(part.target)}`)))),
      !parts.length && h('p.small', null, statistics.noRecords)),
    h('p.small', null, statistics.byPeriodNote));
}

function comfortCard(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  const share = format.share(answer.comfort);
  return h('section.surface', null,
    h('h2', null, statistics.comfort),
    isEnough(answer.eligible)
      ? [h('div.statVal', null, share), h('p', null, statistics.comfortText(share, format.celsius(stats.tolerance)))]
      : tooEarly(panel, answer),
    row('home', statistics.meanRoom, `${format.celsius(answer.room)} / ${format.celsius(answer.target)}`));
}

function details(panel, answer) {
  const { t: { statistics, common, unit }, format } = panel;
  return foldable(panel, 'statistics', common.details,
    row('info', statistics.below, format.number(answer.cold, unit.degreeHours, 2)),
    row('info', statistics.above, format.number(answer.hot, unit.degreeHours, 2)),
    row('info', statistics.deviation, format.celsius(answer.mae, 2)),
    row('info', statistics.cycle, format.duration(answer.cycle)),
    row('info', statistics.recorded, recordedTime(format, answer)),
    h('p.small', null, statistics.comfortNote));
}

function recordedTime(format, { coverage, valid }) {
  return isEnough(valid) ? `${format.share(coverage)} · ${format.duration(valid)}` : format.duration(valid);
}

function storage(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  return foldable(panel, 'storage', statistics.storage,
    Number.isFinite(answer.size_bytes) && h('p.small', null, statistics.fileSize(format.number(answer.size_bytes / 1024))),
    h('button', {
      id: 'stats-csv', disabled: !recordedPeriods(answer).length || stats.isReading, onclick: () => stats.download(answer),
    }, statistics.download),
    answer.simulation !== true && h('button', {
      id: 'stats-clear', disabled: panel.busy || stats.isReading, onclick: () => void stats.clear(),
    }, statistics.clear));
}
