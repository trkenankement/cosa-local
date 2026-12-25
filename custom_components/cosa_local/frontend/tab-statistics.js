/* Statistics: how long the boiler was asked to heat, comfort, and an estimate of the savings. */
import { columnChart, columnTable, columnsOf } from './chart.js';
import { choice, foldable, noticeBox, row } from './components.js';
import { h } from './dom.js';
import { efficiencyCard } from './efficiency-card.js';
import { gasCard, homeReportCard } from './report-card.js';
import { glyph } from './icons.js';
import { PERIODS, TOLERANCES } from './prefs.js';
import { isEnough, recordedPeriods } from './statistics.js';

const DAY = 86400;
const COMPARABLE = 0.9; // share of the time with records; with less, a difference may only be a gap
const HARDLY = 60; // seconds

export function statisticsTab(panel) {
  const { t, stats } = panel;
  const answer = stats.current;
  return [
    periodChoice(panel),
    answer?.available && stats.isReading && h('p.small.updating', { role: 'status' }, t.statistics.updating),
    answer?.available ? results(panel, answer) : noResults(panel, answer),
  ];
}

// ---- the period

function periodChoice(panel) {
  const { t: { statistics }, stats } = panel;
  const isOpen = panel.open.dates === true || stats.period === 'custom';
  const openDates = () => {
    panel.open.dates = !isOpen || stats.period === 'custom';
    panel.render();
  };
  return h('div.stack.periods', null,
    h('div.periodRow', null,
      panel.isPhone ? periodList(panel, isOpen, openDates) : periodButtons(panel, isOpen, openDates),
      h('button.round', {
        id: 'stats-refresh', 'aria-label': statistics.refreshLabel, title: statistics.refresh,
        disabled: stats.isReading, onclick: () => {
          void stats.read();
          void panel.report.read();
        },
      }, glyph('refresh'))),
    isOpen && dateRange(panel));
}

function choosePeriod(panel, period) {
  panel.open.dates = false;
  panel.feedback.dropAt('dates');
  panel.stats.choose(period);
}

function periodButtons(panel, isOpen, openDates) {
  const { t: { statistics }, stats } = panel;
  return h('div.chips', { role: 'group', 'aria-label': statistics.periodLabel },
    PERIODS.map(period => h('button', {
      id: 'stats-' + period, 'aria-pressed': stats.period === period, onclick: () => choosePeriod(panel, period),
    }, statistics.period[period])),
    h('button', { id: 'stats-dates', 'aria-expanded': isOpen, onclick: openDates }, statistics.customRange));
}

function periodList(panel, isOpen, openDates) {
  const { t: { statistics }, stats } = panel;
  return h('label.field', null, statistics.periodLabel, choice(panel, {
    id: 'stats-period', label: statistics.periodLabel,
    options: [...PERIODS.map(period => [period, statistics.period[period]]), ['custom', statistics.customRange]],
    value: isOpen ? 'custom' : stats.period,
    onchange: value => (value === 'custom' ? openDates() : choosePeriod(panel, PERIODS.find(period => String(period) === value))),
  }));
}

function dateRange(panel) {
  const { t: { statistics }, stats, format } = panel;
  const field = (key, label) => h('label.field', null, label, h('input', {
    type: 'date', id: 'stats-' + key, value: stats.dates[key] ?? '',
    oninput: event => { stats.dates[key] = event.target.value; },
  }));
  const { start, end } = stats.range;
  return h('section.surface.stack', null,
    h('div.pair', null, field('start', statistics.start), field('end', statistics.end)),
    panel.feedback.at('dates'),
    h('div.actions', null,
      h('button.primary', { id: 'stats-custom', onclick: () => stats.chooseDates() }, statistics.show),
      stats.period === 'custom' && h('span.muted', { id: 'shown-range' }, `${format.fullDate(start)} – ${format.fullDate(end)}`)));
}

// ---- without results

function noResults({ t: { statistics, common, shell }, stats }, answer) {
  if (answer?.simulation) return h('p.notice', null, statistics.simulation);
  if (!answer) {
    return h('div', { role: 'status', 'aria-busy': 'true' },
      [1, 2, 3].map(() => h('div.skeleton', null)), h('p.small', null, statistics.reading));
  }
  const { failure = 'unavailable', reason } = answer;
  const text = reason === 'storage' ? statistics.storageFailed
    : failure === 'unavailable' ? statistics.unavailable : shell.failure[failure];
  return noticeBox('error', 'info', { role: 'alert' },
    h('b', null, statistics.failed), h('p', null, text),
    h('button', { id: 'stats-retry', onclick: () => stats.retry() }, common.retry));
}

// ---- results

function results(panel, answer) {
  const { t: { statistics } } = panel;
  return [
    answer.simulation === true && h('p.notice', { id: 'exampleNote' }, statistics.example),
    answer.recording === false && h('p.notice', null, statistics.recordingOff),
    answer.clock_question === true && clockQuestion(statistics),
    h('div.statColumns', null,
      demandCard(panel, answer),
      h('div.stack', null, comfortCard(panel, answer), efficiencyCard(panel, answer.efficiency))),
    details(panel, answer),
    homeReportCard(panel),
    gasCard(panel),
    storage(panel, answer),
  ];
}

/** Recording waits until the user says in Repairs which clock was right. */
function clockQuestion(statistics) {
  return noticeBox('warn', 'info', { id: 'clock-question' },
    h('p', null, statistics.clockQuestion), h('a.button', { href: '/config/repairs' }, statistics.openRepairs));
}

/** What a homeowner asks first: how long did the boiler run? Over several days the day's mean says more than the sum. */
function demandCard(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  const perDay = !stats.isOneDay() && answer.valid >= DAY;
  const columns = columnsOf(recordedPeriods(answer), answer.without_records);
  const isTable = panel.open.statsTable === true;
  const running = columns.length > 1 ? columns.find(column => stats.isNow(column.label))?.label : null;
  const toggle = () => {
    panel.open.statsTable = !isTable;
    panel.render();
  };
  return h('section.surface.statHero', null,
    h('h2', null, statistics.demand),
    h('div.statVal.big', null, format.duration(perDay ? (answer.heat / answer.valid) * DAY : answer.heat)),
    perDay && h('p.muted', null, statistics.perDay(format.duration(answer.heat))),
    isEnough(answer.valid)
      ? h('p.muted', null, statistics.demandShare(format.share(answer.ratio), format.number(answer.starts, '', 0)))
      : tooEarly(panel, answer),
    comparisonLine(panel, answer),
    recordedNote(panel, answer),
    columns.length > 0 ? [
      columnChart(panel, columns, { label: statistics.byPeriod, running }),
      running && running === columns.at(-1).label && h('p.small', null, statistics.stillRunning),
      h('button.quiet', { id: 'stats-table', 'aria-expanded': isTable, onclick: toggle }, isTable ? statistics.hideTable : statistics.showTable),
      isTable && columnTable(panel, columns, answer.without_records),
    ] : h('p.small', null, statistics.noRecords),
    answer.years && yearsTable(panel, answer.years),
    h('p.small', null, statistics.demandNote));
}

/** This year and the last one side by side: what a day of each month needed. */
function yearsTable({ t: { statistics: { years, notRecorded } }, format, stats }, months) {
  const year = Number(stats.today().slice(0, 4));
  if (!months.some(({ before }) => before)) return h('p.small', { id: 'stats-years' }, h('b', null, years.heading), h('br'), years.none);
  const cell = means => h('td', null, means
    ? [format.duration(means.heat_per_day), h('small.partly', null, years.weather(means.outdoor === null ? null : format.celsius(means.outdoor), format.celsius(means.room)))]
    : notRecorded);
  return h('div', { id: 'stats-years' },
    h('h3', null, years.heading),
    h('table', null,
      h('thead', null, h('tr', null, [years.month, year, year - 1].map(name => h('th', { scope: 'col' }, String(name))))),
      h('tbody', null, months.map(({ month, now, before }) => h('tr', { key: month },
        h('th', { scope: 'row' }, format.date(`${year}-${String(month).padStart(2, '0')}-01`, { month: 'long' })), cell(now), cell(before))))),
    h('p.small', null, years.note));
}

/** A period that still runs is compared with the equally long first part of the one before, or not at all: beside a
    whole day, half a day would always look like a saving. */
function comparisonLine(panel, { comparison, heat, coverage, years }) {
  const part = comparison?.same_part;
  if (!part) return null;
  const { t: { statistics: { compare } }, format } = panel;
  const words = years ? compare.year : compare.day; // of the numbers shown: another period may have been chosen since
  const line = text => h('p', { id: 'stats-comparison' }, text);
  const before = format.duration(part.heat);
  if (!(coverage >= COMPARABLE && part.coverage >= COMPARABLE)) return line(words.gaps(before));
  const difference = heat - part.heat;
  if (Math.abs(difference) < HARDLY) return line(words.same(before));
  return line(words[difference > 0 ? 'more' : 'less'](format.duration(Math.abs(difference)), before));
}

/** Says how much of the period is missing in the results. */
function recordedNote({ t: { statistics }, format }, { coverage, valid }) {
  if (typeof coverage !== 'number' || coverage >= 0.9 || !isEnough(valid)) return null;
  const text = coverage < 0.01 ? statistics.hardlyRecorded(format.duration(valid)) : statistics.partlyRecorded(format.share(coverage));
  return h('p.small', { id: 'stats-coverage' }, text);
}

/** In place of a share that a few minutes of records cannot give. */
function tooEarly({ t: { statistics }, stats }, answer) {
  if (answer.recording === false || !stats.isPeriodOpen()) return h('p', null, statistics.tooFewRecords);
  return [h('p.collecting', null, h('b', null, statistics.collecting)), h('p.small', null, statistics.collectingNote)];
}

function comfortCard(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  const share = format.share(answer.comfort);
  const tolerance = format.celsius(stats.shownTolerance);
  return h('section.surface.comfort', { 'aria-busy': stats.isReading ? 'true' : undefined },
    h('h2', null, statistics.comfort),
    isEnough(answer.eligible)
      ? [h('div.statVal.big', null, share), h('p.muted', null, statistics.comfortText(share, tolerance)),
        answer.above >= 0.01 && h('p.small', { id: 'comfort-above' }, statistics.warmer(format.share(answer.above), tolerance))]
      : tooEarly(panel, answer),
    row('home', statistics.meanRoom, `${format.celsius(answer.room)} / ${format.celsius(answer.target)}`),
    h('p.small', { id: 'tolerance-label' }, statistics.tolerance),
    h('div.segments', { role: 'group', 'aria-labelledby': 'tolerance-label' }, TOLERANCES.map(tolerance => h('button', {
      id: 'tolerance-' + tolerance, 'aria-pressed': stats.tolerance === tolerance, onclick: () => stats.chooseTolerance(tolerance),
    }, format.degrees(tolerance)))));
}

function details(panel, answer) {
  const { t: { statistics, common, unit }, format } = panel;
  return h('section.surface.folded', null, foldable(panel, 'statistics', common.details, h('div', null,
    row('flame', statistics.cycle, format.duration(answer.cycle)),
    row('info', statistics.deviation, format.celsius(answer.mae, 2)),
    row('info', statistics.below, format.number(answer.cold, unit.degreeHours, 2)),
    row('info', statistics.above, format.number(answer.hot, unit.degreeHours, 2)),
    row('timer', statistics.recorded, recordedTime(format, answer))),
  h('p.small', null, statistics.comfortNote)));
}

function recordedTime(format, { coverage, valid }) {
  return isEnough(valid) ? `${format.share(coverage)} · ${format.duration(valid)}` : format.duration(valid);
}

function storage(panel, answer) {
  const { t: { statistics }, format, stats } = panel;
  return h('section.surface.folded', null, foldable(panel, 'storage', statistics.storage,
    Number.isFinite(answer.size_bytes) && h('p.small', null, statistics.fileSize(format.number(answer.size_bytes / 1024))),
    panel.feedback.at('storage'),
    h('div.actions', null,
      h('button', {
        id: 'stats-csv', disabled: !recordedPeriods(answer).length || stats.isReading, onclick: () => stats.download(answer),
      }, statistics.download),
      answer.simulation !== true && h('button.quiet.danger', {
        id: 'stats-clear', disabled: panel.busy || stats.isReading, onclick: () => void stats.clear(),
      }, statistics.clear))));
}
