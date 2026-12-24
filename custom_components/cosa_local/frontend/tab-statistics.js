/* Statistics: how long the boiler was asked to heat, comfort, and an estimate of the savings. */
import { foldable, row } from './components.js';
import { h } from './dom.js';
import { efficiencyCard } from './efficiency-card.js';
import { glyph } from './icons.js';
import { recordedPeriods } from './statistics.js';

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
    h('button', { id: 'stats-custom', onclick: () => stats.chooseDates() }, statistics.show)));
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
  const { t: { statistics }, format } = panel;
  const partly = typeof answer.coverage === 'number' && answer.coverage < 0.9;
  return [
    demandCard(panel, answer),
    partly && h('p.notice', null, statistics.partlyRecorded(format.share(answer.coverage))),
    answer.recording === false && h('p.notice', null, statistics.recordingOff),
    periodList(panel, answer),
    comfortCard(panel, answer),
    efficiencyCard(panel, answer.efficiency),
    details(panel, answer),
    h('p.small', null, statistics.demandNote),
    storage(panel, answer),
  ];
}

/** What a homeowner asks first: how long did the boiler run? */
function demandCard({ t: { statistics }, format, stats }, answer) {
  const { comparison } = answer;
  const previous = stats.period === 1 ? statistics.period.yesterday : statistics.previousMonth;
  return h('section.surface.statHero', null,
    h('div.label', null, statistics.demand),
    h('div.statVal', null, format.duration(answer.heat)),
    h('p', null, statistics.demandShare(format.share(answer.ratio), format.number(answer.starts, '', 0))),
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

function comfortCard({ t: { statistics }, format, stats }, answer) {
  const share = format.share(answer.comfort);
  return h('section.surface', null,
    h('h2', null, statistics.comfort),
    h('div.statVal', null, share),
    h('p', null, statistics.comfortText(share, format.celsius(stats.tolerance))),
    row('home', statistics.meanRoom, `${format.celsius(answer.room)} / ${format.celsius(answer.target)}`));
}

function details(panel, answer) {
  const { t: { statistics, common, unit }, format } = panel;
  return foldable(panel, 'statistics', common.details,
    row('info', statistics.below, format.number(answer.cold, unit.degreeHours, 2)),
    row('info', statistics.above, format.number(answer.hot, unit.degreeHours, 2)),
    row('info', statistics.deviation, format.celsius(answer.mae, 2)),
    row('info', statistics.cycle, format.duration(answer.cycle)),
    row('info', statistics.recorded, `${format.share(answer.coverage)} · ${format.duration(answer.valid)}`),
    h('p.small', null, statistics.comfortNote));
}

function storage(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  return foldable(panel, 'storage', statistics.storage,
    Number.isFinite(answer.size_bytes) && h('p.small', null, statistics.fileSize(format.number(answer.size_bytes / 1024))),
    h('button', {
      id: 'stats-csv', disabled: !recordedPeriods(answer).length || stats.isReading, onclick: () => stats.download(answer),
    }, statistics.download),
    h('button', {
      id: 'stats-clear', disabled: panel.busy || stats.isReading, onclick: () => void stats.clear(),
    }, statistics.clear));
}
