"""Gas periods, units and the home's heat report, checked against homes whose answer is known."""

from datetime import date, datetime, timedelta, timezone
import math
import unittest

from custom_components.cosa_local import demo, gas, home_report as hr
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.statistics import MAX_GAP, OUTDOOR, SIZE, LocalStatistics

UTC = timezone.utc
START = datetime(2026, 11, 1, tzinfo=UTC)


def row(room, outdoor, heat=0.0, seconds=3600.0):
    values = [0.0] * SIZE
    values[0], values[1], values[4], values[5] = seconds, heat, room * seconds, room * seconds
    values[OUTDOOR], values[OUTDOOR + 1] = outdoor * seconds, seconds
    return values


def recorded(days, outdoor, heat, start=START, room=21.0):
    """Statistics with the same weather and heating for whole days."""
    stats = LocalStatistics(now=start.timestamp())
    for hour in range(days * 24):
        day = hour // 24
        value = outdoor(day) if callable(outdoor) else outdoor
        burning = heat(day) if callable(heat) else heat
        stats.hours[int(start.timestamp()) + hour * 3600] = row(room, value, burning)
    return stats


class GasPeriodTests(unittest.TestCase):
    today = date(2026, 12, 25)

    def periods(self, days, volume=True, costs=None, dates='auto', factor=10.0):
        return gas.periods(days, costs or {}, volume, factor, self.today, dates)

    def test_a_bill_covers_the_time_since_the_one_before(self):
        bills = {date(2026, 10, 14): 40.0, date(2026, 11, 15): 80.0, date(2026, 12, 14): 120.0}
        found = self.periods(bills, costs={date(2026, 12, 16): 1700.0})
        self.assertEqual([(x.first, x.end) for x in found][1:], [
            (date(2026, 10, 14), date(2026, 11, 15)), (date(2026, 11, 15), date(2026, 12, 14)),
        ])  # fmt: skip
        self.assertEqual(found[-1].cost, 1700.0)  # entered two days later than the gas
        self.assertIsNone(found[0].cost)

    def test_m3_and_kwh_give_the_same_periods(self):
        in_m3 = self.periods({date(2026, 11, 15): 80.0, date(2026, 12, 14): 120.0})
        in_kwh = self.periods({date(2026, 11, 15): 800.0, date(2026, 12, 14): 1200.0}, volume=False)
        self.assertEqual(in_m3, in_kwh)
        self.assertEqual((in_kwh[-1].m3, in_kwh[-1].kwh), (120.0, 1200.0))

    def test_entries_on_the_first_mean_that_month(self):
        found = self.periods({date(2026, m, 1): 50.0 for m in (10, 11, 12)})
        self.assertEqual(
            [(x.first, x.end) for x in found],
            [
                (date(2026, 10, 1), date(2026, 11, 1)),
                (date(2026, 11, 1), date(2026, 12, 1)),
            ],
        )  # fmt: skip  (December is not over)

    def test_date_can_be_the_start(self):
        found = self.periods({date(2026, 10, 14): 40.0, date(2026, 11, 15): 80.0}, dates='start')
        self.assertEqual((found[-1].first, found[-1].end), (date(2026, 11, 15), date(2026, 12, 15)))

    def test_a_missing_bill_does_not_stretch_the_next(self):
        found = self.periods({date(2026, 3, 14): 90.0, date(2026, 11, 15): 80.0})
        self.assertEqual(found[-1].first, date(2026, 10, 15))

    def test_a_meter_gives_calendar_months(self):
        daily = {date(2026, 11, 10) + timedelta(days=i): 2.0 for i in range(45)}
        found = self.periods(daily, costs={day: 28.0 for day in daily})
        self.assertEqual([(x.first, x.end, x.m3) for x in found], [
            (date(2026, 11, 10), date(2026, 12, 1), 42.0), (date(2026, 12, 1), date(2026, 12, 25), 48.0),
        ])  # fmt: skip
        self.assertEqual(found[0].cost, 21 * 28.0)

    def test_partial_meter_day_excluded_from_both_totals(self):
        daily = {self.today - timedelta(days=i): 10 for i in range(35)}
        period = self.periods(daily, volume=False, costs=daily)[-1]
        self.assertEqual((period.kwh, period.cost), (10 * period.days, 10 * period.days))

    def test_nothing_entered(self):
        self.assertEqual(self.periods({}), [])
        self.assertEqual(self.periods({date(2026, 12, 1): 0.0, date(2026, 12, 2): -5.0}), [])


class CoolingTests(unittest.TestCase):
    def test_time_constant_of_a_known_home(self):
        hours, room, at = {}, 21.0, int(START.timestamp())
        for hour in range(30):
            after = room - (room - hr.ASSUMED_GAINS - 5.0) / 40.0
            hours[at + hour * 3600] = row((room + after) / 2, 5.0)
            room = after
        result = hr.cooling(hours, at + 31 * 3600)
        self.assertTrue(result['available'])
        self.assertAlmostEqual(result['time_constant'], 40.0, delta=0.6)

    def test_heated_or_half_recorded_hours_do_not_count(self):
        at = int(START.timestamp())
        heated = {at + i * 3600: row(21 - i / 10, 5.0, heat=60.0 if i % 3 == 0 else 0.0) for i in range(60)}
        gaps = {at + i * 3600: row(21 - i / 10, 5.0, seconds=1800.0) for i in range(60)}
        sparse = {
            at + i * 3600: row(22 - i % 4, 5.0, seconds=1 if i % 4 == 0 else 3600) for i in range(60) if i % 4 != 3
        }
        unknown = {at + i * 3600: row(21 - i / 10, 5.0) for i in range(60)}
        for values in unknown.values():
            values[OUTDOOR + 1] = 600.0  # outdoor temperature known for ten minutes
        for hours in (heated, gaps, sparse, unknown):
            self.assertEqual(hr.cooling(hours, at + 61 * 3600), {'available': False, 'missing': hr.COOLING_HOURS})

    def test_a_room_that_stays_warm_has_no_time_constant(self):
        at = int(START.timestamp())
        steady = {at + i * 3600: row(21.0, 5.0) for i in range(60)}
        self.assertEqual(hr.cooling(steady, at + 61 * 3600), {'available': False, 'missing': 0})


class WarmingTests(unittest.TestCase):
    def test_a_warm_up_is_timed_to_the_target(self):
        t = START.timestamp()
        stats = LocalStatistics(now=t)
        for minute in range(121):
            room = round(17 + 5 * minute / 120, 1)
            stats.observe(t + minute * 60, (room, 22.0, True, 'schedule', 'home', False), 5.0)
        self.assertEqual(len(stats.warmups), 1)
        start, seconds, first, last, target, outdoor = stats.warmups[0]
        self.assertEqual((start, first, last, target, outdoor), (t, 17.0, 21.8, 22.0, 5.0))
        self.assertAlmostEqual(seconds, 115 * 60, delta=120)
        restored = LocalStatistics(stats.data(), t + 7200)
        self.assertEqual(restored.warmups, stats.warmups)

    def test_interrupted_warm_ups_are_not_timed(self):
        t = START.timestamp()
        for broken in ('gap', 'window', 'target', 'ventilation'):
            stats = LocalStatistics(now=t)
            at = t
            for minute in range(121):
                room = round(17 + 5 * minute / 120, 1)
                late = minute >= 100  # less than 1 C is left: no new timing starts
                at += 60 + (MAX_GAP if broken == 'gap' and minute == 100 else 0)
                mode = 'ventilation' if broken == 'ventilation' and minute == 100 else 'schedule'
                target = 21.9 if broken == 'target' and late else 22.0
                stats.observe(at, (room, target, True, mode, 'home', broken == 'window' and minute == 100), 5.0)
            with self.subTest(broken):
                self.assertEqual(stats.warmups, [])

    def test_damaged_rows_are_left_out(self):
        t = START.timestamp()
        good = [t - 3600, 1800, 19.0, 21.0, 21.2, None]
        rows = [good, [t], None, [t, 'x', 1, 2, 3, 4], [t, 1800, 21.0, 19.0, 21.0, 5.0], [t, 1800, 19, 21, 21, 999]]
        self.assertEqual(LocalStatistics({'version': 2, 'hours': {}, 'warmups': rows}, t).warmups, [good])
        self.assertEqual(LocalStatistics({'version': 2, 'hours': {}, 'warmups': 'x'}, t).warmups, [])

    def test_colder_days_take_longer(self):
        now = START.timestamp()
        rows = [[now - i * 86400, 3600 * 2 * (1 - 0.03 * (out - 5)), 20.0, 22.0, 22.2, out]
                for i, out in enumerate((0, 2, 4, 6, 8, 10, 1, 9))]  # fmt: skip
        cold, mild = (hr.warm_up_seconds(rows, now, 2.0, out) for out in (0.0, 10.0))
        self.assertAlmostEqual(cold, 7200 * 1.15, delta=5)
        self.assertAlmostEqual(mild, 7200 * 0.85, delta=5)
        self.assertIsNone(hr.warm_up_seconds(rows[:2], now, 2.0, 5.0))
        inside = [[*values[:5], None] for values in rows]  # no outdoor source: the usual time
        self.assertAlmostEqual(hr.warm_up_seconds(inside, now, 2.0, 0.0), 7200, delta=300)

    def test_forecast_of_the_next_rise(self):
        now = datetime(2026, 11, 2, 12, 5, tzinfo=UTC)  # Monday
        profiles = {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}
        stats = LocalStatistics(now=now.timestamp())
        stats.warmups = [[now.timestamp() - i * 86400, 3600.0, 20.0, 22.0, 22.0, 5.0] for i in range(1, 4)]
        found = hr.forecast(stats, demo.PROGRAM, profiles, 18.0, 5.0, now)
        self.assertEqual(datetime.fromtimestamp(found['start'], UTC), datetime(2026, 11, 2, 17, tzinfo=UTC))
        self.assertEqual((found['room'], found['target']), (18.0, 22.0))
        self.assertAlmostEqual(found['warm'] - found['start'], 2 * 3600)
        brief = p.WeeklyProgram(('4' * 50 + '2' + '4' * 45,) * 7)
        self.assertIsNone(hr.forecast(stats, brief, profiles, 18.0, 5.0, now))
        always = p.WeeklyProgram(('2' * 96,) * 7)
        self.assertIsNone(hr.forecast(stats, always, profiles, 18.0, 5.0, now))
        stats.warmups = stats.warmups[:2]
        self.assertIsNone(hr.forecast(stats, demo.PROGRAM, profiles, 18.0, 5.0, now))


class WeatherTests(unittest.TestCase):
    """Gas = 1 kWh a day for each K below 18.2 C (room 21 - gains 2.8) + 5 kWh hot water."""

    def home(self, first, second, change=1.0):
        need = [18.2 - first, (18.2 - second) * change]
        stats = recorded(60, lambda day: first if day < 30 else second, lambda day: 100 * need[day >= 30])
        begin = START.date()
        summer = gas.Period(date(2026, 7, 1), date(2026, 8, 1), 15.5, 155.0, None)
        bills = [summer] + [
            gas.Period(begin + timedelta(days=30 * i), begin + timedelta(days=30 * (i + 1)), kwh / 10, kwh, kwh * 1.5)
            for i, kwh in enumerate(30 * (n + 5) for n in need)
        ]
        return stats, bills

    def report(self, stats, bills=()):
        return hr.report(stats, 'UTC', (START + timedelta(days=60)).timestamp(), bills)

    def test_loss_and_hot_water_of_a_known_home(self):
        result = self.report(*self.home(8.2, 3.2))
        self.assertEqual(result['hot_water'], {'kwh_per_day': 5.0, 'source': 'summer'})
        self.assertAlmostEqual(result['loss']['kwh'], 1.0)
        self.assertEqual(result['loss']['periods'], 2)

    def test_unknown_baseload_cannot_be_assumed_zero(self):
        stats, bills = self.home(8.2, -1.8)
        report = self.report(stats, bills[1:])
        self.assertAlmostEqual(report['comparison']['total'], 10 / 15)
        self.assertNotIn('own', report['comparison'])
        self.assertFalse(report['loss']['available'])

    def test_colder_weather_is_not_blamed_on_the_owner(self):
        found = self.report(*self.home(8.2, 3.2))['comparison']
        self.assertAlmostEqual(found['total'], 5 / 15)
        self.assertAlmostEqual(found['weather'], 5 / 15)
        self.assertAlmostEqual(found['own'], 0.0)

    def test_saving_shows_in_spite_of_the_cold(self):
        found = self.report(*self.home(8.2, 3.2, change=0.8))['comparison']  # 15 -> 17 kWh, not 20
        self.assertAlmostEqual(found['total'], 2 / 15)
        self.assertAlmostEqual(found['own'], -3 / 15)
        self.assertAlmostEqual(found['money'], -3 * 30 * 1.5)

    def test_bills_without_records_only_show_the_use(self):
        _stats, bills = self.home(8.2, 3.2)
        result = self.report(LocalStatistics(now=START.timestamp()), bills)
        self.assertAlmostEqual(result['comparison']['total'], 1 / 3)
        self.assertNotIn('own', result['comparison'])
        self.assertFalse(result['loss']['available'])
        self.assertIsNone(result['periods'][-1]['outdoor'])

    def test_without_gas_the_heating_time_is_compared(self):
        stats, _bills = self.home(8.2, 3.2, change=0.8)
        found = self.report(stats)['comparison']  # November against 1-30 December
        self.assertEqual((found['kind'], found['first'][0], found['second'][0]), ('time', '2026-11-01', '2026-12-01'))
        self.assertAlmostEqual(found['own'], -0.3, delta=0.001)

    def test_the_same_period_a_year_ago_comes_first(self):
        spans = [(date(2025, 11, 14), date(2025, 12, 14)), (date(2026, 10, 14), date(2026, 11, 14)),
                 (date(2026, 11, 14), date(2026, 12, 14))]  # fmt: skip
        self.assertEqual(hr._partner(spans, lambda _i: True, 2), 0)
        self.assertEqual(hr._partner(spans, lambda i: i == 1, 2), 1)
        self.assertIsNone(hr._partner(spans, lambda _i: False, 2))

    def test_a_year_ago_is_still_known(self):
        stats = recorded(430, lambda day: 8.0 if day % 365 < 90 else 20.0, lambda day: 900.0 if day % 365 < 90 else 0.0)
        now = START + timedelta(days=430)
        stats.prune(now.timestamp(), math.inf)
        bills = [gas.Period(date(y, m, 1), date(y, m + 1, 1), 60.0, 600.0, None) for y, m in ((2026, 11), (2027, 11))]
        summer = gas.Period(date(2027, 7, 1), date(2027, 8, 1), 9.3, 93.0, None)
        found = hr.report(stats, 'UTC', now.timestamp(), [bills[0], summer, bills[1]])['comparison']
        self.assertEqual(found['first'], ['2026-11-01', '2026-11-30'])
        self.assertAlmostEqual(found['weather'], 0.0)

    def test_records_of_years_ago_do_not_change_the_report(self):
        stats = recorded(430, lambda day: 8.0, lambda day: 900.0)
        now = (START + timedelta(days=430)).timestamp()
        before = hr.report(stats, 'UTC', now)
        old = next(iter(stats.hours.values()))
        stats.hours.update(
            {int(now // 3600) * 3600 - (600 * 24 + h) * 3600: [x * 0.5 for x in old] for h in range(2000)}
        )
        self.assertEqual(hr.report(stats, 'UTC', now), before)

    def without_summer(self, kwh_per_day):
        """Four recorded months, each colder than the one before, and their bills."""
        outdoor = (8.2, 5.2, 2.2, -0.8)  # 10, 13, 16 and 19 K below 18.2 C
        stats = recorded(120, lambda day: outdoor[day // 30], 900.0)
        first = START.date()
        bills = [
            gas.Period(first + timedelta(days=30 * i), first + timedelta(days=30 * (i + 1)), kwh * 3, kwh * 30, None)
            for i, kwh in enumerate(kwh_per_day)
        ]
        return hr.report(stats, 'UTC', (START + timedelta(days=120)).timestamp(), bills)

    def test_hot_water_without_a_summer_bill(self):
        result = self.without_summer([15, 18, 21, 24])
        self.assertEqual(result['hot_water']['source'], 'fit')
        self.assertAlmostEqual(result['hot_water']['kwh_per_day'], 5.0)
        self.assertAlmostEqual(result['loss']['kwh'], 1.0)
        # Less gas in the cold, or less than nothing without it: no line that means something.
        for bills in ([24, 21, 18, 15], [5, 10, 15, 20]):
            with self.subTest(bills=bills):
                self.assertEqual(self.without_summer(bills)['hot_water'], {'kwh_per_day': None, 'source': None})

    def test_equal_weather_tells_nothing_about_hot_water(self):
        stats = recorded(120, 5.0, 900.0)
        first = START.date()
        bills = [
            gas.Period(first + timedelta(days=30 * i), first + timedelta(days=30 * (i + 1)), 54.0, 540.0, None)
            for i in range(4)
        ]
        result = hr.report(stats, 'UTC', (START + timedelta(days=120)).timestamp(), bills)
        self.assertEqual(result['hot_water'], {'kwh_per_day': None, 'source': None})
        self.assertAlmostEqual(result['comparison']['total'], 0.0)

    def test_one_bill_has_nothing_to_be_compared_with(self):
        stats, bills = self.home(8.2, 3.2)
        self.assertIsNone(self.report(stats, bills[-1:])['comparison'])

    def test_unknown_time_zone_counts_as_utc(self):
        stats, bills = self.home(8.2, 3.2)
        now = (START + timedelta(days=60)).timestamp()
        self.assertEqual(hr.report(stats, 'Nowhere/Town', now, bills), self.report(stats, bills))

    def test_a_warm_summer_does_not_change_what_the_cold_costs(self):
        def loss(days):
            stats = recorded(days, lambda day: 8.0 if day < 60 else 20.0, lambda day: 900.0 if day < 60 else 0.0)
            for hour, values in stats.hours.items():
                if hour >= START.timestamp() + 60 * 86400:
                    stats.hours[hour] = row(26.0, 20.0)
            return hr._daily(stats, UTC, 2.8, stats.through or max(stats.hours))

        (winter, room), (year, room_after) = loss(60), loss(200)
        self.assertEqual((room, winter[date(2026, 11, 5)]), (room_after, year[date(2026, 11, 5)]))
        self.assertEqual(max(day[4] for key, day in year.items() if key.year == 2027), 0.0)

    def test_a_new_home_says_what_is_missing(self):
        result = self.report(LocalStatistics(now=START.timestamp()))
        self.assertEqual(result['comparison'], {'kind': 'none', 'missing_days': 7})
        self.assertEqual(result['warming'], {'available': False, 'missing': 3})
        self.assertEqual(result['cooling'], {'available': False, 'missing': 12})
        self.assertEqual(hr.report(recorded(3, 5.0, 900.0), 'UTC', START.timestamp() + 3 * 86400)['comparison'],
                         {'kind': 'none', 'missing_days': 4})  # fmt: skip


if __name__ == '__main__':
    unittest.main()
