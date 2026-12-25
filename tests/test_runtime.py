"""Synthetic session integration tests, not hardware or HA Core tests."""

import asyncio
from datetime import datetime, timezone
import json
import unittest

from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.runtime import Controller, StaleState, Unavailable, UncertainWrite

ID = p.DeviceIdentity('a' * 24, 'b' * 24, 'c' * 24)
PROGRAM = ','.join(['2' * 96] * 7)
PROFILES = {'home': 22, 'sleep': 19, 'away': 17, 'custom': 23}
NOW = datetime(2026, 12, 5, 22, 9, 9, tzinfo=timezone.utc)


class MemoryStore:
    def __init__(self, pending=False):
        self.value = pending
        self.history = []
        self.fail = False
        self.hook = None

    async def load_pending(self):
        return self.value

    async def save_pending(self, value):
        if self.fail:
            raise OSError('synthetic storage error')
        self.value = value
        self.history.append(value)
        if self.hook:
            self.hook(value)


class FakeTransport:
    def __init__(self, store):
        self.store = store
        self.sent = []
        self.callback = None

    async def publish(self, session, topic, payload):
        assert self.store.value is True, 'journal not persisted before send'
        self.sent.append((session, topic, json.loads(payload)))
        if self.callback:
            self.callback(session)


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = MemoryStore()
        self.transport = FakeTransport(self.store)
        self.time = 0
        self.c = Controller(ID, self.transport, self.store, timeout=0.04, clock=lambda: self.time, now=lambda: NOW)
        await self.c.initialize()
        self.session = self.c.connected()
        self.seed()

    async def test_health_resets_uptime_and_expires_disconnects(self):
        self.time = 45
        self.assertEqual(self.c.health_summary()['uptime'], 45)
        self.c.disconnected(self.session)
        self.c.disconnected(self.session)
        self.assertIsNone(self.c.health_summary()['uptime'])
        self.c.connected()
        self.assertEqual(self.c.health_summary()['disconnects'], 1)
        self.time += 86400
        self.assertEqual(self.c.health_summary()['disconnects'], 0)

    def receive(self, data, *, action='telemetries', session=None, topic=None, retained=False):
        return self.c.receive(session or self.session, topic or ID.telemetry_topic, action, data, retained=retained)

    def receiver(self, **data):
        return self.receive({'endpoint': ID.endpoint, 'device': ID.receiver, **data})

    def control(self, **kwargs):
        self.receiver(
            **{'mode': 'manual', 'option': 'home', 'operationMode': 'heating', 'targetTemperature': 22, **kwargs}
        )

    def seed(self):
        self.control()
        self.receiver(
            pairState='connected',
            failState='false',
            combiState='off',
            openWindowState=False,
            rollback={},
            rollbackAt='',
            openWindowEnable=True,
            openWindowDuration=15,
        )
        self.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')
        self.receiver(schedule=PROGRAM, schedulePresetType=4)
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 23.8, 'humidity': 54.4})
        self.receive({'endpoint': ID.endpoint, 'childLock': False})

    async def test_ventilation_that_began_in_station_mode_stays_visible(self):
        """Every entity became unavailable until the window was closed."""
        for mode in ('station', 'auto'):
            for window in (True, False):
                with self.subTest(mode, window=window):
                    back = {'mode': mode, 'option': 'home'}
                    self.control(
                        mode='ventilation', rollback=back, rollbackAt='2026-12-05T22:24:00.000Z', openWindowState=window
                    )
                    snap = self.c.snapshot()
                    self.assertEqual((snap.mode, dict(snap.rollback)), ('ventilation', back))
                    # The thermostat goes back by itself; going back to these modes was never tested.
                    self.assertFalse(p.can_stop_ventilation(snap))
                    for operation, parameters in (('ventilation_off', {}), ('manual', {'profile': 'home'})):
                        with self.assertRaises(ValueError):
                            await self.c.execute(operation, **parameters)
                    self.control(mode=mode, rollback={}, rollbackAt='', openWindowState=False)
                    self.assertEqual(self.c.snapshot().mode, mode)
        for back in ({'mode': 'ventilation', 'option': 'home'}, {'mode': 'x', 'option': 'home'}, {'mode': 'station'}):
            self.control(mode='ventilation', rollback=back, rollbackAt='2026-12-05T22:24:00.000Z')
            self.assertIsNone(self.c.snapshot())
        self.assertEqual(self.transport.sent, [])

    async def test_snapshot_reuse_invalidation_and_freshness(self):
        before = self.c.snapshot()
        self.assertIsNotNone(before)
        for _ in range(100):
            self.assertIs(self.c.snapshot(), before)
        self.receiver(openWindowDuration=30)
        changed = self.c.snapshot()
        self.assertIsNot(changed, before)
        self.assertEqual(changed.open_window_duration, 30)
        self.assertEqual(before.open_window_duration, 15)
        self.assertIs(self.c.snapshot(), changed)
        # Keepalive keeps change-reported control state valid.
        self.time = 301
        self.c.touch(self.session)
        self.assertIs(self.c.snapshot(), changed)
        self.assertTrue(self.c.diagnostics()['live_ready'])
        # A silent session (no packet or ping) is not live.
        self.time = 301 + self.c.stale_after + 1
        self.assertIsNone(self.c.snapshot())
        self.assertFalse(self.c.diagnostics()['live_ready'])

    async def test_rejected_device_only_node_cannot_mutate_sensors(self):
        before = self.c.snapshot()
        self.assertFalse(
            self.receive(
                {'endpoint': ID.endpoint, 'device': ID.node, 'childLock': True, 'rssi': -10, 'powerSource': 'adapter'}
            )
        )
        self.assertIs(self.c.snapshot(), before)
        self.assertFalse(self.c.snapshot().child_lock)
        self.assertNotIn('rssi', self.c.live.sensors)
        self.assertNotIn('powerSource', self.c.live.sensors)
        self.assertTrue(self.receive({'endpoint': ID.endpoint, 'childLock': True}))
        self.assertTrue(self.c.snapshot().child_lock)

    async def test_cached_snapshot_cleared_by_incoherent_telemetry(self):
        self.assertIsNotNone(self.c.snapshot())
        self.receiver(rollbackAt='0001-01-01T00:00:00+23:59')
        self.assertIsNone(self.c.snapshot())
        self.receiver(rollbackAt='')
        self.assertIsNotNone(self.c.snapshot())
        self.receive({'targetTemperatures': {'home': 22}}, action='deviceSetTemp')
        self.assertIsNone(self.c.snapshot())
        self.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')
        self.assertIsNotNone(self.c.snapshot())

    async def test_live_readiness_and_child_lock(self):
        self.assertEqual(self.c.snapshot().target, 22)
        self.assertFalse(self.c.snapshot().child_lock)
        self.receive({'endpoint': ID.endpoint, 'childLock': True})
        self.assertTrue(self.c.snapshot().child_lock)
        self.receive({'endpoint': ID.endpoint, 'childLock': 1})
        self.assertIsNone(self.c.snapshot().child_lock)
        self.assertEqual(self.transport.sent, [])

    async def test_default_does_not_write_on_connection(self):
        self.receiver(openWindowDuration=30)
        self.assertEqual(self.c.snapshot().open_window_duration, 30)
        self.assertIsNone(self.c.health_summary()['last_confirmed_at'])
        self.assertIsNone(self.c.health_summary()['latency_ms'])
        self.assertEqual(self.transport.sent, [])
        self.assertEqual(self.store.history, [])

    async def test_duration_confirmed(self):
        self.transport.callback = lambda _: self.receiver(openWindowDuration=30)
        r = await self.c.execute('window_duration', minutes=30)
        self.assertEqual(r.result, 'confirmed')
        self.assertEqual(self.store.history, [True, False])
        self.assertEqual(self.transport.sent[0][2], {'action': 'updates', 'updates': {'openWindowDuration': 30}})
        self.assertEqual(self.transport.sent[0][1], ID.control_topic)
        self.assertIsNotNone(self.c.health_summary()['last_confirmed_at'])
        self.assertEqual(self.c.health_summary()['latency_ms'], 0)
        self.assertEqual(self.c.snapshot().open_window_duration, 30)

    async def test_pid_window_confirmed_by_echo(self):
        combi = {'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        self.receiver(combiSettings=combi)
        self.transport.callback = lambda _: self.receiver(combiSettings={**combi, 'pidWindowLow': 0.3})
        r = await self.c.execute('pid_window', low=0.3, high=0.2)
        self.assertEqual(r.result, 'confirmed')
        self.assertEqual(
            self.transport.sent[0][2],
            {
                'action': 'updates',
                'updates': {
                    'combiSettings': {'heating': True, 'cooling': False, 'pidWindowLow': 0.3, 'pidWindowHigh': 0.2}
                },
            },
        )
        self.assertEqual(self.store.history, [True, False])
        self.assertEqual((await self.c.execute('pid_window', low=0.3, high=0.2)).result, 'already_set')
        self.assertEqual(len(self.transport.sent), 1)

    async def test_child_lock_is_read_only(self):
        for value in (True, False, 'off'):
            with self.assertRaises(ValueError):
                await self.c.execute('child_lock', enabled=value)
        self.assertEqual(self.transport.sent, [])

    async def test_pid_window_without_echo_is_uncertain(self):
        self.receiver(combiSettings={'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        with self.assertRaises(UncertainWrite):
            await self.c.execute('pid_window', low=0.3, high=0.2)
        self.assertTrue(self.store.value)  # write review flagged, no retry
        self.assertEqual(len(self.transport.sent), 1)

    async def test_pid_window_setback_sent_after_uncertain_write(self):
        combi = {'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        self.receiver(combiSettings=combi)
        self.c.auto_reconcile = True  # as in HA (ha_runtime)
        with self.assertRaises(UncertainWrite):
            await self.c.execute('pid_window', low=0.3, high=0.2)
        # No fresh device report yet: the cached state may be stale, so writes stay blocked.
        self.assertTrue(self.c.review_required)
        self.assertFalse(self.c.writable)
        with self.assertRaises(Unavailable):
            await self.c.execute('pid_window', low=0.2, high=0.2)
        self.time += 1  # the receiver reports after the failed write
        self.receiver(combiSettings=combi)
        self.assertFalse(self.c.review_required)
        self.assertTrue(self.c.writable)
        # The fresh report shows the old band, so the set-back is already in place.
        self.assertEqual((await self.c.execute('pid_window', low=0.2, high=0.2)).result, 'already_set')
        self.assertEqual(len(self.transport.sent), 1)
        self.assertFalse(self.c.pending)

    async def test_disk_pending_is_writable_with_live_state_in_auto_mode(self):
        # Pending carried over a restart: the new session's live state is fresh.
        self.c.auto_reconcile = True
        self.c.pending = True
        self.assertFalse(self.c.review_required)
        self.assertTrue(self.c.writable)
        self.c.auto_reconcile = False
        self.assertTrue(self.c.review_required)
        self.assertFalse(self.c.writable)

    async def test_pid_window_echo_with_flipped_heating_not_confirmed(self):
        combi = {'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        self.receiver(combiSettings=combi)
        self.transport.callback = lambda _: self.receiver(
            combiSettings={**combi, 'heating': False, 'pidWindowLow': 0.3}
        )
        with self.assertRaises(UncertainWrite):
            await self.c.execute('pid_window', low=0.3, high=0.2)

    async def test_pid_window_whole_numbers_sent_as_float(self):
        self.receiver(combiSettings={'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        with self.assertRaises(UncertainWrite):
            await self.c.execute('pid_window', low=1, high=0.2)
        self.assertIs(type(self.transport.sent[0][2]['updates']['combiSettings']['pidWindowLow']), float)

    async def test_pid_window_cooling_from_startup_settings(self):
        # Like the real device: telemetry reports heating and the band, not cooling.
        self.receiver(combiSettings={'heating': True, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        self.c.combi_fallback = lambda: {'heating': False, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        self.transport.callback = lambda _: self.receiver(
            combiSettings={'heating': True, 'pidWindowLow': 0.3, 'pidWindowHigh': 0.2}
        )
        self.assertEqual((await self.c.execute('pid_window', low=0.3, high=0.2)).result, 'confirmed')
        self.assertEqual(
            self.transport.sent[0][2]['updates']['combiSettings'],
            {'heating': True, 'cooling': False, 'pidWindowLow': 0.3, 'pidWindowHigh': 0.2},
        )

    async def test_pid_window_not_sent_when_heating_changes_before_send(self):
        self.receiver(combiSettings={'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        self.store.hook = lambda v: v and self.receiver(combiSettings={'heating': False})
        with self.assertRaises(StaleState):
            await self.c.execute('pid_window', low=0.3, high=0.2)
        self.assertEqual(self.transport.sent, [])

    async def test_pid_window_bad_later_flag_is_forgotten(self):
        self.receiver(combiSettings={'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        self.receiver(combiSettings={'heating': 'false'})
        with self.assertRaises(ValueError):
            await self.c.execute('pid_window', low=0.3, high=0.2)
        self.assertEqual(self.transport.sent, [])

    async def test_pid_window_needs_reported_settings_and_valid_band(self):
        with self.assertRaises(ValueError):
            await self.c.execute('pid_window', low=0.3, high=0.2)
        self.receiver(combiSettings={'heating': True, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2})
        with self.assertRaises(ValueError):
            await self.c.execute('pid_window', low=0.3, high=0.2)  # cooling unknown
        self.receiver(combiSettings={'cooling': False})
        for low, high in ((0, 0.2), (0.25, 0.2), (1.1, 0.2), (True, 0.2), (0.3, float('nan'))):
            with self.assertRaises(ValueError):
                await self.c.execute('pid_window', low=low, high=high)
        self.assertEqual(self.transport.sent, [])

    async def test_noop_sends_nothing(self):
        self.assertEqual((await self.c.execute('window_duration', minutes=15)).result, 'already_set')
        self.assertEqual(self.transport.sent, [])
        self.assertEqual(self.store.history, [])

    async def test_manual_requires_two_echoes(self):
        def reply(_):
            self.control(option='sleep', targetTemperature=19)
            self.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')

        self.transport.callback = reply
        self.assertEqual((await self.c.execute('manual', profile='sleep')).result, 'confirmed')
        self.assertEqual(self.c.snapshot().option, 'sleep')

    async def test_missing_second_echo(self):
        self.transport.callback = lambda _: self.control(option='sleep', targetTemperature=19)
        with self.assertRaises(UncertainWrite):
            await self.c.execute('manual', profile='sleep')
        self.assertTrue(self.store.value)
        with self.assertRaises(Unavailable):
            await self.c.execute('manual', profile='sleep')
        self.assertEqual(len(self.transport.sent), 1)

    async def test_profiles(self):
        def reply(_):
            self.control()
            self.receive({'targetTemperatures': {**PROFILES, 'sleep': 19.2}}, action='deviceSetTemp')

        self.transport.callback = reply
        self.assertEqual((await self.c.execute('temperature', profile='sleep', value=19.2)).result, 'confirmed')
        self.assertAlmostEqual(self.c.snapshot().profiles['sleep'], 19.2)

    async def test_program_in_one_command(self):
        changed = p.WeeklyProgram.decode(PROGRAM).edit_slot(6, 95, 'custom').edit_slot(0, 0, 'away').encode()
        self.transport.callback = lambda _: self.receiver(schedule=changed, schedulePresetType=4)
        self.assertEqual((await self.c.execute('program', schedule=changed)).result, 'confirmed')
        self.assertEqual(self.c.snapshot().program.encode(), changed)
        self.assertEqual(len(self.transport.sent), 1)

    async def test_ventilation_on_off(self):
        def start(_):
            self.control(mode='ventilation')
            self.receiver(
                rollback={'mode': 'manual', 'option': 'home'},
                rollbackAt='2026-12-05T22:24:00.000Z',
                openWindowState=False,
            )

        # The real mode/rollback echo is in one packet. A split control-only
        # report must not falsely confirm the activation.
        self.transport.callback = lambda _: self.control(
            mode='ventilation',
            rollback={'mode': 'manual', 'option': 'home'},
            rollbackAt='2026-12-05T22:24:00.000Z',
            openWindowState=False,
        )
        r = await self.c.execute('ventilation_on')
        self.assertEqual(r.result, 'confirmed')
        self.assertEqual(r.timer_delta_seconds, -9)
        self.assertEqual(self.c.live.ventilation_estimate, '2026-12-05T22:24:09.000Z')
        self.transport.callback = lambda _: self.control(openWindowState=False, rollback={}, rollbackAt='')
        self.assertEqual((await self.c.execute('ventilation_off')).result, 'confirmed')
        self.assertEqual(self.c.snapshot().mode, 'manual')
        self.assertIsNone(self.c.live.ventilation_estimate)
        self.assertEqual(self.c.snapshot().open_window_duration, 15)

    async def test_ventilation_estimate_is_bound_to_the_confirmed_timer(self):
        self.c.now = lambda: datetime(2026, 12, 25, 11, 59, 19, tzinfo=timezone.utc)
        echo = '2026-12-25T12:16:00Z'
        self.transport.callback = lambda _: self.control(
            mode='ventilation', rollback={'mode': 'manual', 'option': 'home'}, rollbackAt=echo
        )
        result = await self.c.execute('ventilation_on')
        self.assertEqual(result.timer_delta_seconds, 101)
        self.assertEqual(self.c.snapshot().rollback_at, echo)
        self.receiver(rollbackAt=echo)
        self.assertEqual(self.c.live.ventilation_estimate, '2026-12-25T12:14:19.000Z')
        self.receiver(rollbackAt='2026-12-25T12:20:00Z')
        self.assertIsNone(self.c.live.ventilation_estimate)
        self.receiver(rollbackAt=echo)
        self.assertIsNone(self.c.live.ventilation_estimate)

    async def test_fast_boot_clock_adjusts_only_the_wire_deadline(self):
        self.c.now = lambda: datetime(2026, 12, 25, 12, 25, 23, tzinfo=timezone.utc)
        self.c.ventilation_offset = lambda now: 22
        self.transport.callback = lambda _: self.control(
            mode='ventilation', rollback={'mode': 'manual', 'option': 'home'}, rollbackAt='2026-12-25T12:41:36Z'
        )
        await self.c.execute('ventilation_on')
        wire = self.transport.sent[-1][2]['updates']
        self.assertEqual(wire['rollbackAt'], '2026-12-25T12:40:45.000Z')
        self.assertNotIn('ha_end', wire)
        self.assertEqual(self.c.live.ventilation_estimate, '2026-12-25T12:40:23.000Z')
        self.control(rollback={}, rollbackAt='')
        self.assertIsNone(self.c.live.ventilation_estimate)

    async def test_ventilation_estimate_lost_on_reconnect(self):
        self.transport.callback = lambda _: self.control(
            mode='ventilation', rollback={'mode': 'manual', 'option': 'home'}, rollbackAt='2026-12-05T22:24:00Z'
        )
        await self.c.execute('ventilation_on')
        self.assertIsNotNone(self.c.live.ventilation_estimate)
        self.c.disconnected(self.session)
        self.c.connected()
        self.assertIsNone(self.c.live.ventilation_estimate)

    async def test_wrong_session_retained_foreign_topic_and_id(self):
        def reply(_):
            self.receive({'endpoint': ID.endpoint, 'openWindowDuration': 30}, session='old')
            self.receive({'endpoint': ID.endpoint, 'openWindowDuration': 30}, retained=True)
            self.receive({'endpoint': ID.endpoint, 'openWindowDuration': 30}, topic='/other')
            self.receive({'endpoint': 'd' * 24, 'openWindowDuration': 30})

        self.transport.callback = reply
        with self.assertRaises(UncertainWrite):
            await self.c.execute('window_duration', minutes=30)
        self.assertTrue(self.store.value)
        self.assertEqual(self.c.snapshot().open_window_duration, 15)

    async def test_mismatched_latest_state_not_confirmed(self):
        def reply(_):
            self.receiver(openWindowDuration=30)
            self.receiver(openWindowDuration=15)

        self.transport.callback = reply
        with self.assertRaises(UncertainWrite):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.c.snapshot().open_window_duration, 15)

    async def test_disconnect_no_retry(self):
        self.transport.callback = lambda s: self.c.disconnected(s)
        with self.assertRaises(UncertainWrite):
            await self.c.execute('window_duration', minutes=30)
        self.assertIsNone(self.c.snapshot())
        self.session = self.c.connected()
        self.seed()
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(len(self.transport.sent), 1)
        await self.c.reconcile()
        self.assertFalse(self.store.value)
        self.assertEqual(len(self.transport.sent), 1)

    async def test_pending_survives_controller_restart(self):
        with self.assertRaises(UncertainWrite):
            await self.c.execute('window_duration', minutes=30)
        self.c = Controller(ID, self.transport, self.store, timeout=0.04)
        await self.c.initialize()
        self.session = self.c.connected()
        self.seed()
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(len(self.transport.sent), 1)

    async def test_cancel_leaves_pending(self):
        task = asyncio.create_task(self.c.execute('window_duration', minutes=30))
        await asyncio.sleep(0)
        self.assertTrue(self.store.value)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.c.pending)
        self.assertTrue(self.store.value)

    async def test_store_error_blocks_send(self):
        self.store.fail = True
        # Nothing was sent; the marker stays set because its file cannot be written.
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])
        self.assertTrue(self.c.pending)

    async def test_state_change_while_persisting(self):
        self.store.hook = lambda value: self.receiver(openWindowDuration=45) if value else None
        with self.assertRaises(StaleState):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])
        # Nothing was sent, so nothing is left unconfirmed.
        self.assertEqual(self.store.history, [True, False])
        self.assertFalse(self.c.pending)

    async def test_partial_control_blocks_until_full(self):
        self.receiver(mode='schedule')
        self.assertIsNone(self.c.snapshot())
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.control(mode='schedule')
        self.assertIsNotNone(self.c.snapshot())

    async def test_fault_blocks_write(self):
        self.receiver(failState='true')
        self.assertIsNone(self.c.snapshot())
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])

    async def test_stale_connection_unavailable(self):
        self.time = 121
        self.assertIsNone(self.c.snapshot())
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])

    async def test_ping_keeps_control_and_silence_blocks_writes(self):
        self.time = 301
        self.c.touch(self.session)
        self.assertEqual(self.c.snapshot().target, 22)
        self.time = 301 + self.c.stale_after + 1
        self.assertIsNone(self.c.snapshot())
        self.assertIsNone(self.c.reading('temperature'))
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])
        self.c.touch(self.session)
        self.assertEqual(self.c.snapshot().target, 22)

    async def test_room_reading_expires_without_blocking_control(self):
        self.time = self.c.telemetry_stale_after + 1
        self.c.touch(self.session)
        self.assertIsNone(self.c.reading('temperature'))
        self.assertIsNotNone(self.c.snapshot())
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 21.5})
        self.assertEqual(self.c.reading('temperature'), 21.5)

    async def test_invalid_or_foreign_room_measurement(self):
        self.receiver(temperature=12.0, humidity=20.0)
        self.assertEqual(self.c.live.sensors['temperature'], 23.8)
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': True})
        self.assertNotIn('temperature', self.c.live.sensors)
        self.receive({'endpoint': ID.endpoint, 'node': 'd' * 24, 'temperature': 21.1})
        self.assertIsNone(self.c.reading('temperature'))
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 21.1})
        self.assertEqual(self.c.reading('temperature'), 21.1)

    async def test_one_impossible_reading_does_not_take_the_controls_away(self):
        for key, value in (('humidity', 101), ('temperature', 85.0), ('temperature', None)):
            with self.subTest(key, value=value):
                self.receive(
                    {'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 21.1, 'humidity': 50, key: value}
                )
                self.assertIsNone(self.c.reading(key))  # not shown
                self.assertIsNotNone(self.c.snapshot())  # but the heating stays under control
        self.transport.callback = lambda _: self.receiver(openWindowDuration=30)
        self.assertEqual((await self.c.execute('window_duration', minutes=30)).result, 'confirmed')

    async def test_a_thermostat_with_one_broken_sensor_can_still_be_controlled(self):
        self.c.disconnected(self.session)
        self.session = self.c.connected()
        self.control()
        self.receiver(
            pairState='connected',
            failState='false',
            combiState='off',
            openWindowState=False,
            rollback={},
            rollbackAt='',
            openWindowEnable=True,
            openWindowDuration=15,
            schedule=PROGRAM,
            schedulePresetType=4,
        )
        self.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 85, 'humidity': 101})
        self.assertIsNone(self.c.snapshot())  # nothing usable from the thermostat yet
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 21.1, 'humidity': 101})
        self.assertIsNotNone(self.c.snapshot())

    async def test_new_session_needs_control_echo(self):
        self.c.disconnected(self.session)
        self.session = self.c.connected()
        self.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 24, 'humidity': 55})
        self.assertIsNone(self.c.snapshot())
        self.assertEqual(self.c.reading('temperature'), 24)

    async def test_review_race_keeps_pending_marker(self):
        self.c.pending = self.store.value = True
        self.store.hook = lambda value: self.receiver(openWindowDuration=45) if not value else None
        with self.assertRaises(Unavailable):
            await self.c.reconcile()
        self.assertTrue(self.c.pending)
        self.assertTrue(self.store.value)
        self.assertEqual(self.transport.sent, [])
        self.store.hook = None
        await self.c.reconcile()
        self.assertFalse(self.c.pending)
        self.assertFalse(self.store.value)

    async def test_review_race_on_a_full_disk_stays_unconfirmed(self):
        self.c.pending = self.store.value = True

        def change(value):
            if value is False:
                self.receiver(openWindowDuration=30)
                self.store.fail = True

        self.store.hook = change
        with self.assertLogs('custom_components.cosa_local', 'ERROR'), self.assertRaises(Unavailable):
            await self.c.reconcile()
        self.assertTrue(self.c.pending)

    async def test_review_that_is_cancelled_is_finished(self):
        self.c.pending = self.store.value = True
        started, release = asyncio.Event(), asyncio.Event()
        save = self.store.save_pending

        async def slow(value):
            started.set()
            await release.wait()
            await save(value)

        self.store.save_pending = slow
        review = asyncio.create_task(self.c.reconcile())
        await started.wait()
        review.cancel()
        await asyncio.sleep(0)
        self.assertFalse(review.done())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await review
        self.assertFalse(self.c.pending or self.store.value)

    async def test_review_needs_live_state(self):
        self.c.disconnected(self.session)
        with self.assertRaises(Unavailable):
            await self.c.reconcile()
        self.assertIsNone(self.c.control_revision())

    async def test_marker_that_cannot_be_cleared_is_kept(self):
        c = Controller(ID, self.transport, self.store, timeout=0.04, auto_reconcile=True)
        self.store.value = True
        await c.initialize()
        self.c, self.session = c, c.connected()
        self.seed()
        self.store.fail = True
        with self.assertLogs('custom_components.cosa_local', 'ERROR'):
            await c.settle()
        self.assertTrue(c.pending and not c._lock.locked())
        self.store.fail = False
        await c.settle()
        self.assertFalse(c.pending or self.store.value)

    async def test_wrong_use_is_refused(self):
        with self.assertRaises(ValueError):
            Controller(ID, self.transport, self.store, timeout=0)
        with self.assertRaises(RuntimeError):
            await self.c.initialize()
        with self.assertRaises(ValueError):
            await Controller(ID, self.transport, MemoryStore('yes')).initialize()
        for revision in (None, 'short'):
            with self.assertRaises(ValueError):
                await self.c.apply_program_draft(revision, ['3' * 96] * 7)
        with self.assertRaises(ValueError):
            await self.c.apply_program_draft('0' * 64, ['9' * 96] * 7)

    async def test_program_of_another_kind_hides_the_state(self):
        for schedule, kind in ((PROGRAM, 7), (PROGRAM, None), ('2' * 10, 4)):
            self.seed()
            self.receiver(schedule=schedule, schedulePresetType=kind)
            self.assertIsNone(self.c.snapshot())

    async def test_review_noop_does_not_write_disk(self):
        await self.c.reconcile()
        self.assertEqual(self.store.history, [])

    async def test_reconnect_resets_live_state(self):
        old = self.session
        self.session = self.c.connected()
        self.assertIsNone(self.c.snapshot())
        self.c.disconnected(old)
        self.assertFalse(self.receive({'endpoint': ID.endpoint, 'openWindowDuration': 30}, session=old))
        self.seed()
        self.assertIsNotNone(self.c.snapshot())

    async def test_diagnostics_minimal(self):
        self.assertEqual(
            self.c.diagnostics(), {'initialized': True, 'connected': True, 'live_ready': True, 'pending_write': False}
        )

    async def test_no_raw_actions(self):
        for operation, params in [
            ('publish', {'topic': '/any', 'payload': {}}),
            ('window_duration', {'minutes': True}),
            ('window_detection', {'enabled': 1}),
            ('manual', {'profile': 'home', 'topic': '/any'}),
        ]:
            with self.assertRaises(ValueError):
                await self.c.execute(operation, **params)
        self.assertEqual(self.transport.sent, [])

    async def test_serialized_concurrent_writes(self):
        def reply(_):
            duration = self.transport.sent[-1][2]['updates']['openWindowDuration']
            self.receiver(openWindowDuration=duration)

        self.transport.callback = reply
        result = await asyncio.gather(
            self.c.execute('window_duration', minutes=30), self.c.execute('window_duration', minutes=45)
        )
        self.assertEqual([r.result for r in result], ['confirmed', 'confirmed'])
        self.assertEqual(self.store.history, [True, False, True, False])
        self.assertEqual(self.c.snapshot().open_window_duration, 45)

    async def test_review_required_and_writable(self):
        self.c.pending = True
        self.assertTrue(self.c.review_required)
        self.assertFalse(self.c.writable)
        self.assertTrue(self.c.diagnostics()['pending_write'])
        self.c.auto_reconcile = True
        self.assertFalse(self.c.review_required)
        self.assertTrue(self.c.writable)
        self.assertFalse(self.c.diagnostics()['pending_write'])
        self.assertTrue(self.c.pending)  # marker only cleared by the next command
        self.time = 10**6  # stale live state -> review again
        self.assertIsNone(self.c.snapshot())
        self.assertTrue(self.c.review_required)
        self.assertFalse(self.c.writable)

    async def test_auto_mode_clears_marker_on_next_command(self):
        self.c.pending = True
        self.store.value = True
        self.c.auto_reconcile = True
        self.transport.callback = lambda _: self.receiver(openWindowDuration=30)
        self.assertEqual((await self.c.execute('window_duration', minutes=30)).result, 'confirmed')
        self.assertFalse(self.c.pending)
        self.assertFalse(self.store.value)

    async def test_manual_mode_marker_still_blocks(self):
        self.c.pending = True
        self.store.value = True
        with self.assertRaises(Unavailable):
            await self.c.execute('window_duration', minutes=30)
        self.assertEqual(self.transport.sent, [])

    async def test_child_lock_change_does_not_abort_write(self):
        self.transport.callback = lambda _: (
            self.receive({'endpoint': ID.endpoint, 'childLock': True}),
            self.receiver(openWindowDuration=30),
        )
        self.assertEqual((await self.c.execute('window_duration', minutes=30)).result, 'confirmed')


if __name__ == '__main__':
    unittest.main()


class ChildLockEvidenceTests(unittest.TestCase):
    def test_logs_categories_at_debug_only(self):
        from custom_components.cosa_local.protocol_core import runtime as rt

        live = rt.LiveState(ID)

        def ev(data):
            return rt.p.Telemetry('s', 1, ID.telemetry_topic, 'telemetries', data)

        with self.assertLogs(rt._LOGGER, 'DEBUG') as logs:
            live.ingest(ev({'endpoint': ID.endpoint, 'device': ID.node, 'childLock': 1}))
            live.ingest(ev({'endpoint': ID.endpoint, 'childLock': True}))
        self.assertEqual([r.levelname for r in logs.records], ['DEBUG', 'DEBUG'])
        self.assertIn('ignored', logs.output[0])
        self.assertIn('type=int', logs.output[0])
        self.assertIn('device=node', logs.output[0])
        self.assertIn('accepted', logs.output[1])
        for line in logs.output:
            for secret in (ID.endpoint, ID.node, ID.receiver):
                self.assertNotIn(secret, line)
