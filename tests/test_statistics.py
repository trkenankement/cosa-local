"""Pure local statistics: no device, network or fabricated historical backfill."""
import unittest

from custom_components.cosa_local.statistics import LocalStatistics


class StatisticsTests(unittest.TestCase):
    def setUp(self):
        self.t = 1796601600  # fixed UTC timestamp at an hour boundary
        self.stats = LocalStatistics(now=self.t)
        self.on = (21.0, 22.0, True, 'manual', 'home', False)
        self.off = (22.0, 22.0, False, 'manual', 'home', False)

    def test_missing_and_disconnected_are_not_zero_filled(self):
        s = self.stats
        s.observe(self.t, self.on)
        s.observe(self.t+60, self.on)
        s.observe(self.t+61, None)
        s.observe(self.t+600, self.off)
        s.observe(self.t+660, self.off)
        r = s.summary(1, 0.5, 'UTC', now=self.t+660)
        self.assertEqual(r['valid'], 120)
        self.assertEqual(r['heat'], 60)
        self.assertEqual(r['ratio'], 0.5)
        self.assertEqual(r['comfort'], 0.5)
        self.assertEqual(r['mae'], 0.5)

    def test_empty_history_unknown(self):
        r = self.stats.summary(1, 0.5, 'UTC', now=self.t+3600)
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
        s.observe(self.t+100, self.on)
        s.observe(self.t+160, self.on)
        restored = LocalStatistics(s.data(), now=self.t+160)
        restored.observe(self.t+300, self.on)
        restored.observe(self.t+360, self.on)
        self.assertEqual(restored.summary(1, 0.5, 'UTC', now=self.t+360)['valid'], 120)

    def test_away_excluded_from_comfort(self):
        s = self.stats
        sample = (20.0, 17.0, False, 'manual', 'away', False)
        s.observe(self.t, sample)
        s.observe(self.t+60, sample)
        r = s.summary(1, 0.5, 'UTC', now=self.t+60)
        self.assertEqual(r['valid'], 60)
        self.assertIsNone(r['comfort'])
        self.assertEqual(r['heat'], 0)

    def test_clock_rewind_does_not_duplicate_or_drop_history(self):
        stats = self.stats
        for second in range(0, 3601, 60):
            stats.observe(self.t + second, self.on)
        for second in range(3000, 3601, 60):
            stats.observe(self.t + second, self.on)
        self.assertEqual(stats.summary(1, .5, 'UTC', self.t+3600)['heat'], 3600)
        saved = LocalStatistics(stats.data(), self.t+3600)
        self.assertEqual(saved.summary(1, .5, 'UTC', self.t+3600)['heat'], 3600)
        saved.observe(self.t+3600, self.on)
        saved.observe(self.t+3660, self.on)
        self.assertEqual(saved.summary(1, .5, 'UTC', self.t+3660)['heat'], 3660)

    def test_month_custom_dates_and_retention(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        zone = 'Europe/Istanbul'
        t = datetime(2026, 12, 1, tzinfo=ZoneInfo(zone)).timestamp()
        s = LocalStatistics(now=t-60)
        for at in (t-60, t, t+60):
            s.observe(at, self.on)
        for days in ('month', 'previous', 'yesterday'):
            self.assertEqual(s.summary(days, .5, zone, t+60)['heat'], 60)
        self.assertEqual(s.summary('custom', .5, zone, t+60, start='2026-11-30', end='2026-12-01')['heat'], 120)
        with self.assertRaises(ValueError):
            s.summary('custom', .5, zone, t+60, start='2026-12-02', end='2026-12-01')
        s.prune(t+86400*9, 7)
        self.assertEqual(s.hours, {})

    def test_restart_while_clock_behind_preserves_next_bucket(self):
        s = self.stats
        for delta in (3540, 3600, 3660):
            s.observe(self.t+delta, self.on)
        restored = LocalStatistics(s.data(), self.t+3500)
        restored.observe(self.t+3590, self.off)
        self.assertEqual(restored.summary(1, .5, 'UTC', self.t+3660)['heat'], 120)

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

    def test_legacy_v1_upgrade(self):
        from custom_components.cosa_local.statistics import SIZE_V1
        for seconds in (0, 60):
            self.stats.observe(self.t + seconds, self.on)
        row = self.stats.hours[self.t][:SIZE_V1]
        old = {'version': 1, 'hours': {str(self.t): row, 'invalid': []}}
        restored = LocalStatistics(old, now=self.t+120)
        self.assertEqual(restored.data()['version'], 2)
        self.assertEqual(restored.hours[self.t], row + [0., 0.])
