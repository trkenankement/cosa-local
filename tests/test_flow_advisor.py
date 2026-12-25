"""FlowAdvisor: trim use and learning follow the boiler entity (HA stubbed)."""

import asyncio
import sys
import types
import unittest
from types import SimpleNamespace
from unittest import mock


def _stub_homeassistant():
    try:  # use the real package where it is installed (Linux CI)
        import homeassistant.const  # noqa: F401

        return
    except ImportError:
        pass
    mods = {
        name: types.ModuleType(name)
        for name in (
            'homeassistant',
            'homeassistant.const',
            'homeassistant.helpers',
            'homeassistant.helpers.storage',
            'homeassistant.helpers.entity_registry',
            'homeassistant.helpers.issue_registry',
            'homeassistant.util',
            'homeassistant.util.unit_conversion',
        )
    }
    mods['homeassistant.const'].UnitOfTemperature = SimpleNamespace(CELSIUS='°C')
    mods['homeassistant.helpers.storage'].Store = object
    mods['homeassistant.util.unit_conversion'].TemperatureConverter = SimpleNamespace(VALID_UNITS={'°C'})
    sys.modules.update(mods)


_stub_homeassistant()
from custom_components.cosa_local import flow_ha  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402


class State(SimpleNamespace):
    pass


class Hass:
    def __init__(self, states):
        self._states, self.calls = states, []
        self.services = SimpleNamespace(async_call=self._call)

    async def _call(self, domain, service, data, blocking=False):
        self.calls.append(data)
        self._states[data['entity_id']].state = str(data['value'])

    @property
    def states(self):
        outer = self

        class S:
            def get(self, entity_id):
                return outer._states.get(entity_id)

        return S()


def advisor(options, boiler=None, trim=6.0):
    states = {}
    if boiler is not None:
        states['number.boiler'] = State(
            state=str(boiler[0]), attributes={'unit_of_measurement': '°C', 'min': boiler[1], 'max': boiler[2]}
        )
    hass = Hass(states)
    snap = SimpleNamespace(
        operation_mode='heating', rollback=None, rollback_at=None, open_window_state=False, mode='manual', target=21.0
    )
    runtime = FakeRuntime(
        closed=False,
        snapshot=lambda: snap,
        sensor=lambda k: 20.0,
        controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
    )
    entry = SimpleNamespace(options=options)
    store = SimpleNamespace(async_delay_save=lambda *a: None)
    adv = flow_ha.FlowAdvisor(hass, entry, runtime, store, {'trim': trim})
    return adv, hass, runtime


class FlowAdvisorTests(unittest.TestCase):
    def setUp(self):
        original = flow_ha.outdoor_observation
        flow_ha.outdoor_observation = lambda hass, entry, now: 5.0
        self.addCleanup(setattr, flow_ha, 'outdoor_observation', original)

    def tick(self, adv, now):
        asyncio.run(adv.tick(now))

    def test_stored_trim_unused_without_output_entity(self):
        adv, _, runtime = advisor({})
        self.tick(adv, 1000.0)
        self.assertEqual(runtime.flow_report['trim'], 0.0)

    def test_hand_minimum_and_fractional_output_limit(self):
        adv, _, runtime = advisor({'flow_min_flow': 20}, trim=0.0)
        flow_ha.outdoor_observation = lambda *_: 35.0
        self.tick(adv, 1000)
        self.assertEqual(runtime.flow_report['manual'], 30)
        adv, hass, _ = advisor(
            {'flow_max_flow': 44.7, 'flow_output_entity': 'number.boiler'}, boiler=(35, 30, 80), trim=0.0
        )
        hass._states['number.boiler'].attributes['step'] = 5
        flow_ha.outdoor_observation = lambda *_: -20.0
        self.tick(adv, 1000)
        self.assertEqual(hass.calls[0]['value'], 40)

    def test_emitter_change_discards_previous_recommendation(self):
        adv, _, runtime = advisor({'flow_max_flow': 65}, trim=0.0)
        flow_ha.outdoor_observation = lambda *_: -20.0
        self.tick(adv, 1000)
        adv.entry.options.update(flow_emitter='underfloor')
        flow_ha.outdoor_observation = lambda *_: None
        self.tick(adv, 1060)
        self.assertIsNone(runtime.flow_report)

    def test_changed_source_across_restart(self):
        adv, hass, runtime = advisor({'outdoor_entity': 'sensor.a'}, trim=0.0)
        flow_ha.outdoor_observation = lambda *_: -20.0
        self.tick(adv, 3600)
        saved = adv.storage_data()
        self.assertTrue(saved['cold'])
        adv.entry.options['outdoor_entity'] = 'sensor.b'
        fresh = flow_ha.FlowAdvisor(hass, adv.entry, runtime, adv.store, saved)
        flow_ha.outdoor_observation = lambda *_: 20.0
        self.tick(fresh, 3660)
        self.assertEqual(runtime.flow_report['cold_outdoor'], 20.0)

    def test_one_recommended_value_for_panel_and_sensor(self):
        """The panel showed the value to set by hand (45), the sensor the value of this moment (38.0)."""
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000)
        report = runtime.flow_report
        self.assertNotEqual(report['manual'], report['flow'])
        self.assertEqual(report['recommended'], report['manual'])
        adv, _, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(45, 30, 80), trim=0.0)
        self.tick(adv, 1000)
        self.assertEqual(runtime.flow_report['recommended'], runtime.flow_report['flow'])

    def test_plan_for_a_boiler_entity(self):
        adv, hass, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(70, 30, 80), trim=0.0)
        self.assertEqual(adv.boiler_plan(5000), {'boiler_now': 70, 'next_write_at': None})  # nothing computed yet
        elapsed = [1000.0]
        with mock.patch.object(flow_ha, 'monotonic', lambda: elapsed[0]):
            adv.written_at = 700.0  # five minutes ago
            self.tick(adv, 5000)
            self.assertEqual(hass.calls, [])
            self.assertEqual(adv.boiler_plan(5000), {'boiler_now': 70, 'next_write_at': 5300})
            elapsed[0] += 30
            self.assertEqual(adv.boiler_plan(5030)['next_write_at'], 5300)
            for minute in range(1, 6):
                elapsed[0] = 1000.0 + 60 * minute
                self.tick(adv, 5000 + 60 * minute)
            self.assertEqual(len(hass.calls), 1)  # as announced, at 5300
            value = hass.calls[0]['value']
            self.assertEqual(adv.boiler_plan(5300), {'boiler_now': value, 'next_write_at': None})  # it holds the value
            hass._states['number.boiler'].state = '70'  # changed on the boiler itself
            self.assertEqual(adv.boiler_plan(5300), {'boiler_now': 70, 'next_write_at': 5900})
            runtime.boiler_mode = 'fixed'
            self.assertEqual(adv.boiler_plan(5300), {'boiler_now': 70, 'next_write_at': None})
            runtime.boiler_mode = 'follow'
            snap = runtime.snapshot()
            snap.open_window_state = True
            self.assertIsNone(adv.boiler_plan(5300)['next_write_at'])
            snap.open_window_state = False
            flow_ha.outdoor_observation = lambda *_: None
            elapsed[0] += 60
            self.tick(adv, 5360)
            self.assertIsNone(adv.boiler_plan(5360)['next_write_at'])  # no weather, no write
            hass._states['number.boiler'].state = 'unavailable'
            self.assertEqual(adv.boiler_plan(5360), {'boiler_now': None, 'next_write_at': None})

    def test_no_plan_without_a_boiler_entity(self):
        adv, _, _ = advisor({})
        self.tick(adv, 1000)
        self.assertEqual(adv.boiler_plan(1000), {'boiler_now': None, 'next_write_at': None})

    def test_disjoint_output_never_writes(self):
        for options, boiler in [
            ({'flow_emitter': 'underfloor'}, (60, 55, 80)),
            ({'flow_max_flow': 45}, (60, 55, 80)),
            ({}, (22, 5, 32)),
            ({}, (42, 30, None)),
        ]:
            adv, hass, runtime = advisor(dict(options, flow_output_entity='number.boiler'), boiler=boiler)
            self.tick(adv, 1000.0)
            self.assertEqual(hass.calls, [])
            self.assertTrue(runtime.flow_report['output_blocked'])

    def test_boiler_range_counts_as_limit(self):
        adv, hass, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 45), trim=0.0)
        self.tick(adv, 1000.0)
        self.assertGreater(runtime.flow_report['flow'], 45)
        self.assertEqual(adv.limit, 'high')
        self.assertEqual(hass.calls[-1]['value'], 45)

    def test_no_learning_when_boiler_value_overridden(self):
        adv, hass, _ = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        self.tick(adv, 1000.0)  # writes the recommendation
        self.assertIsNotNone(adv.written_value)
        hass._states['number.boiler'].state = '70'  # someone sets the boiler by hand
        self.tick(adv, 1060.0)
        self.assertEqual(adv.trim.samples, [])
        hass._states['number.boiler'].state = str(adv.written_value)
        self.tick(adv, 1120.0)
        self.assertEqual(len(adv.trim.samples), 1)

    def test_learning_resumes_when_hand_value_meets_recommendation(self):
        adv, hass, _ = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        self.tick(adv, 1000.0)
        written = adv.written_value
        hass._states['number.boiler'].state = str(written + 3)  # set by hand
        self.tick(adv, 1060.0)
        self.assertEqual(adv.trim.samples, [])
        # The recommendation reaches the hand value: no rewrite is needed,
        # yet the boiler now runs what the advisor wants, so it learns again.
        hass._states['number.boiler'].state = str(adv.last_flow)
        self.tick(adv, 1120.0)
        self.assertEqual(len(adv.trim.samples), 1)

    def test_hand_set_value_report_and_advice(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        rep = runtime.flow_report
        self.assertIsInstance(rep['manual'], int)
        self.assertIsNone(rep['boiler_set'])
        self.assertIsNone(rep['advice'])
        runtime.boiler_set = float(rep['need'] - 3)  # boiler set 3 K too low
        self.tick(adv, 1060.0)
        self.assertEqual(runtime.flow_report['advice'], 'raise')  # at once
        runtime.boiler_set = float(rep['need'] + 7)  # 7 K too high
        self.tick(adv, 1120.0)
        self.assertIsNone(runtime.flow_report['advice'])  # lowering waits
        self.tick(adv, 1120.0 + flow_ha.ADVICE_LOWER_AFTER)
        self.assertIsNone(runtime.flow_report['advice'])  # < 12 h of weather since start
        adv.cold.appendleft((1000.0 - flow_ha.LOWER_COVERAGE, 30.0, 0.0))
        self.tick(adv, 1180.0 + flow_ha.ADVICE_LOWER_AFTER)
        self.assertIsNone(runtime.flow_report['advice'])  # two isolated records

    def test_lower_waits_again_after_sign_flip(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        manual = runtime.flow_report['need']
        adv.cold.appendleft((1000.0 - flow_ha.LOWER_COVERAGE, 30.0, 0.0))
        runtime.boiler_set = float(manual - 3)
        self.tick(adv, 1060.0)
        self.assertEqual(runtime.flow_report['advice'], 'raise')
        runtime.boiler_set = float(manual + 7)  # jumps over the band
        self.tick(adv, 1060.0 + flow_ha.ADVICE_LOWER_AFTER - 60)
        self.assertIsNone(runtime.flow_report['advice'])

    def test_manual_covers_comfort_target_of_the_day(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        comfort = runtime.flow_report['manual']
        runtime.snapshot().target = 18.0  # eco setback of a weekly program
        self.tick(adv, 1060.0)
        self.assertEqual(runtime.flow_report['manual'], comfort)

    def test_a_short_raise_does_not_move_the_weekly_value(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 3600.0)
        need, target = runtime.flow_report['need'], runtime.snapshot().target
        runtime.snapshot().target = target + 4
        for minute in range(1, 30):
            self.tick(adv, 3600.0 + 60 * minute)
        self.assertEqual(runtime.flow_report['need'], need)
        for minute in range(30, 33):
            self.tick(adv, 3600.0 + 60 * minute)
        self.assertGreater(runtime.flow_report['need'], need)

    def test_weather_gap_keeps_last_report_stale(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        flow_ha.outdoor_observation = lambda hass, entry, now: None
        self.tick(adv, 1060.0)
        self.assertTrue(runtime.flow_report['stale'])
        self.tick(adv, 1000.0 + flow_ha.MAX_WEATHER_AGE + 60)
        self.assertIsNone(runtime.flow_report)

    def test_fixed_mode_never_nags_and_never_writes(self):
        adv, hass, runtime = advisor({}, trim=0.0)
        runtime.boiler_mode = 'fixed'
        runtime.boiler_set = 30.0  # far below any recommendation
        self.tick(adv, 1000.0)
        rep = runtime.flow_report
        self.assertIsNone(rep['advice'])
        self.assertEqual(rep['boiler_mode'], 'fixed')
        self.assertIsNone(rep['adequacy'])  # no 3 h of evidence yet
        self.assertNotIn('raise_to', rep)

    def test_fixed_mode_output_entity_is_not_written(self):
        adv, hass, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        runtime.boiler_mode = 'fixed'
        self.tick(adv, 1000.0)
        self.assertIsNone(adv.written_value)

    def test_adequacy_uses_time_instead_of_number_of_samples(self):
        adv = advisor({}, trim=0.0)[0]
        adv._adequacy(-1, 22, 22, True, False)
        for t in [*range(0, 7200, 300), *range(7200, 10801, 60)]:
            result = adv._adequacy(t, 22, 22, t < 7200, False)
        self.assertEqual(result, 'ok')

    def test_adequacy_from_three_hours_of_evidence(self):
        adv = advisor({}, trim=0.0)[0]
        self.assertIsNone(adv._adequacy(0, 22.0, 21.3, True, False))
        for t in range(60, 3 * 3600 + 1, 60):
            result = adv._adequacy(t, 22.0, 21.3, True, False)
        self.assertEqual(result, 'short')
        self.assertIsNone(adv._adequacy(t + 60, 22.0, 21.3, True, True))  # window open: start over
        for t2 in range(t + 120, t + 120 + 3 * 3600 + 1, 60):
            result = adv._adequacy(t2, 22.0, 22.0, t2 % 600 < 120, False)
        self.assertEqual(result, 'ample')
        self.assertIsNone(adv._adequacy(t2 + 60, 23.0, 22.0, True, False))  # target changed

    def test_hand_value_ignored_with_output_entity(self):
        adv, _, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        runtime.boiler_set = 45.0
        self.tick(adv, 1000.0)
        self.assertNotIn('manual', runtime.flow_report)

    def test_manual_covers_coldest_hour_of_the_day(self):
        adv, _, runtime = advisor({}, trim=0.0)
        flow_ha.outdoor_observation = lambda hass, entry, now: 0.0
        self.tick(adv, 0.0)
        cold = runtime.flow_report['manual']
        flow_ha.outdoor_observation = lambda hass, entry, now: 15.0
        for t in range(60, 6 * 3600, 600):
            self.tick(adv, float(t))
        self.assertEqual(runtime.flow_report['manual'], cold)  # still covers last night
        self.assertLess(runtime.flow_report['flow'], cold)

    def test_hand_limits_across_applied_values(self):
        for emitter in ('radiator', 'underfloor'):
            for low, high in [(20.0, 40.0), (38.0, 65.0), (40.5, 44.5), (30.0, 80.0)]:
                cfg = flow_ha.flow.settings(dict(flow_emitter=emitter, flow_min_flow=low, flow_max_flow=high))
                for need in range(20, 81):
                    for applied in (None, 30.0, 40.0, 45.0, 49.0, 65.0, 80.0):
                        value = flow_ha._hand_value(cfg, need, applied)
                        self.assertTrue(low <= value <= (min(high, 45.0) if emitter == 'underfloor' else high))

    def test_stale_weather_keeps_actual_hand_setting(self):
        adv, _, runtime = advisor({'flow_emitter': 'underfloor'})
        runtime.boiler_set = 49.0
        flow_ha.outdoor_observation = lambda *_: -15.0
        self.tick(adv, 1000)
        self.assertEqual(runtime.flow_report['manual'], 45)
        runtime.boiler_set = 50.0
        flow_ha.outdoor_observation = lambda *_: None
        self.tick(adv, 1060)
        self.assertEqual(runtime.flow_report['boiler_set'], 50.0)
        self.assertIsNone(runtime.flow_report['advice'])
        self.assertTrue(runtime.flow_report['stale'])
        self.tick(adv, 20000)
        self.assertIsNone(runtime.flow_report)

    def test_periodic_requests_per_day(self):
        from unittest.mock import patch

        with patch.object(flow_ha, 'monotonic') as clock:
            for interval in (15, 30, 60, 120):
                clock.return_value = 0
                adv, _, _ = advisor({'history_minutes': interval})
                calls = []
                adv.store.async_delay_save = lambda *args: calls.append(clock.return_value)
                for minute in range(1441):
                    clock.return_value = minute * 60
                    flow_ha.outdoor_observation = lambda *_: 10 - minute / 100
                    self.tick(adv, minute * 60)
                self.assertEqual(len(calls), 1440 // interval)

    def test_hand_value_keeps_current_and_uses_round_steps(self):
        cfg = flow_ha.flow.settings({})
        self.assertEqual(flow_ha._hand_value(cfg, 43.0, None), 45)
        self.assertEqual(flow_ha._hand_value(cfg, 43.0, 45.0), 45)  # covers it: keep
        self.assertEqual(flow_ha._hand_value(cfg, 46.0, 45.0), 45)  # within 2 K: keep
        self.assertEqual(flow_ha._hand_value(cfg, 47.5, 45.0), 50)  # next round step
        self.assertEqual(flow_ha._hand_value(cfg, 40.0, 45.0), 45)  # 5 K over: keep
        self.assertEqual(flow_ha._hand_value(cfg, 38.5, 45.0), 40)  # far over: lower
        self.assertEqual(flow_ha._hand_value(cfg, 30.0, None), cfg['min_flow'])

    def test_refresh_does_not_double_learn_or_write(self):
        adv, hass, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        self.tick(adv, 1060.0)
        n = len(adv.evidence)
        self.assertEqual(n, 1)
        asyncio.run(adv.tick(1065.0, write=False))
        self.assertEqual(len(adv.evidence), n)  # same minute: no extra sample
        self.assertEqual(hass.calls, [])

    def test_raise_to_stays_in_range(self):
        adv, _, runtime = advisor({}, trim=0.0)
        runtime.boiler_mode, runtime.boiler_set = 'fixed', 79.0
        for t in range(0, 3 * 3600 + 61, 60):
            self.tick(adv, float(t))
        rep = runtime.flow_report
        self.assertEqual(rep['adequacy'], 'short')
        self.assertLessEqual(rep.get('raise_to', 0), 80)

    def test_a_changed_boiler_value_is_judged_on_its_own_evidence(self):
        """Each press of "I set the boiler to X" used to ask for 3 K more at once."""
        adv, _, runtime = advisor({}, trim=0.0)
        runtime.boiler_mode, runtime.boiler_set = 'fixed', 45.0
        for t in range(0, 3 * 3600 + 61, 60):
            self.tick(adv, float(t))
        asked = runtime.flow_report['raise_to']
        runtime.boiler_set = float(asked)
        asyncio.run(adv.tick(t + 1.0, write=False))  # what the number entity does
        self.assertIsNone(runtime.flow_report['adequacy'])
        self.assertNotIn('raise_to', runtime.flow_report)
        for later in range(t + 60, t + 3 * 3600 + 121, 60):
            self.tick(adv, float(later))
        self.assertGreater(runtime.flow_report['raise_to'], asked)  # still too cold after 3 h

    def test_a_changed_boiler_entity_is_judged_on_its_own_evidence(self):
        adv, hass, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(45, 30, 80), trim=0.0)
        runtime.boiler_mode = 'fixed'
        for t in range(0, 3 * 3600 + 61, 60):
            self.tick(adv, float(t))
        self.assertIn('raise_to', runtime.flow_report)
        hass._states['number.boiler'].state = '48'
        self.tick(adv, t + 60.0)
        self.assertNotIn('raise_to', runtime.flow_report)

    def test_underfloor_never_suggests_above_45(self):
        cfg = flow_ha.flow.settings({'flow_emitter': 'underfloor'})
        self.assertLessEqual(flow_ha._hand_value(cfg, 60.0, None), 45)
        adv, _, runtime = advisor({'flow_emitter': 'underfloor'}, trim=0.0)
        runtime.boiler_mode, runtime.boiler_set = 'fixed', 44.0
        for t in range(0, 3 * 3600 + 61, 60):
            self.tick(adv, float(t))
        self.assertEqual(runtime.flow_report['adequacy'], 'short')
        self.assertLessEqual(runtime.flow_report.get('raise_to', 0), 45)

    def test_unfinished_ventilation_rollback_blocks_the_write(self):
        for field, value in (
            ('rollback', {'mode': 'schedule', 'option': 'home'}),
            ('rollback_at', '2026-12-20T10:00:00Z'),
        ):
            with self.subTest(field):
                adv, hass, runtime = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
                setattr(runtime.snapshot(), field, value)
                self.tick(adv, 1000.0)
                self.assertEqual(hass.calls, [])
        adv, hass, _ = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        self.tick(adv, 1000.0)
        self.assertEqual(len(hass.calls), 1)  # the same setup writes once nothing blocks it

    def test_write_interval_uses_elapsed_time_across_clock_corrections(self):
        adv, hass, _ = advisor({'flow_output_entity': 'number.boiler'}, boiler=(40, 30, 80), trim=0.0)
        original = flow_ha.monotonic
        self.addCleanup(setattr, flow_ha, 'monotonic', original)
        elapsed = 0
        flow_ha.monotonic = lambda: elapsed
        self.tick(adv, 1000.0)
        self.assertEqual(len(hass.calls), 1)
        hass._states['number.boiler'].state = '40'
        elapsed = 60
        self.tick(adv, 7200.0)
        self.assertEqual(len(hass.calls), 1)
        elapsed = flow_ha.WRITE_INTERVAL
        self.tick(adv, 900.0)
        self.assertEqual(len(hass.calls), 2)

    def test_same_hour_opt_out_keeps_live_low_out_of_persisted_average(self):
        options = {}
        adv, _, _ = advisor(options)
        for t, enabled, value in [(3600, True, 9.0), (4200, False, -30.0), (4800, True, 8.0)]:
            options['history_outdoor'] = enabled
            flow_ha.outdoor_observation = lambda *_: value
            self.tick(adv, t)
        self.assertEqual(adv.storage_data()['cold'], [[3600, 8.0, 21.0]])

    def test_future_weather_is_never_displayed_as_current_after_clock_rollback(self):
        adv, _, runtime = advisor({})
        self.tick(adv, 7200)
        flow_ha.outdoor_observation = lambda *_: None
        self.tick(adv, 1800)
        self.assertIsNone(runtime.flow_report)
        self.assertEqual(adv._learned_at, 1800)

    def test_malformed_advice_and_oversized_numbers_are_discarded(self):
        adv, hass, runtime = advisor({})
        restored = flow_ha.FlowAdvisor(
            hass,
            adv.entry,
            runtime,
            adv.store,
            {
                'cold': [[10**400, 1, 20], [3600, 4, 20]],
                'advice': [-1, True],
                'trim': 10**400,
                'bound': {'low': 10**400},
            },
        )
        self.assertEqual(list(restored.cold), [(3600, 4, 20)])
        self.assertIsNone(restored.advice_since)

    def test_future_hours_dropped_after_clock_jump(self):
        adv, _, runtime = advisor({}, trim=0.0)
        flow_ha.outdoor_observation = lambda hass, entry, now: -15.0
        self.tick(adv, 400 * 86400.0)  # clock a year ahead
        flow_ha.outdoor_observation = lambda hass, entry, now: 5.0
        self.tick(adv, 1000.0)
        self.assertEqual(runtime.flow_report['cold_outdoor'], 5.0)

    def test_minima_are_batched(self):
        from unittest.mock import patch

        calls = []
        with patch.object(flow_ha, 'monotonic') as clock:
            clock.return_value = 0
            adv, _, _ = advisor({'history_minutes': 120})
            adv.store.async_delay_save = lambda fn, delay: calls.append(fn())
            for minute in range(121):
                clock.return_value = minute * 60
                flow_ha.outdoor_observation = lambda *args: 12 - minute / 10
                self.tick(adv, minute * 60)
                self.assertEqual(len(calls), minute // 120)
            self.assertTrue(calls[0]['cold'])

    def test_mode_and_lower_timer_survive_restart(self):
        saved = {}
        adv, hass, runtime = advisor({}, trim=0.0)
        adv.store = SimpleNamespace(async_delay_save=lambda fn, _delay: saved.update(fn()))
        runtime.boiler_mode = 'fixed'
        self.tick(adv, 1000.0)
        self.assertEqual(saved['mode'], 'fixed')
        runtime.boiler_mode = 'follow'
        need = runtime.flow_report['need']
        runtime.boiler_set = float(need + 7)
        self.tick(adv, 1060.0)
        self.assertEqual(saved['advice'][0], -1)
        fresh = flow_ha.FlowAdvisor(hass, adv.entry, runtime, adv.store, saved)
        self.assertEqual((fresh.advice_sign, fresh.advice_since), (-1, 1060.0))
        self.tick(fresh, 1120.0)
        self.assertEqual(fresh.advice_since, 1060.0)
        self.tick(fresh, 4721.0)
        self.assertEqual(fresh.advice_since, 4721.0)

    def test_week_window_and_storage(self):
        adv, _, runtime = advisor({}, trim=0.0)
        flow_ha.outdoor_observation = lambda hass, entry, now: 0.0
        self.tick(adv, 0.0)
        cold = runtime.flow_report['manual']
        flow_ha.outdoor_observation = lambda hass, entry, now: 15.0
        self.tick(adv, 6 * 86400.0)  # six days later: still covered
        self.assertEqual(runtime.flow_report['manual'], cold)
        saved = [list(h) for h in adv.cold]
        again = flow_ha.FlowAdvisor(
            adv.hass, adv.entry, runtime, adv.store, {'cold': saved + [['x', 1, 2], [0, float('nan'), 20]]}
        )
        self.assertEqual(list(again.cold), [tuple(map(float, h)) for h in saved])
        self.tick(adv, 8 * 86400.0)  # the cold hour left the week
        self.assertLess(adv.cold[0][0], 8 * 86400.0)
        self.assertGreater(min(x for _t, x, _g in adv.cold), 0.0)

    def test_lower_needs_a_day_and_three_days_of_history(self):
        adv, _, runtime = advisor({}, trim=0.0)
        self.tick(adv, 1000.0)
        runtime.boiler_set = float(runtime.flow_report['need'] + 7)
        adv.cold.appendleft((1000.0 - flow_ha.LOWER_COVERAGE, 30.0, 0.0))
        self.tick(adv, 1060.0)
        self.tick(adv, 1060.0 + 12 * 3600)
        self.assertIsNone(runtime.flow_report['advice'])  # not after half a day
        for hour in range(13, 72):
            self.tick(adv, 1060.0 + hour * 3600)
            self.assertIsNone(runtime.flow_report['advice'])
        for hour in range(72, 86):
            self.tick(adv, 1060.0 + hour * 3600)
        self.assertEqual(runtime.flow_report['advice'], 'lower')
        self.tick(adv, 1060.0 + 96 * 3600)
        self.assertIsNone(runtime.flow_report['advice'])


if __name__ == '__main__':
    unittest.main()
