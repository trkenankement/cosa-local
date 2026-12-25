import dataclasses
from datetime import datetime, timezone, timedelta
import json
import unittest

from custom_components.cosa_local.protocol_core import protocol as p

ID = p.DeviceIdentity('a' * 24, 'b' * 24, 'c' * 24)
NOW = datetime(2026, 12, 5, 22, 9, 9, 794000, tzinfo=timezone.utc)
PROGRAM = p.WeeklyProgram.decode(','.join(['2' * 96] * 7))
BASE = p.Snapshot(
    'manual', 'home', 'heating', 22, dict(home=22, sleep=19, away=17, custom=23), PROGRAM, True, 15, False, False
)


def ev(data, seq=11, session='s1', topic=ID.telemetry_topic, action='telemetries'):
    return p.Telemetry(session, seq, topic, action, data)


def receiver(**d):
    return {'endpoint': ID.endpoint, 'device': ID.receiver, **d}


def ack(cmd):
    return p.Confirmation(ID, cmd, 's1', 10)


class TestProtocol(unittest.TestCase):
    def test_timestamp_overflow_and_excessive_length_fail_closed(self):
        for value in ('0001-01-01T00:00:00+23:59', '9999-12-31T23:59:59-23:59', '2026-12-05T22:24:00.000Z' + '0' * 64):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.parse_timestamp(value)
        self.assertEqual(p.parse_timestamp('2026-12-06T01:24:00+03:00'), p.parse_timestamp('2026-12-05T22:24:00Z'))

    def test_sensitive_object_reprs_do_not_print_raw_fields(self):
        for obj, value in (
            (ID, ID.endpoint),
            (PROGRAM, PROGRAM.rows[0]),
            (BASE, PROGRAM.rows[0]),
            (ev({'raw': 'private-fixture'}), 'private-fixture'),
            (p.duration_command(BASE, 30), 'openWindowDuration'),
        ):
            self.assertNotIn(value, repr(obj))

    def test_topics(self):
        self.assertEqual(ID.control_topic, '/endpoint/' + 'a' * 24)
        with self.assertRaises(ValueError):
            p.DeviceIdentity('bad', 'b' * 24, 'c' * 24)

    def test_week_roundtrip(self):
        self.assertEqual(len(PROGRAM.encode()), 678)
        self.assertEqual(p.WeeklyProgram.decode(PROGRAM.encode()), PROGRAM)
        self.assertEqual(sum(map(len, PROGRAM.rows)), 672)
        self.assertEqual(p.PROFILE_CODES, dict(home='2', sleep='3', away='4', custom='5'))

    def test_new_target_uses_custom_only_outside_weekly_program(self):
        custom = dataclasses.replace(BASE, option='custom', target=23)
        self.assertTrue(p.can_adjust_manual_target(custom))
        self.assertTrue(p.can_adjust_manual_target(BASE))
        self.assertTrue(p.can_adjust_manual_target(dataclasses.replace(BASE, mode='schedule')))
        self.assertIsNone(p.target_profile(BASE))
        self.assertIsNone(p.target_profile(custom))
        self.assertFalse(p.can_adjust_manual_target(dataclasses.replace(custom, open_window_state=True)))
        # A program that uses Custom: the active profile takes the new target.
        in_use = dataclasses.replace(BASE, program=PROGRAM.edit_slot(6, 95, 'custom'))
        for state, profile in (
            (in_use, 'home'),
            (dataclasses.replace(in_use, mode='schedule'), 'home'),
            (dataclasses.replace(custom, program=in_use.program), 'custom'),
            (dataclasses.replace(custom, mode='schedule'), 'custom'),
        ):
            self.assertTrue(p.can_adjust_manual_target(state))
            self.assertEqual(p.target_profile(state), profile)
        for mode in ('station', 'auto', 'ventilation'):
            self.assertFalse(p.can_adjust_manual_target(dataclasses.replace(in_use, mode=mode)))
        self.assertFalse(
            p.can_adjust_manual_target(dataclasses.replace(custom, program=p.WeeklyProgram(('9' * 96,) * 7)))
        )

    def test_week_slot(self):
        for i, profile in enumerate(p.PROFILES):
            trial = PROGRAM.edit_slot(6, 95, profile)
            self.assertEqual(trial.profile_at(6, 95), profile)
            self.assertEqual(trial.rows[:6], PROGRAM.rows[:6])
            self.assertEqual(trial.rows[6][:95], PROGRAM.rows[6][:95])

    def test_week_invalid(self):
        for value in ('2' * 672, ','.join(['2' * 95] * 7), ','.join(['x' * 96] * 7)):
            with self.assertRaises(ValueError):
                p.WeeklyProgram.decode(value)
        for day, slot in ((7, 0), (0, 96), (-1, 0), (True, 0)):
            with self.assertRaises(ValueError):
                PROGRAM.edit_slot(day, slot, 'home')

    def test_unknown_codes_retained_read_only(self):
        unknown = p.WeeklyProgram.decode(','.join(['9' * 96] * 7))
        self.assertIsNone(unknown.profile_at(0, 0))
        with self.assertRaises(ValueError):
            unknown.edit_slot(0, 0, 'home')

    def test_a_state_that_cannot_be_is_refused(self):
        for changes in (
            {'mode': 'frost'},
            {'option': 'party'},
            {'operation_mode': 'cooling'},
            {'profiles': {'home': 22}},
            {'profiles': {**BASE.profiles, 'sleep': 33}},
            {'mode': 'station', 'target': 4},
            {'open_window_enabled': 1},
            {'child_lock': 'on'},
            {'open_window_duration': 16},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                dataclasses.replace(BASE, **changes)

    def test_values_of_another_kind_are_refused(self):
        from datetime import datetime

        for make in (
            lambda: p.timestamp(datetime(2026, 1, 1)),
            lambda: p.parse_timestamp('2026-01-01T12:00:00'),
            lambda: p.WeeklyProgram.decode(['2' * 96] * 7),
            lambda: PROGRAM.edit_slot(0, 0, 'party'),
            lambda: p.ventilation_start(dataclasses.replace(BASE, mode='station'), datetime(2026, 1, 1)),
        ):
            with self.assertRaises(ValueError):
                make()
        self.assertFalse(p.combi_matches(None, {}))

    def test_schedule_exact_payload(self):
        trial = PROGRAM.edit_slot(6, 0, 'custom')
        c = p.program_command(BASE, trial)
        self.assertEqual(
            json.loads(c.payload),
            {'action': 'updates', 'updates': {'schedule': trial.encode(), 'schedulePresetType': 4}},
        )
        a = ack(c)
        self.assertFalse(a.observe(ev(receiver(schedule=trial.encode(), schedulePresetType=True))))
        self.assertFalse(a.observe(ev(receiver(schedule=PROGRAM.encode(), schedulePresetType=4))))
        self.assertTrue(a.observe(ev(receiver(schedule=trial.encode(), schedulePresetType=4))))

    def test_schedule_write_guards(self):
        trial = PROGRAM.edit_slot(0, 1, 'away')
        self.assertEqual(
            p.program_command(dataclasses.replace(BASE, mode='schedule'), trial).updates()['schedule'], trial.encode()
        )
        several = trial.edit_slot(0, 2, 'custom')
        self.assertEqual(
            p.program_command(BASE, several).updates(), {'schedule': several.encode(), 'schedulePresetType': 4}
        )
        with self.assertRaises(ValueError):
            p.program_command(BASE, PROGRAM)
        with self.assertRaises(ValueError):
            p.program_command(dataclasses.replace(BASE, mode='ventilation'), trial)

    def test_mode_payload(self):
        c = p.mode_command(BASE, 'manual', 'sleep')
        self.assertEqual(
            c.updates(),
            {
                'mode': 'manual',
                'option': 'sleep',
                'previousOption': 'home',
                'previousMode': 'manual',
                'previousOperationMode': 'heating',
                'rollback': None,
                'rollbackAt': None,
            },
        )
        self.assertNotIn('option', p.mode_command(BASE, 'schedule').updates())
        with self.assertRaises(ValueError):
            p.mode_command(BASE, 'auto')

    def test_mode_needs_both_echoes(self):
        a = ack(p.mode_command(BASE, 'manual', 'sleep'))
        self.assertFalse(
            a.observe(ev(receiver(mode='manual', option='sleep', operationMode='heating', targetTemperature=19)))
        )
        self.assertTrue(a.observe(ev({'targetTemperatures': dict(BASE.profiles)}, action='deviceSetTemp', seq=12)))

    def test_temperature_payload(self):
        c = p.temperature_command(BASE, 'sleep', 19.2, NOW)
        self.assertEqual(
            c.updates(),
            {
                'homeTemperature': 22,
                'sleepTemperature': 19.2,
                'awayTemperature': 17,
                'customTemperature': 23,
                'updatedAt': '2026-12-05T22:09:09.794Z',
            },
        )
        self.assertEqual(p.temperature_command(BASE, 'sleep', 25.04, NOW).updates()['sleepTemperature'], 25.0)
        self.assertEqual(p.temperature_command(BASE, 'sleep', 19.1, NOW).updates()['sleepTemperature'], 19.1)
        for value in (32.1, 4.9, True, float('nan')):
            with self.assertRaises(ValueError):
                p.temperature_command(BASE, 'sleep', value, NOW)

    def test_temperature_ack(self):
        c = p.temperature_command(BASE, 'sleep', 19.2, NOW)
        a = ack(c)
        self.assertFalse(a.observe(ev({'targetTemperatures': dict(BASE.profiles)}, action='deviceSetTemp')))
        self.assertFalse(
            a.observe(ev(receiver(mode='manual', option='home', operationMode='heating', targetTemperature=22), seq=12))
        )
        self.assertTrue(
            a.observe(ev({'targetTemperatures': {**BASE.profiles, 'sleep': 19.2}}, seq=13, action='deviceSetTemp'))
        )

    def test_settings(self):
        for duration in p.DURATIONS:
            self.assertEqual(p.duration_command(BASE, duration).updates(), {'openWindowDuration': duration})
        self.assertEqual(p.duration_command(BASE).updates(), {'openWindowDuration': 15})
        self.assertEqual(p.detection_command(BASE, False).updates(), {'openWindowEnable': False})
        for x in (True, 16, 0, 15.0):
            with self.assertRaises(ValueError):
                p.duration_command(BASE, x)
        with self.assertRaises(ValueError):
            p.detection_command(BASE, 1)

    def test_fresh_identity_guards(self):
        a = ack(p.duration_command(BASE, 30))
        good = receiver(openWindowDuration=30)
        for e in (
            ev(good, seq=10),
            ev(good, session='old'),
            ev(good, topic='/other'),
            ev({**good, 'endpoint': 'd' * 24}),
            ev({**good, 'node': ID.node}),
            ev({**good, 'device': 'e' * 24}),
        ):
            self.assertFalse(a.observe(e))
        self.assertTrue(a.observe(ev(good)))

    def test_ventilation_payload_and_timer_delta(self):
        c = p.ventilation_start(BASE, NOW)
        self.assertEqual(c.updates()['rollback'], {'mode': 'manual', 'option': 'home'})
        self.assertEqual(c.updates()['rollbackAt'], '2026-12-05T22:24:09.794Z')
        self.assertNotIn('openWindowState', c.updates())
        a = ack(c)
        common = receiver(mode='ventilation', option='home', rollback={'mode': 'manual', 'option': 'home'})
        self.assertFalse(a.observe(ev({**common, 'rollbackAt': 'invalid'})))
        self.assertTrue(a.observe(ev({**common, 'rollbackAt': '2026-12-05T22:24:00.000Z'})))
        self.assertAlmostEqual(a.timer_delta_seconds, -9.794)

    def test_ventilation_duration_variants(self):
        for duration in p.DURATIONS:
            c = p.ventilation_start(dataclasses.replace(BASE, open_window_duration=duration), NOW)
            self.assertEqual(p.parse_timestamp(c.updates()['rollbackAt']) - NOW, timedelta(minutes=duration))

    def test_ventilation_start_in_weekly_schedule_preserves_return_mode(self):
        weekly = dataclasses.replace(BASE, mode='schedule', option='sleep', target=19)
        cmd = p.ventilation_start(weekly, NOW)
        self.assertEqual(cmd.updates()['rollback'], {'mode': 'schedule', 'option': 'sleep'})
        self.assertEqual(cmd.updates()['previousMode'], 'schedule')
        self.assertNotIn('schedule', cmd.updates())
        self.assertFalse(p.can_start_ventilation(dataclasses.replace(weekly, open_window_enabled=False)))

    def test_ventilation_stop(self):
        active = dataclasses.replace(
            BASE,
            mode='ventilation',
            rollback={'mode': 'manual', 'option': 'home'},
            rollback_at='2026-12-05T22:24:00.000Z',
        )
        c = p.ventilation_stop(active)
        self.assertEqual(
            c.updates(),
            {
                'mode': 'manual',
                'option': 'home',
                'previousMode': 'ventilation',
                'previousOption': 'home',
                'previousOperationMode': 'heating',
                'rollback': None,
                'rollbackAt': None,
            },
        )
        a = ack(c)
        d = receiver(mode='manual', option='home', operationMode='heating', targetTemperature=22, openWindowState=False)
        self.assertFalse(a.observe(ev(d)))
        self.assertTrue(a.observe(ev({**d, 'rollback': {}, 'rollbackAt': ''})))

    def test_stop_ventilation_returns_to_current_schedule_slot(self):
        active = dataclasses.replace(
            BASE,
            mode='ventilation',
            rollback={'mode': 'schedule', 'option': 'home'},
            rollback_at='2026-12-05T22:24:00.000Z',
        )
        cmd = p.ventilation_stop(active)
        self.assertEqual(
            cmd.updates(),
            {
                'mode': 'schedule',
                'previousMode': 'ventilation',
                'previousOption': 'home',
                'previousOperationMode': 'heating',
                'rollback': None,
                'rollbackAt': None,
            },
        )
        response = receiver(
            mode='schedule',
            option='sleep',
            operationMode='heating',
            targetTemperature=19,
            openWindowState=False,
            rollback={},
            rollbackAt='',
        )
        confirmation = ack(cmd)
        for changed in (
            {'mode': 'manual'},
            {'targetTemperature': 22},
            {'openWindowState': True},
            {'rollbackAt': '2026-12-05T22:24:00.000Z'},
            {'option': []},
        ):
            self.assertFalse(confirmation.observe(ev({**response, **changed})))
        self.assertTrue(confirmation.observe(ev(response)))

    def test_stop_ventilation_requires_reported_previous_mode(self):
        active = dataclasses.replace(BASE, mode='ventilation', rollback=None)
        self.assertFalse(p.can_stop_ventilation(active))
        with self.assertRaises(ValueError):
            p.ventilation_stop(active)

    def test_lock_endpoint_only_read(self):
        self.assertEqual(
            p.sensor_projection(ID, ev({'endpoint': ID.endpoint, 'childLock': False})), {'childLock': False}
        )
        self.assertEqual(p.sensor_projection(ID, ev({'endpoint': ID.endpoint, 'childLock': True})), {'childLock': True})
        self.assertEqual(p.sensor_projection(ID, ev({'endpoint': ID.endpoint, 'childLock': 1})), {})
        self.assertEqual(p.sensor_projection(ID, ev({'endpoint': 'd' * 24, 'childLock': True})), {})
        # The receiver ignores childLock as a write (verified on hardware 2026-12-10); P04 on the thermostat sets it.
        self.assertFalse(hasattr(p, 'child_lock_command'))

    def test_battery_unknown(self):
        d = receiver(
            temperature=23.8, humidity=54.4, powerSource='battery', batteryChargeRatio=None, batteryVoltage=None
        )
        self.assertEqual(p.sensor_projection(ID, ev(d)), dict(temperature=23.8, humidity=54.4, powerSource='battery'))

    def test_unrecognized_sensor_enum_not_exposed(self):
        d = receiver(
            powerSource='unexpected arbitrary string',
            combiState='fixture text',
            pairState='fixture text',
            failState='fixture text',
        )
        self.assertEqual(p.sensor_projection(ID, ev(d)), {})

    def test_active_window_blocks_writes(self):
        with self.assertRaises(ValueError):
            p.duration_command(dataclasses.replace(BASE, open_window_state=True), 15)
        with self.assertRaises(ValueError):
            p.mode_command(dataclasses.replace(BASE, mode='station', open_window_state=True), 'manual', 'home')
        p.mode_command(dataclasses.replace(BASE, mode='station'), 'manual', 'home')

    def test_snapshot_immutable(self):
        with self.assertRaises(TypeError):
            BASE.profiles['home'] = 24
        with self.assertRaises(ValueError):
            dataclasses.replace(BASE, target=25)


if __name__ == '__main__':
    unittest.main()
