"""Flow temperature curves, limits and self-trim."""

import math
import unittest

from custom_components.cosa_local import flow


def cfg(**changes):
    return {**flow.DEFAULTS, **changes}


class CurveTests(unittest.TestCase):
    def test_radiator_law_hits_design_point(self):
        self.assertAlmostEqual(flow.curve(cfg(), 20, -3), 60.0)
        self.assertAlmostEqual(flow.curve(cfg(), 20, 20), 20.0)

    def test_every_method_rises_as_it_gets_colder(self):
        for method in flow.METHODS:
            values = [flow.curve(cfg(method=method), 21, t) for t in (15, 5, -5, -15)]
            self.assertEqual(values, sorted(values), method)

    def test_viessmann_reference_value(self):
        self.assertAlmostEqual(flow.curve(cfg(method='viessmann'), 20, -10), 63.17, places=1)

    def test_room_correction_and_limits(self):
        cold = flow.calculate(cfg(), 21, 5, room=19)
        warm = flow.calculate(cfg(), 21, 5, room=23)
        self.assertEqual((cold['room_correction'], warm['room_correction']), (4.0, -4.0))
        self.assertEqual(flow.calculate(cfg(), 30, -25, room=10)['flow'], 65.0)
        self.assertEqual(flow.calculate(cfg(emitter='underfloor'), 30, -25, room=10)['flow'], 45.0)

    def test_limited_flow_and_flue_approach(self):
        limited = flow.calculate(cfg(design_flow=80, design_return=30, max_flow=45), 22, -3)
        self.assertTrue(22 <= limited['return_estimate'] <= 45)
        self.assertFalse(flow.calculate(cfg(design_flow=67, design_return=52, max_flow=70), 20, -3)['condensing'])

    def test_condensing_follows_return_estimate(self):
        self.assertTrue(flow.calculate(cfg(), 21, 8)['condensing'])
        self.assertFalse(flow.calculate(cfg(design_flow=80, design_return=70), 21, -3)['condensing'])


def run(trim, hours, room, heating, modulation=None, target=21.0, start=0, limit=None):
    changed = False
    for second in range(start, start + int(hours * 3600) + 60, 60):
        changed |= trim.observe(second, target, room, heating(second), modulation, limit)
    return changed


class TrimTests(unittest.TestCase):
    def test_uneven_samples_represent_elapsed_time(self):
        trim, bound = flow.Trim(), flow.BoundTrim()
        bound.observe(0, 20, 20, True, 45, 45)
        for t in [*range(0, 14400, 300), *range(14400, 21601, 60)]:
            trim.observe(t, 20, 20, t < 14400)
            bound.observe(t + 10800, 20, 20, t < 14400, 45, 45)
        self.assertEqual((trim.value, bound.value), (0, 0))

    def test_gap_does_not_end_warmup(self):
        bound = flow.BoundTrim()
        for t in [0, *range(360, 22001, 60)]:
            bound.observe(t, 22, 20, True, 45, 45)
        self.assertEqual(bound.value, 0)

    def test_raises_when_demand_is_constant_and_room_stays_cold(self):
        trim = flow.Trim()
        self.assertTrue(run(trim, 6, 20.0, lambda s: True))
        self.assertEqual(trim.value, 2.0)

    def test_lowers_when_comfortable_with_little_demand(self):
        trim = flow.Trim()
        self.assertTrue(run(trim, 6, 21.0, lambda s: s % 600 < 180))
        self.assertEqual(trim.value, -2.0)

    def test_saturated_boiler_is_not_raised(self):
        trim = flow.Trim()
        self.assertFalse(run(trim, 6, 20.0, lambda s: True, modulation=95))

    def test_free_heat_lowers_mild_weather_most(self):
        cfg = dict(flow.DEFAULTS, max_flow=90)
        warm = dict(cfg, gains=3.0)
        mild = flow.curve(cfg, 21.0, 12.0) - flow.curve(warm, 21.0, 12.0)
        cold = flow.curve(cfg, 21.0, -3.0) - flow.curve(warm, 21.0, -3.0)
        self.assertGreater(mild, cold)
        self.assertAlmostEqual(flow.curve(warm, 20.0, -3.0), 60.0, places=1)  # design point unchanged
        self.assertEqual(flow.load_ratio(21.0, 18.5, -3.0, 3.0), 0.0)  # heating limit

    def test_colder_than_design_keeps_rising(self):
        cfg = dict(flow.DEFAULTS)
        self.assertGreater(flow.curve(cfg, 21.0, -10.0), flow.curve(cfg, 21.0, -6.0))

    def test_no_windup_on_flow_limits(self):
        trim = flow.Trim()
        self.assertFalse(run(trim, 6, 20.0, lambda s: True, limit='high'))
        self.assertFalse(run(trim, 6, 21.0, lambda s: s % 600 < 180, start=30000, limit='low'))
        self.assertEqual(trim.value, 0.0)

    def test_report_names_the_limit_hit(self):
        cfg = dict(flow.DEFAULTS)
        self.assertEqual(flow.calculate(cfg, 21.0, -15.0)['limit'], 'high')
        self.assertEqual(flow.calculate(cfg, 21.0, 20.0)['limit'], 'low')
        self.assertIsNone(flow.calculate(cfg, 21.0, 5.0)['limit'])

    def test_gap_or_target_change_restarts_window(self):
        trim = flow.Trim()
        run(trim, 4, 20.0, lambda s: True)
        self.assertFalse(run(trim, 4, 20.0, lambda s: True, start=20000))

    def test_stored_value_is_bounded(self):
        self.assertEqual(flow.Trim(99).value, 10.0)
        self.assertEqual(flow.Trim('x').value, 0.0)


class OutdoorTests(unittest.TestCase):
    def test_average_moves_slowly_and_restarts_after_a_gap(self):
        average = flow.OutdoorAverage()
        average.update(0, 10)
        self.assertGreater(average.update(60, 0), 9.9)
        self.assertEqual(average.update(60 + 4 * 3600, 0), 0)


class HandSetTests(unittest.TestCase):
    """Relay boiler with the water temperature set by hand (BoundTrim)."""

    def window(self, bt, applied, curve_value, room, heating, start=0.0, target=22.0):
        changed = False
        # A fresh BoundTrim (HA just started) first skips a warm-up.
        span = bt.WINDOW + (bt.WARMUP if bt.key is None else 0)
        for i in range(0, int(span) + 61, 60):
            changed = bt.observe(start + i, target, room, heating(i), applied, curve_value) or changed
        return changed

    def test_cold_room_with_hand_value_below_curve_teaches_nothing(self):
        bt = flow.BoundTrim()
        self.window(bt, applied=40, curve_value=50, room=21.4, heating=lambda i: True)
        self.assertEqual(bt.value, 0.0)  # A < curve: says nothing about the curve
        self.assertLess(bt.low, 0)

    def test_insufficient_water_above_curve_raises_by_one_per_window(self):
        bt = flow.BoundTrim()
        self.window(bt, applied=48, curve_value=44, room=21.5, heating=lambda i: True)
        self.assertEqual(bt.value, 1.0)
        self.window(bt, applied=48, curve_value=44, room=21.5, heating=lambda i: True, start=30000)
        self.assertEqual(bt.value, 2.0)

    def test_low_demand_lowers_towards_bound(self):
        bt = flow.BoundTrim()
        self.window(bt, applied=40, curve_value=45, room=22.0, heating=lambda i: i % 600 < 180)
        self.assertEqual(bt.value, -1.0)
        self.assertAlmostEqual(bt.high, -6.0 + bt.DRIFT)

    def test_first_window_after_restart_skips_warm_up(self):
        bt = flow.BoundTrim()
        for i in range(0, 6 * 3600 + 61, 60):
            bt.observe(i, 22.0, 21.5, True, 48, 44)
        self.assertEqual(bt.value, 0.0)  # recovery after a restart is not evidence

    def test_warm_up_after_higher_target_is_skipped(self):
        bt = flow.BoundTrim()
        bt.observe(0, 19.0, 19.0, False, 45, 40)
        self.window(bt, applied=45, curve_value=40, room=20.0, heating=lambda i: True, start=60)
        self.assertEqual(bt.value, 0.0)  # still inside warm-up + window

    def test_contradicting_bounds_reset(self):
        bt = flow.BoundTrim({'value': 0.0, 'low': 3.0, 'high': 5.0})
        self.window(bt, applied=40, curve_value=45, room=22.0, heating=lambda i: False)
        self.assertEqual((bt.low, bt.high), (-math.inf, math.inf))

    def test_bounds_survive_storage(self):
        bt = flow.BoundTrim({'value': 2.5, 'low': None, 'high': 4.0})
        self.assertEqual(bt.to_json(), {'value': 2.5, 'low': None, 'high': 4.0})
        self.assertEqual(flow.BoundTrim({'value': float('nan')}).value, 0.0)

    def test_manual_setting_has_no_room_correction_and_respects_limits(self):
        cfg = flow.settings({})
        self.assertAlmostEqual(flow.manual_setting(cfg, 22, 5), flow.curve(cfg, 22, 5))
        self.assertEqual(flow.manual_setting(cfg, 22, 30), cfg['min_flow'])
        self.assertEqual(flow.manual_setting(cfg, 22, -30), cfg['max_flow'])

    def test_steady_integer_hysteresis(self):
        s = flow.Steady()
        self.assertEqual(s.update(44.6), 45)
        self.assertEqual(s.update(45.6), 45)  # within 0.75 K: no flicker
        self.assertEqual(s.update(45.8), 46)

    def test_nan_inputs(self):
        cfg = flow.settings({})
        self.assertEqual(flow.calculate(cfg, 22, 5, float('nan'))['room_correction'], 0.0)
        with self.assertRaises(ValueError):
            flow.calculate(cfg, 22, float('nan'))


class ClockSetBackTests(unittest.TestCase):
    def test_a_clock_set_back_waits_one_warm_up_at_most(self):
        bound = flow.BoundTrim()
        bound.observe(8 * 86400.0, 21, 20, True, 50, 50)
        learned = next(m for m in range(2000) if bound.observe(m * 60.0, 21, 20, True, 50, 50))
        self.assertEqual(learned, 9 * 60)
