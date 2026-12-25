"""Pure local statistics: no device, network or fabricated historical backfill."""

from datetime import datetime, timezone
import math
import unittest
from zoneinfo import ZoneInfo

from custom_components.cosa_local.statistics import OUTDOOR, SIZE, UNLIMITED, LocalStatistics, kept_days


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.t = 1796601600  # fixed UTC timestamp at an hour boundary
        self.stats = LocalStatistics(now=self.t)
        self.on = (21.0, 22.0, True, 'manual', 'home', False)
        self.off = (22.0, 22.0, False, 'manual', 'home', False)

    def test_missing_and_disconnected_are_not_zero_filled(self):
        s = self.stats
        s.observe(self.t, self.on)
        s.observe(self.t + 60, self.on)
        s.observe(self.t + 61, None)
        s.observe(self.t + 600, self.off)
        s.observe(self.t + 660, self.off)
        r = s.summary(1, 0.5, 'UTC', now=self.t + 660)
        self.assertEqual(r['valid'], 120)
        self.assertEqual(r['heat'], 60)
        self.assertEqual(r['ratio'], 0.5)
        self.assertEqual(r['comfort'], 0.5)
        self.assertEqual(r['mae'], 0.5)

    def test_incomplete_cycles_do_not_stand_for_the_period(self):
        s = self.stats
        for t, state in [(0, self.off), (10, self.on), (26, self.off), (40, self.on), (100, self.on), (101, None)]:
            s.observe(self.t + t, state)
        result = s.summary(1, 0.5, 'UTC', now=self.t + 120)
        self.assertEqual(result['heat'], 76)
        self.assertIsNone(result['cycle'])

    def test_cycle_sample_and_duration_guards(self):
        s = self.stats
        for i in range(3):
            s.observe(self.t + 120 * i, self.off)
            s.observe(self.t + 120 * i + 60, self.on)
        s.observe(self.t + 360, self.off)

        def mean():
            return s.summary(1, 0.5, 'UTC', now=self.t + 600)['cycle']

        self.assertEqual(mean(), 60)
        s.observe(self.t + 420, self.on)
        s.observe(self.t + 480, self.on)
        self.assertIsNone(mean())  # 180 of 240 seconds
        s.hours[self.t][8] = 290  # a demand that began shortly before the period
        self.assertIsNotNone(mean())
        s.hours[self.t][8] = 360  # cycle from before the period
        self.assertIsNone(mean())

    def test_two_restarts_during_steady_demand_keep_only_observed_seconds(self):
        s = self.stats
        for start, stop in [(0, 106), (158, 265), (317, 377)]:
            for second in range(start, stop + 1):
                s.observe(self.t + second, self.on, 8.0)
            s = LocalStatistics(s.data(), now=self.t + stop + 1)
        report = s.summary(1, 0.5, 'UTC', self.t + 400)
        self.assertEqual(report['heat'], 106 + 107 + 60)
        self.assertEqual(report['valid'], report['heat'])
        self.assertEqual(report['starts'], 0)
        self.assertEqual(report['complete_cycles'], 0)
        self.assertEqual(s.hourly(1, 'UTC', self.t + 400)[0][3], report['heat'])

    def test_partial_minute_survives_a_disconnect_across_an_hour(self):
        for t in (3590, 3599, 3601, 3614):
            self.stats.observe(self.t + t, self.on)
        self.stats.observe(self.t + 3615, None)
        self.stats.observe(self.t + 3625, self.off)
        self.stats.observe(self.t + 3630, self.off)
        self.assertEqual(self.stats.hours[self.t][1], 10)
        self.assertEqual(self.stats.hours[self.t + 3600][1], 14)
        result = self.stats.summary(1, 0.5, 'UTC', self.t + 3640)
        self.assertEqual((result['valid'], result['heat']), (29, 24))

    def test_empty_history_unknown(self):
        r = self.stats.summary(1, 0.5, 'UTC', now=self.t + 3600)
        self.assertEqual(r['valid'], 0)
        self.assertIsNone(r['heat'])
        self.assertIsNone(r['comfort'])

    def test_malformed_hour_does_not_hide_valid_history(self):
        self.stats.observe(self.t, self.on)
        self.stats.observe(self.t + 60, self.on)
        stored = self.stats.data()
        row = stored['hours'][str(self.t)]
        for key, values in [('²', row), (str(self.t - 3600), [10**400, *row[1:]])]:
            with self.subTest(key=key):
                mixed = {**stored, 'hours': {key: values, **stored['hours']}}
                restored = LocalStatistics(mixed, now=self.t + 60)
                self.assertEqual(restored.data(), stored)

    def test_gap_and_restart_do_not_bridge(self):
        s = self.stats
        s.observe(self.t, self.on)
        s.observe(self.t + 100, self.on)
        s.observe(self.t + 160, self.on)
        restored = LocalStatistics(s.data(), now=self.t + 160)
        restored.observe(self.t + 300, self.on)
        restored.observe(self.t + 360, self.on)
        self.assertEqual(restored.summary(1, 0.5, 'UTC', now=self.t + 360)['valid'], 120)

    def comfort(self, *rooms, target=20.0, tolerance=0.5):
        stats = LocalStatistics(now=self.t)
        for i, room in enumerate([*rooms, rooms[-1]]):
            stats.observe(self.t + 60 * i, (room, target, False, 'schedule', 'home', False))
        report = LocalStatistics(stats.data(), now=self.t + 600).summary(1, tolerance, 'UTC', now=self.t + 600)
        return round(report['comfort'], 3), round(report['above'], 3)

    def test_a_home_that_is_warm_by_itself_is_comfortable(self):
        self.assertEqual(self.comfort(22.4, 22.4), (1.0, 1.0))
        self.assertEqual(self.comfort(20.2, 22.4), (1.0, 0.5))
        self.assertEqual(self.comfort(19.0, 21.0), (0.5, 0.5))  # an hour with both sides is divided by their size
        self.assertEqual(self.comfort(19.0, 20.0), (0.5, 0.0))
        self.assertEqual(self.comfort(19.0), (0.0, 0.0))

    def test_away_excluded_from_comfort(self):
        s = self.stats
        sample = (20.0, 17.0, False, 'manual', 'away', False)
        s.observe(self.t, sample)
        s.observe(self.t + 60, sample)
        r = s.summary(1, 0.5, 'UTC', now=self.t + 60)
        self.assertEqual(r['valid'], 60)
        self.assertIsNone(r['comfort'])
        self.assertEqual(r['heat'], 0)

    def test_clock_rewind_does_not_duplicate_or_drop_history(self):
        stats = self.stats
        for second in range(0, 3601, 60):
            stats.observe(self.t + second, self.on)
        for second in range(3000, 3601, 60):
            stats.observe(self.t + second, self.on)
        self.assertEqual(stats.summary(1, 0.5, 'UTC', self.t + 3600)['heat'], 3600)
        saved = LocalStatistics(stats.data(), self.t + 3600)
        self.assertEqual(saved.summary(1, 0.5, 'UTC', self.t + 3600)['heat'], 3600)
        saved.observe(self.t + 3600, self.on)
        saved.observe(self.t + 3660, self.on)
        self.assertEqual(saved.summary(1, 0.5, 'UTC', self.t + 3660)['heat'], 3660)

    def test_month_custom_dates_and_retention(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        zone = 'Europe/Istanbul'
        t = datetime(2026, 12, 1, tzinfo=ZoneInfo(zone)).timestamp()
        s = LocalStatistics(now=t - 60)
        for at in (t - 60, t, t + 60):
            s.observe(at, self.on)
        for days in ('month', 'previous', 'yesterday'):
            self.assertEqual(s.summary(days, 0.5, zone, t + 60)['heat'], 60)
        self.assertEqual(s.summary('custom', 0.5, zone, t + 60, start='2026-11-30', end='2026-12-01')['heat'], 120)
        one_day = s.summary('custom', 0.5, zone, t + 60, start='2026-11-30', end='2026-11-30')['series']
        self.assertTrue(one_day and all(point['label'].endswith(':00') for point in one_day), one_day)
        with self.assertRaises(ValueError):
            s.summary('custom', 0.5, zone, t + 60, start='2026-12-02', end='2026-12-01')
        s.prune(t + 86400 * 9, 7)
        self.assertEqual(s.hours, {})

    def test_restart_while_clock_behind_preserves_next_bucket(self):
        s = self.stats
        for delta in (3540, 3600, 3660):
            s.observe(self.t + delta, self.on)
        restored = LocalStatistics(s.data(), self.t + 3500)
        restored.observe(self.t + 3590, self.off)
        self.assertEqual(restored.summary(1, 0.5, 'UTC', self.t + 3660)['heat'], 120)

    def test_boot_before_clock_sync(self):
        for offset in (0, 60):
            self.stats.observe(self.t + offset, self.on)
        restored = LocalStatistics(self.stats.data(), self.t - 2 * 86400)
        for offset in (-86400, -86340, 120, 180):
            restored.observe(self.t + offset, self.on)
        self.assertEqual(sum(row[1] for row in restored.hours.values()), 120)

    def test_isolated_future_record_after_correction(self):
        for offset in (0, 60, 172800, 172860):
            self.stats.observe(self.t + offset, self.on)
        restored = LocalStatistics(self.stats.data(), self.t + 120)
        for offset in range(120, 481, 60):
            restored.observe(self.t + offset, self.on)
        self.assertEqual(restored.through, self.t + 480)
        self.assertEqual(restored.hours[self.t][1], 120)

    def test_slow_clock_sync_preserves_contiguous_history(self):
        for offset in range(0, 10801, 60):
            self.stats.observe(self.t + offset, self.on)
        restored = LocalStatistics(self.stats.data(), self.t)
        for offset in range(0, 601, 60):
            restored.observe(self.t + offset, self.on)
        self.assertEqual(restored.through, self.t + 10800)
        self.assertEqual(sum(row[1] for row in restored.hours.values()), 10800)

    def test_year_of_minute_samples_and_retention(self):
        stats = self.stats
        for minute in range(365 * 1440 + 1):
            stats.observe(self.t + minute * 60, self.on if minute % 60 < 30 else self.off)
        self.assertEqual(sum(row[0] for row in stats.hours.values()), 365 * 86400)
        self.assertEqual(sum(row[1] for row in stats.hours.values()), 365 * 43200)
        for days in (367, 180, 90, 30, 7):
            stats.prune(self.t + 365 * 86400, days)
            self.assertEqual(sum(row[0] for row in stats.hours.values()), min(365, days) * 86400)

    def test_without_a_limit_nothing_is_deleted(self):
        stats = self.stats
        stats.hours = {self.t + h * 3600: [3600.0] + [0.0] * (SIZE - 1) for h in range(0, 4000 * 24, 24)}
        now = self.t + 4000 * 86400
        stats.prune(now, kept_days({}))
        self.assertEqual(len(LocalStatistics(stats.data(), now=now).hours), 4000)
        self.assertEqual(
            [kept_days({'history_days': days}) for days in (UNLIMITED, 367, 180)], [math.inf, math.inf, 180]
        )
        self.assertEqual(len(stats.data(now - 10 * 86400)['hours']), 10)

    def test_this_year_beside_the_same_part_of_the_last_one(self):
        def hour(day, at, heat):
            values = [0.0] * SIZE
            values[0], values[1], values[4], values[5] = 3600.0, heat, 3600 * 21.0, 3600 * 21.0
            values[OUTDOOR], values[OUTDOOR + 1] = 3600 * 5.0, 3600.0
            return int(datetime(*day, at, tzinfo=timezone.utc).timestamp()), values

        stats = self.stats
        for year, heat in ((2027, 600.0), (2028, 300.0)):
            for month, days in ((1, 31), (2, 28)):
                stats.hours.update(hour((year, month, d), h, heat) for d in range(1, days + 1) for h in range(24))
        now = datetime(2028, 2, 29, 12, tzinfo=timezone.utc).timestamp()
        january, february = stats.years('UTC', now)
        self.assertEqual((january['now']['heat_per_day'], january['before']['heat_per_day']), (7200, 14400))
        self.assertEqual((february['month'], february['before']['outdoor']), (2, 5.0))
        part = stats.same_part('year', 'UTC', now)
        self.assertEqual(part['heat'], round((58 + 0.5) * 24 * 600))  # 1 January up to 28 February at noon
        self.assertEqual(stats.summary('last_year', 0.5, 'UTC', now)['heat'], 59 * 24 * 600)
        self.assertEqual([s['label'] for s in stats.summary('year', 0.5, 'UTC', now)['series']], ['2028-01', '2028-02'])
        new_year = datetime(2027, 1, 1, 0, 0, 5, tzinfo=timezone.utc).timestamp()
        self.assertEqual(stats.years('UTC', new_year), [{'month': 1, 'now': None, 'before': None}])

    def test_legacy_v1_upgrade(self):
        from custom_components.cosa_local.statistics import SIZE_V1

        for seconds in (0, 60):
            self.stats.observe(self.t + seconds, self.on)
        row = self.stats.hours[self.t][:SIZE_V1]
        old = {'version': 1, 'hours': {str(self.t): row, 'invalid': []}}
        restored = LocalStatistics(old, now=self.t + 120)
        self.assertEqual(restored.data()['version'], 2)
        self.assertEqual(list(restored.hours[self.t]), row + [0.0, 0.0])


def at(text, zone, fold=0):
    return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(zone), fold=fold).timestamp()


class RecordedDaysTests(unittest.TestCase):
    """A day recorded for one hour looked like a complete day without heating."""

    def summary(self, days, hours, now, zone='Europe/Istanbul', **dates):
        stats = LocalStatistics(now=now)
        tz = ZoneInfo(zone)
        for text, seconds in hours.items():
            row = [0.0] * SIZE
            row[0] = seconds
            stats.hours[int(datetime.fromisoformat(text).replace(tzinfo=tz).timestamp())] = row
        return stats.summary(days, 0.5, zone, now=now, **dates)

    def at(self, text, zone='Europe/Istanbul'):
        return datetime.fromisoformat(text).replace(tzinfo=ZoneInfo(zone)).timestamp()

    def test_partly_recorded_and_missing_days(self):
        hours = {'2026-12-10T08:00': 3600, '2026-12-10T09:00': 1800, '2026-12-12T00:00': 3600, '2026-12-11T05:00': 0}
        r = self.summary(7, hours, self.at('2026-12-12T06:30'))
        shown = {item['label']: (item['recorded_hours'], item['expected_hours']) for item in r['series']}
        self.assertEqual(shown, {'2026-12-10': (1.5, 24), '2026-12-11': (0, 24), '2026-12-12': (1, 6.5)})
        self.assertEqual(r['without_records'], ['2026-12-11'])  # nothing is missing before the first record
        self.assertEqual(r['first_record'], int(self.at('2026-12-10T08:00')))

    def test_hours_and_months(self):
        r = self.summary('yesterday', {'2026-12-11T00:00': 600, '2026-12-11T03:00': 3600}, self.at('2026-12-12T06:30'))
        self.assertEqual([item['expected_hours'] for item in r['series']], [1, 1])
        self.assertEqual(r['without_records'][:3], ['01:00', '02:00', '04:00'])
        r = self.summary(365, {'2026-10-05T00:00': 3600, '2026-12-01T03:00': 3600}, self.at('2026-12-12T00:00'))
        self.assertEqual([item['expected_hours'] for item in r['series']], [31 * 24, 11 * 24])
        self.assertEqual(r['without_records'], ['2026-11'])

    def test_the_day_the_clocks_change(self):
        zone = 'Europe/Berlin'
        r = self.summary(7, {'2026-10-25T10:00': 3600}, self.at('2026-10-27T00:00', zone), zone)
        self.assertEqual((r['series'][0]['expected_hours'], r['without_records']), (25, ['2026-10-26']))

    def test_nothing_recorded_at_all(self):
        r = self.summary(7, {}, self.at('2026-12-12T06:30'))
        self.assertEqual((r['series'], r['without_records'], r['first_record']), ([], [], None))

    def test_a_range_before_the_first_record(self):
        r = self.summary('yesterday', {'2026-12-12T03:00': 3600}, self.at('2026-12-12T06:30'))
        self.assertEqual((r['series'], r['without_records']), ([], []))


class SamePartTests(unittest.TestCase):
    """What the previous day or month had reached at the same local time."""

    def history(self, first, last, zone='Europe/Istanbul', heat=1800.0):
        stats = LocalStatistics(now=at(last, zone))
        hour = int(at(first, zone) // 3600) * 3600
        while hour < at(last, zone):
            row = [0.0] * SIZE
            row[0], row[1], row[4], row[5] = 3600.0, heat, 21.0 * 3600, 22.0 * 3600
            stats.hours[hour] = row
            hour += 3600
        return stats

    def part(self, stats, days, now, zone='Europe/Istanbul'):
        return stats.same_part(days, zone, at(now, zone))

    def test_yesterday_until_the_same_time(self):
        stats = self.history('2026-12-01', '2026-12-24')
        part = self.part(stats, 1, '2026-12-24T14:30')
        self.assertEqual(part, {'heat': round(14.5 * 1800), 'coverage': 1.0, 'room': 21.0, 'target': 22.0})

    def test_month_until_the_same_day_and_time(self):
        stats = self.history('2026-10-01', '2026-12-24')
        self.assertEqual(self.part(stats, 'month', '2026-12-24T12:00')['heat'], round(23.5 * 24 * 1800))

    def test_a_shorter_previous_month_has_no_equal_part(self):
        stats = self.history('2026-01-01', '2026-03-31')
        self.assertEqual(self.part(stats, 'month', '2026-02-28T12:00')['heat'], round(27.5 * 24 * 1800))
        self.assertEqual(self.part(stats, 'month', '2026-03-28T12:00')['heat'], round(27.5 * 24 * 1800))
        self.assertIsNone(self.part(stats, 'month', '2026-03-29T12:00'))
        self.assertIsNone(self.part(stats, 'month', '2026-03-31T23:00'))

    def test_the_turn_of_the_year(self):
        stats = self.history('2025-12-01', '2026-01-10')
        self.assertEqual(self.part(stats, 'month', '2026-01-03T00:00')['heat'], 48 * 1800)
        self.assertEqual(self.part(stats, 1, '2026-01-01T10:00')['heat'], 10 * 1800)

    def test_daylight_saving_keeps_the_local_time(self):
        stats = self.history('2026-02-01', '2026-10-30', 'Europe/Berlin')
        for now, hours in (
            ('2026-03-29T12:00', 12),  # today has 23 hours
            ('2026-03-30T12:00', 11),  # yesterday had: noon came after 11 hours
            ('2026-10-26T12:00', 13),
        ):  # yesterday had 25 hours
            with self.subTest(now=now):
                self.assertEqual(self.part(stats, 1, now, 'Europe/Berlin')['heat'], hours * 1800)
        # 02:30 did not exist yesterday; 03:30 is the same moment.
        self.assertEqual(self.part(stats, 1, '2026-03-30T02:30', 'Europe/Berlin')['heat'], round(2.5 * 1800))

    def test_too_little_data_is_no_comparison(self):
        self.assertIsNone(self.part(LocalStatistics(), 1, '2026-12-24T14:00'))
        stats = self.history('2026-12-23T08:00', '2026-12-24')  # nothing before 08:00
        self.assertIsNone(self.part(stats, 1, '2026-12-24T14:00'))  # 6 of 14 hours
        self.assertEqual(self.part(stats, 1, '2026-12-24T16:00')['coverage'], 0.5)
        stats = self.history('2026-12-01', '2026-12-24')
        self.assertIsNone(self.part(stats, 1, '2026-12-24T00:40'))  # less than an hour
        self.assertIsNotNone(self.part(stats, 1, '2026-12-24T01:00'))

    def test_a_complete_period_has_none(self):
        stats = self.history('2026-10-01', '2026-12-24')
        for days in ('yesterday', 'previous', 'custom', 7, 30, 365):
            with self.subTest(days=days):
                self.assertIsNone(self.part(stats, days, '2026-12-24T12:00'))
