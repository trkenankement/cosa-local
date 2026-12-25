"""Efficiency and savings estimate: physics checked against published values."""

import unittest

from custom_components.cosa_local import efficiency as e, flow
from custom_components.cosa_local.statistics import LocalStatistics


class CombustionTests(unittest.TestCase):
    def test_dew_point_matches_literature(self):
        # Satyavada & Baldi 2016: ~54.4 C; stoichiometric ~59 C.
        self.assertAlmostEqual(e.dew_point(1.0), 59.1, delta=0.3)
        self.assertAlmostEqual(e.dew_point(1.3), 54.1, delta=0.3)

    def test_curve_close_to_bre_theoretical(self):
        # BRE STP09/B02: 97.3 % gross at 30 C return, 88.3 % at 60 C.
        self.assertAlmostEqual(e.boiler_efficiency(30)['hhv'] * 100, 97.3, delta=1.6)
        self.assertAlmostEqual(e.boiler_efficiency(60)['hhv'] * 100, 88.3, delta=1.0)
        self.assertEqual(e.boiler_efficiency(60)['condensed'], 0.0)

    def test_efficiency_falls_with_return(self):
        values = [e.boiler_efficiency(t)['hhv'] for t in range(20, 75, 5)]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_nesta_flow_reduction_order_of_magnitude(self):
        # Salford/Nesta 2022: flow 80 -> 50 C, return 55 -> 38.4, efficiency 83 -> 89 %.
        gain = e.boiler_efficiency(38.4)['hhv'] - e.boiler_efficiency(55)['hhv']
        self.assertTrue(0.04 <= gain <= 0.08, gain)


class ReturnWaterTests(unittest.TestCase):
    design = e.emitters(flow.DEFAULTS)

    def test_a_hot_boiler_gives_more_than_the_home_needs(self):
        # The spread follows what the radiators give at that flow, not the need of a mild day.
        self.assertAlmostEqual(e.return_temperature(60.0, 20.0, self.design), 45.0, delta=0.1)
        self.assertAlmostEqual(e.return_temperature(38, 22, self.design), 33.17, delta=0.02)

    def test_return_stays_in_physical_range(self):
        for emitter in flow.EMITTERS:
            for supply in range(20, 81):
                design = e.emitters({**flow.DEFAULTS, 'emitter': emitter})
                result = e.return_temperature(supply, 22, design)
                self.assertTrue(min(22, supply) <= result <= supply)

    def test_high_output_relative_to_small_design(self):
        design = e.emitters({**flow.DEFAULTS, 'design_flow': 35, 'design_return': 30})
        load = e.emitted_load(60, design)
        self.assertAlmostEqual(12.5 * load ** (1 / 1.3) + 2.5 * load, 60, places=5)

    def test_salford_return_water(self):
        # Salford/Nesta 2022: flow 80 C returns at 55 C, flow 50 C was measured to return at 38.4 C.
        measured = e.emitters({**flow.DEFAULTS, 'design_flow': 80.0, 'design_return': 55.0})
        self.assertAlmostEqual(e.return_temperature(50.0, 20.0, measured), 38.4, delta=1.2)

    def test_water_as_cold_as_the_room(self):
        self.assertAlmostEqual(e.return_temperature(20.0, 21.0, self.design), 20.0, delta=0.01)


class DemandTests(unittest.TestCase):
    def test_setpoint_saving_is_one_over_mean_difference(self):
        hours = [(21.0, 5.0, 3600)] * 10  # 16 K - 3 K gains = 13 K
        self.assertAlmostEqual(e.setpoint_saving(hours, 3.0), 1 / 13)

    def test_schedule_saving_uses_measured_room(self):
        hours = [(21.0, 5.0, 3600)] * 16 + [(18.0, 5.0, 3600)] * 8
        saved = e.schedule_saving(hours, 21.0, 3.0)
        self.assertAlmostEqual(saved, 8 * 3 / (24 * 13))

    def test_a_room_that_is_warm_by_itself_is_no_loss_of_the_schedule(self):
        warm = [(22.4, 10.0, 3600)] * 24
        self.assertEqual(e.schedule_saving(warm, 21.0, 3.0), 0.0)

    def test_signature_recovers_slope_and_gains(self):
        days = [(dt, 0.05 * (dt - 3.0)) for dt in range(5, 19)]
        fit = e.signature(days)
        self.assertAlmostEqual(fit['slope'], 0.05)
        self.assertAlmostEqual(fit['gains'], 3.0)
        self.assertAlmostEqual(fit['r2'], 1.0)

    def test_signature_refuses_flat_or_short_data(self):
        self.assertIsNone(e.signature([(10.0, 0.4)] * 10))
        self.assertIsNone(e.signature([(x, 0.03 * x) for x in range(5, 9)]))

    def test_cycling_loss_follows_orr_table(self):
        self.assertAlmostEqual(e.cycling_loss(60), 4.1)
        self.assertAlmostEqual(e.cycling_loss(90), 3.2)
        self.assertAlmostEqual(e.cycling_loss(360), 0.75)
        self.assertIsNone(e.cycling_loss(None))


class EstimateTests(unittest.TestCase):
    def rows(self, outdoor=5.0, hours=48, room=21.0):
        return [('2026-12-%02d' % (1 + h // 24), room, outdoor, 3600.0, 1800.0, 3600.0, 21.0) for h in range(hours)]

    def curve(self, room, out):
        return flow.calculate(flow.DEFAULTS, room, out)['flow']

    def test_needs_half_a_day_of_outdoor_history(self):
        self.assertFalse(e.estimate(self.rows(hours=10), flow.DEFAULTS, self.curve)['available'])

    def test_no_estimate_without_heating(self):
        rows = [(*r[:4], 0.0, *r[5:]) for r in self.rows()]
        self.assertEqual(e.estimate(rows, flow.DEFAULTS, self.curve)['reason'], 'no_heating')
        rows[0] = (*rows[0][:4], 0.02 * 48 * 3600, *rows[0][5:])
        self.assertTrue(e.estimate(rows, flow.DEFAULTS, self.curve)['available'])

    def test_days_without_heating_do_not_count_as_saved_heat(self):
        winter = self.rows()
        summer = [('2027-07-01', 26.0, 20.0, 3600.0, 0.0, 3600.0, 21.0)] * 24
        alone, year = (e.estimate(rows, flow.DEFAULTS, self.curve, 21.0) for rows in (winter, winter + summer))
        self.assertEqual(year, alone)

    def test_a_few_hours_give_a_preliminary_estimate(self):
        r = e.estimate(self.rows(hours=18), flow.DEFAULTS, self.curve, cycle=0)
        self.assertIsNone(r['cycling_loss'])
        self.assertTrue(r['available'])
        self.assertTrue(r['preliminary'])
        self.assertFalse(e.estimate(self.rows(hours=96), flow.DEFAULTS, self.curve)['preliminary'])

    def test_lower_flow_than_hand_value_saves_gas(self):
        r = e.estimate(self.rows(), flow.DEFAULTS, self.curve, comfort=21.0, current=70.0, cycle=300)
        self.assertTrue(r['available'])
        self.assertEqual(r['gains_source'], 'assumed')
        self.assertGreater(r['flow']['saving'], 0)
        self.assertGreater(r['flow']['efficiency_recommended'], r['flow']['efficiency_now'])
        self.assertEqual(r['schedule'], 0.0)
        self.assertAlmostEqual(r['per_kelvin'], round(100 / (16 - e.ASSUMED_GAINS), 1))
        self.assertAlmostEqual(r['cycling_loss'], 0.9)

    def test_without_hand_value_only_reports_recommended_efficiency(self):
        r = e.estimate(self.rows(), flow.DEFAULTS, self.curve)
        self.assertEqual(set(r['flow']), {'efficiency_recommended'})
        self.assertIsNone(r['schedule'])


class RecommendationTests(unittest.TestCase):
    """Statistics compare with what the device tab recommends, nothing else."""

    def saving(self, current, report, **options):
        rows = [('2026-12-%02d' % (1 + h // 24), 21.0, 12.0 - h % 24, 3600.0, 1800.0, 3600.0, 21.0) for h in range(72)]
        return e.for_boiler(rows, options, report, current, comfort=21.0)['flow']

    def test_nothing_to_gain_on_the_recommended_value(self):
        self.assertEqual(self.saving(55.0, {'manual': 55, 'trim': 0.0})['saving'], 0.0)

    def test_saving_belongs_to_the_one_recommended_value(self):
        result = self.saving(65.0, {'manual': 50, 'trim': 0.0})
        self.assertGreater(result['saving'], 0)
        self.assertEqual((result['basis'], result['recommended']), ('fixed', 50))
        self.assertLess(self.saving(45.0, {'manual': 50, 'trim': 0.0})['saving'], 0)

    def test_no_recommendation_no_saving(self):
        self.assertNotIn('saving', self.saving(55.0, None))

    def test_a_boiler_entity_follows_the_curve(self):
        result = self.saving(None, {'flow': 48.0, 'trim': 0.0}, flow_output_entity='number.boiler')
        self.assertEqual(result['basis'], 'curve')
        self.assertNotIn('saving', result)


class StatisticsOutdoorTests(unittest.TestCase):
    def test_outdoor_recorded_and_version_one_upgraded(self):
        t = 1796601600
        s = LocalStatistics(now=t)
        sample = (21.0, 22.0, True, 'manual', 'home', False)
        s.observe(t, sample, 4.0)
        s.observe(t + 60, sample, 4.0)
        rows = s.hourly(1, 'UTC', now=t + 120)
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0][2], 4.0)
        self.assertEqual(s.data()['version'], 2)
        old = {'version': 1, 'hours': {str(t): [60.0, 60.0] + [0.0] * 19}}
        restored = LocalStatistics(old, now=t + 120)
        self.assertEqual(len(restored.hours[t]), len(s.hours[t]))
        self.assertEqual(restored.hourly(1, 'UTC', now=t + 120), [])  # no outdoor before v2

    def test_unknown_outdoor_keeps_indoor_sample(self):
        t = 1796601600
        s = LocalStatistics(now=t)
        sample = (21.0, 22.0, True, 'manual', 'home', False)
        s.observe(t, sample, float('nan'))
        s.observe(t + 60, sample, None)
        self.assertEqual(s.hours[t][0], 60)
        self.assertEqual(s.hourly(1, 'UTC', now=t + 120), [])


class NothingToSayTests(unittest.TestCase):
    """Too little to go by gives no number instead of a wrong one."""

    design = e.emitters(flow.DEFAULTS)

    def test_signature_needs_a_spread_and_a_rising_line(self):
        self.assertIsNone(e.signature([(15 + i / 100, 0.3) for i in range(10)]))  # the same weather every day
        self.assertIsNone(e.signature([(5 + 3 * i, 0.9 - i / 20) for i in range(10)]))  # colder, yet less heat
        found = e.signature([(5 + 3 * i, 0.03 * (5 + 3 * i - 2)) for i in range(9)])
        self.assertAlmostEqual(found['slope'], 0.03)
        self.assertAlmostEqual(found['gains'], 2.0)

    def test_no_saving_where_nothing_was_heated(self):
        warm = [(22.0, 25.0, 3600)] * 5
        self.assertIsNone(e.setpoint_saving(warm, 3.0))
        self.assertIsNone(e.schedule_saving(warm, 22.0, 3.0))
        self.assertIsNone(e.flow_saving(warm, lambda _r, _o: 45, 60, self.design, 15, 3.0))
        self.assertIsNone(e.flow_saving([(21.0, 5.0, 3600)], lambda _r, _o: 45, None, self.design, 15, 3.0))

    def test_warm_hours_do_not_dilute_the_flow_saving(self):
        cold = [(21.0, 2.0, 3600)] * 4
        alone, mixed = (
            e.flow_saving(hours, lambda _r, _o: 45, 65, self.design, 15, 3.0)
            for hours in (cold, cold + [(24.0, 26.0, 3600)] * 9)
        )
        self.assertEqual(alone, mixed)
        self.assertGreater(alone['saving'], 0)

    def test_cycling_loss_follows_the_published_table(self):
        self.assertIsNone(e.cycling_loss(None))
        self.assertIsNone(e.cycling_loss(0))
        self.assertEqual(e.cycling_loss(5), 11.8)
        self.assertAlmostEqual(e.cycling_loss(45), (6.8 + 4.1) / 2)
        self.assertEqual(e.cycling_loss(180), 1.5)
        self.assertAlmostEqual(e.cycling_loss(360), 0.75)


if __name__ == '__main__':
    unittest.main()
