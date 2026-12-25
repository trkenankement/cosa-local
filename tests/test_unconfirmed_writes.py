"""What releases an unconfirmed write, and how the thermostat is asked again."""

import asyncio
from datetime import datetime
import json
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.local_control import LocalControl
from custom_components.cosa_local.protocol_core import mqtt_wire as w
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable, UncertainWrite
from tests import test_local_auto as auto
from tests import test_runtime as fixture

ID, PROFILES, PROGRAM = fixture.ID, fixture.PROFILES, fixture.PROGRAM
SLEEP_WEEK = ['3' * 96] * 7


class ControllerCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.device = fixture.RuntimeTests()
        await self.device.asyncSetUp()
        self.c = self.device.c
        self.c.auto_reconcile = True  # as in Home Assistant

    async def unconfirmed(self, operation, **parameters):
        with self.assertRaises(UncertainWrite):
            await self.c.execute(operation, **parameters)
        self.assertTrue(self.c.review_required)

    def reconnect(self, **control):
        self.c.disconnected(self.device.session)
        self.device.session = self.c.connected()
        self.device.seed()
        self.device.control(**control)


class ReleaseTests(ControllerCase):
    async def test_mode_needs_a_control_report(self):
        await self.unconfirmed('manual', profile='away')
        self.device.receiver(combiState='on')
        self.device.receiver(rssi=-50, openWindowEnable=True)
        self.device.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')
        self.device.receiver(schedule=PROGRAM, schedulePresetType=4)
        self.device.receive({'endpoint': ID.endpoint, 'node': ID.node, 'temperature': 20, 'humidity': 50})
        self.assertTrue(self.c.review_required)
        with self.assertRaises(Unavailable):
            await self.c.execute('manual', profile='home')
        self.device.control(option='away', targetTemperature=17)
        self.assertFalse(self.c.review_required)
        self.assertEqual(self.c.snapshot().option, 'away')

    async def test_program_needs_a_program_report(self):
        with self.assertRaises(UncertainWrite):
            await self.c.execute('program', schedule=','.join(SLEEP_WEEK))
        self.device.control(option='sleep', targetTemperature=19)
        self.device.receiver(combiState='on')
        self.assertTrue(self.c.review_required)
        self.device.receiver(schedule=','.join(SLEEP_WEEK), schedulePresetType=4)
        self.assertFalse(self.c.review_required)

    async def test_setting_and_band_need_their_own_field(self):
        await self.unconfirmed('window_duration', minutes=30)
        self.device.control()
        self.device.receiver(openWindowEnable=False)
        self.assertTrue(self.c.review_required)
        self.device.receiver(openWindowDuration=30)
        self.assertFalse(self.c.review_required)
        band = {'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        self.device.receiver(combiSettings=band)
        await self.unconfirmed('pid_window', low=0.3, high=0.2)
        self.device.control()
        self.device.receiver(combiSettings={'heating': True})
        self.assertTrue(self.c.review_required)
        self.device.receiver(combiSettings={**band, 'pidWindowLow': 0.3})
        self.assertFalse(self.c.review_required)

    async def test_temperature_needs_a_report_of_that_profile(self):
        # Active profile: a coherent target states it.
        await self.unconfirmed('temperature', profile='home', value=21)
        self.device.control()
        self.assertFalse(self.c.review_required)
        # Another profile: the target says nothing about it.
        await self.unconfirmed('temperature', profile='sleep', value=18)
        self.device.control()
        self.assertTrue(self.c.review_required)
        self.device.receive({'targetTemperatures': {**PROFILES, 'sleep': 18}}, action='deviceSetTemp')
        self.assertFalse(self.c.review_required)

    async def test_ventilation_needs_mode_and_end_time(self):
        await self.unconfirmed('ventilation_on')
        self.device.control()
        self.assertTrue(self.c.review_required)
        self.device.receiver(rollback={}, rollbackAt='')
        self.assertFalse(self.c.review_required)

    async def test_new_session_with_full_state_releases(self):
        await self.unconfirmed('manual', profile='away')
        self.assertTrue(self.c.needs_new_session)
        self.c.disconnected(self.device.session)
        self.device.session = self.c.connected()
        self.assertTrue(self.c.review_required)  # connected, but nothing reported yet
        self.assertFalse(self.c.needs_new_session)  # give it time
        self.device.time += self.c.SETTLE_SECONDS + 1
        self.assertTrue(self.c.needs_new_session)
        self.device.seed()
        self.assertFalse(self.c.review_required)

    async def test_running_command_is_not_unconfirmed_yet(self):
        seen = []

        def answer(_):
            seen.append((self.c.pending, self.c.review_required, self.c.needs_new_session))
            self.device.receiver(openWindowDuration=30)

        self.device.transport.callback = answer
        await self.c.execute('window_duration', minutes=30)
        self.assertEqual(seen, [(True, False, False)])

    async def test_settled_write_does_not_stay_on_disk(self):
        await self.unconfirmed('manual', profile='away')
        await self.c.settle()
        self.assertTrue(self.device.store.value)
        self.device.control()
        await self.c.settle()
        self.assertFalse(self.device.store.value)
        self.assertFalse(self.c.pending)

    async def test_settling_never_waits_for_a_queued_command(self):
        # The packet loop settles. Behind a queued command it would wait for a
        # confirmation that only the packet loop itself can deliver.
        await self.unconfirmed('manual', profile='away')
        await self.c._lock.acquire()
        queued = asyncio.create_task(self.c.execute('window_duration', minutes=30))
        await asyncio.sleep(0)
        self.device.control()
        self.c._lock.release()  # free, but already promised to the queued command
        sent = len(self.device.transport.sent)
        await self.c.settle()
        self.assertFalse(queued.done())
        async with asyncio.timeout(2):
            while len(self.device.transport.sent) == sent:
                await asyncio.sleep(0)
        self.device.receiver(openWindowDuration=30)
        self.assertEqual((await queued).result, 'confirmed')

    async def test_confirmed_but_marker_not_cleared_is_no_lock(self):
        def answer(_):
            self.device.store.fail = True
            self.device.receiver(openWindowDuration=30)

        self.device.transport.callback = answer
        with self.assertRaises(UncertainWrite):
            await self.c.execute('window_duration', minutes=30)
        self.assertFalse(self.c.review_required)
        self.device.store.fail = False
        await self.c.settle()
        self.assertFalse(self.device.store.value)

    async def test_unknown_startup_settings(self):
        self.assertEqual(self.c.startup_unknown('manual'), frozenset())
        await self.unconfirmed('manual', profile='away')
        self.assertEqual(self.c.startup_unknown('manual'), p.CONTROL_FIELDS)
        self.device.control()
        self.assertEqual(self.c.startup_unknown('manual'), frozenset())
        await self.c.settle()
        # A marker from disk alone: no command of ours is known to be unconfirmed.
        self.c.pending = True
        self.assertEqual(self.c.startup_unknown('manual'), frozenset())

    async def test_active_profile_is_unknown_after_a_program_in_weekly_mode(self):
        self.assertEqual(
            (await self.c.apply_program_draft(self.c.program_revision(), SLEEP_WEEK))['result'], 'interrupted'
        )
        self.assertEqual(self.c.startup_unknown('manual'), {'schedule'})
        self.assertEqual(self.c.startup_unknown('schedule'), {'schedule', 'option', 'targetTemperature'})

    async def test_reports_before_the_answer_do_not_release(self):
        # The device reports its old state while our command is on its way.
        self.device.transport.callback = lambda _: self.device.control()
        await self.unconfirmed('manual', profile='away')

    async def test_partial_control_report_does_not_release(self):
        await self.unconfirmed('manual', profile='away')
        self.device.receiver(mode='manual', option='home')  # unchanged, but not the whole state
        self.assertIsNotNone(self.c.snapshot())
        self.assertTrue(self.c.review_required)


class WaitingServiceCallTests(ControllerCase):
    """A39: a service call made while our own program save is running."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.runtime = EntryRuntime(
            SimpleNamespace(controller=self.c, connection_status=lambda: {}, expire_pairing=lambda: None), 'device'
        )
        self.device.control(mode='schedule')
        self.sent, self.after_program = [], lambda: None
        loop = asyncio.get_running_loop()
        self.device.transport.callback = lambda session: loop.call_later(0.005, self.answer, session)

    def answer(self, _):
        updates = self.device.transport.sent[-1][2]['updates']
        self.sent.append(sorted(updates))
        if 'schedule' in updates:
            self.device.receiver(schedule=updates['schedule'], schedulePresetType=4)
            self.after_program()
        elif 'openWindowDuration' in updates:
            self.device.receiver(openWindowDuration=updates['openWindowDuration'])

    async def save_and_call(self):
        save = asyncio.create_task(self.c.apply_program_draft(self.c.program_revision(), SLEEP_WEEK))
        await asyncio.sleep(0)
        self.assertTrue(self.c._lock.locked())
        call = asyncio.create_task(self.runtime.execute('window_duration', minutes=30))
        self.assertEqual((await save)['result'], 'confirmed')
        return await call

    async def test_is_carried_out(self):
        self.assertEqual((await self.save_and_call()).result, 'confirmed')
        self.assertEqual(self.c.snapshot().open_window_duration, 30)

    async def test_running_slot_may_follow_the_program(self):
        self.after_program = lambda: self.device.control(mode='schedule', option='sleep', targetTemperature=19)
        self.assertEqual((await self.save_and_call()).result, 'confirmed')

    async def test_other_changes_refuse_it(self):
        def reconnect():
            self.c.disconnected(self.device.session)
            self.device.session = self.c.connected()
            self.device.seed()
            self.device.control(mode='schedule')
            self.device.receiver(schedule=','.join(SLEEP_WEEK), schedulePresetType=4)

        changes = {
            'mode': lambda: self.device.control(option='sleep', targetTemperature=19),
            'profile not in the program': lambda: self.device.control(
                mode='schedule', option='away', targetTemperature=17
            ),
            'temperature': lambda: self.device.receive(
                {'targetTemperatures': {**PROFILES, 'away': 16}}, action='deviceSetTemp'
            ),
            'duration': lambda: self.device.receiver(openWindowDuration=45),
            'program': lambda: self.device.receiver(schedule=','.join(['4' * 96] * 7), schedulePresetType=4),
            'reconnection': reconnect,
        }
        for name, change in changes.items():
            with self.subTest(name):
                await self.asyncSetUp()
                store = self.device.store

                def once_confirmed(value, store=store, change=change):
                    if not value:
                        store.hook = None
                        change()

                store.hook = once_confirmed
                with self.assertRaises(StaleState):
                    await self.save_and_call()
                self.assertEqual(len(self.sent), 1)

    async def test_unconfirmed_save_refuses_it(self):
        self.device.transport.callback = None
        save = asyncio.create_task(self.c.apply_program_draft(self.c.program_revision(), SLEEP_WEEK))
        await asyncio.sleep(0)
        call = asyncio.create_task(self.runtime.execute('window_duration', minutes=30))
        self.assertEqual((await save)['result'], 'interrupted')
        with self.assertRaises(Unavailable):
            await call
        self.assertEqual(len(self.device.transport.sent), 1)

    async def test_the_guard_does_not_cross_a_save(self):
        # Its profile was chosen from the old program.
        save = asyncio.create_task(self.c.apply_program_draft(self.c.program_revision(), SLEEP_WEEK))
        await asyncio.sleep(0)
        guard = asyncio.create_task(self.runtime.guarded_manual('home', lambda: True))
        await save
        with self.assertRaises(StaleState):
            await guard


class TargetTests(ControllerCase):
    async def test_program_with_custom_changes_the_active_profile(self):
        self.device.receiver(schedule='5' + PROGRAM[1:], schedulePresetType=4)
        self.device.control(mode='schedule')

        def answer(_):
            self.device.receive({'targetTemperatures': {**PROFILES, 'home': 21.5}}, action='deviceSetTemp')
            self.device.control(mode='schedule', targetTemperature=21.5)

        self.device.transport.callback = answer
        self.assertEqual((await self.c.execute('manual_target', value=21.5)).result, 'confirmed')
        self.assertEqual(len(self.device.transport.sent), 1)
        self.assertNotIn('mode', self.device.transport.sent[0][2]['updates'])
        self.assertEqual((self.c.snapshot().mode, self.c.snapshot().target), ('schedule', 21.5))

    async def test_half_sent_target_is_not_reported_as_unsent(self):
        def answer(_):
            self.device.receive({'targetTemperatures': {**PROFILES, 'custom': 21.5}}, action='deviceSetTemp')
            self.device.control()
            self.device.store.hook = lambda value: self.device.receiver(openWindowDuration=45) if value else None

        self.device.transport.callback = answer
        with self.assertRaises(UncertainWrite):
            await self.c.execute('manual_target', value=21.5)
        self.assertEqual(len(self.device.transport.sent), 1)


class Thermostat:
    """Device side of the real TLS connection; it obeys the startup settings."""

    TOPICS = (ID.control_topic, '/remote/' + ID.endpoint, '/device/' + ID.receiver, '/subscription/' + ID.receiver)

    def __init__(self, case, *, reports_first=True):
        self.case, self.reports_first = case, reports_first
        self.mode, self.option = 'manual', 'home'
        self.configs, self.commands, self.actions = [], [], []
        self.answers = True

    async def connect(self):
        self.reader, self.writer, _ = await self.case.connect()
        body = b'\0\1' + b''.join(w.text_field(topic) + b'\0' for topic in self.TOPICS)
        self.writer.write(w.packet(0x82, body))
        self.task = asyncio.create_task(self.run())
        if self.reports_first:
            self.report()

    def publish(self, topic, message):
        self.writer.write(w.publish_packet(topic, json.dumps(message).encode()))

    def telemetry(self, **fields):
        self.publish(ID.telemetry_topic, {'action': 'telemetries', 'telemetries': {'endpoint': ID.endpoint, **fields}})

    def control(self):
        self.telemetry(
            mode=self.mode,
            option=self.option,
            operationMode='heating',
            targetTemperature=PROFILES[self.option],
            rollback={},
            rollbackAt='',
            openWindowState=False,
        )

    def report(self):
        self.control()
        self.telemetry(
            openWindowEnable=True,
            openWindowDuration=15,
            combiState='off',
            pairState='connected',
            failState='false',
            combiSettings={'heating': True, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2},
            schedule=PROGRAM,
            schedulePresetType=4,
        )
        self.publish(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        self.publish('/node/' + ID.endpoint, {'action': 'nodeSetup', 'node': auto.NODE_REQ})
        self.telemetry(node=ID.node, temperature=21.4, humidity=50.0)

    async def run(self):
        while True:
            head, body = await w.read_packet(self.reader)
            if head >> 4 != 3:
                continue
            message = json.loads(w.parse_publish(head, body)[1])
            self.actions.append(message['action'])
            if message['action'] == 'config':
                self.configs.append(message['endpoint'])
                self.apply(message['endpoint'])
                if not self.reports_first:
                    self.report()
            elif message['action'] == 'updates':
                self.commands.append(message['updates'])
                self.apply(message['updates'])
                if self.answers:
                    self.control()
                    self.publish(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})

    def apply(self, settings):
        self.mode, self.option = settings.get('mode', self.mode), settings.get('option', self.option)


class ResyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.case = auto.AutoTransportTests('recv')
        await self.case.asyncSetUp()
        self.addCleanup(self.case.doCleanups)
        self.t, self.c = self.case.t, self.case.t.controller
        self.t.REPORT_FIRST_SECONDS = 0.4
        self.runtime = EntryRuntime(self.t, 'device', auto=self.case.auto)

    async def asyncTearDown(self):
        self.device.task.cancel()
        await asyncio.gather(self.device.task, return_exceptions=True)
        await self.case.asyncTearDown()

    async def ready(self):
        await self.wait(lambda: self.c.snapshot() is not None)

    async def wait(self, condition):
        async with asyncio.timeout(4):
            while not condition():
                await asyncio.sleep(0.01)

    async def start(self, **options):
        self.device = Thermostat(self.case, **options)
        await self.device.connect()
        await self.ready()

    async def lose_answer(self, operation, **parameters):
        self.device.answers = False
        with self.assertRaises(UncertainWrite):
            await self.runtime.execute(operation, **parameters)
        self.device.answers = True

    async def resync(self):
        session = self.c.session
        self.assertTrue(await self.runtime.resync())
        self.assertIsNone(self.c.session)
        await asyncio.wait({self.device.task}, timeout=2)
        self.assertTrue(self.device.task.done())  # the connection is closed
        await self.device.connect()
        await self.ready()
        self.assertNotEqual(self.c.session, session)
        self.assertFalse(self.c.review_required)

    async def test_startup_settings_do_not_undo_an_applied_write(self):
        await self.start()
        await self.lose_answer('manual', profile='away')
        self.assertEqual(self.case.state.endpoint['option'], 'home')  # what a normal start would send
        await self.resync()
        self.assertEqual(self.device.option, 'away')
        self.assertEqual(self.c.snapshot().option, 'away')
        # The device reported first, so its startup settings are complete and current.
        self.assertEqual((self.device.configs[-1]['mode'], self.device.configs[-1]['option']), ('manual', 'away'))
        self.assertEqual(self.device.configs[-1]['targetTemperature'], 17)
        self.assertEqual(len(self.device.commands), 1)

    async def test_device_that_waits_for_startup_settings(self):
        await self.start(reports_first=False)
        await self.lose_answer('manual', profile='away')
        await self.resync()
        self.assertEqual((self.device.option, self.c.snapshot().option), ('away', 'away'))
        config = self.device.configs[-1]
        self.assertFalse({'mode', 'option', 'targetTemperature'} & config.keys())
        self.assertEqual((config['homeTemperature'], config['operationMode']), (22, 'heating'))

    async def test_every_setting_can_be_left_out(self):
        await self.start(reports_first=False)
        await self.lose_answer('manual', profile='away')
        self.c._unreported, self.c._unconfirmed_session = p.SETTING_FIELDS, None
        self.device.task.cancel()
        self.device.writer.close()
        await self.wait(lambda: self.c.session is None)
        await self.device.connect()
        await self.ready()
        self.assertEqual(self.c.snapshot().option, 'away')
        config = self.device.configs[-1]
        self.assertEqual(config.keys() & p.SETTING_FIELDS, {'operationMode'})
        self.assertFalse(config['combiSettings'].keys() & set(p.BAND_FIELDS))
        await self.wait(lambda: not self.c.pending)  # settled, also on disk
        self.assertFalse(await self.case.pending.load_pending())

    async def test_normal_reconnection_is_unchanged(self):
        await self.start(reports_first=False)
        self.device.task.cancel()
        self.device.writer.close()
        await self.wait(lambda: self.c.session is None)
        started = asyncio.get_running_loop().time()
        self.t.REPORT_FIRST_SECONDS = 60
        await self.device.connect()
        await self.ready()
        self.assertLess(asyncio.get_running_loop().time() - started, 3)
        self.assertEqual(self.device.configs[-1]['option'], 'home')

    async def test_first_start_of_a_new_entry_sends_its_settings(self):
        # A new entry begins with the marker set, but nothing was ever written.
        self.c.pending = True
        await self.start(reports_first=False)
        self.assertEqual(self.device.configs[0]['option'], 'home')

    async def reconnect_silently(self):
        """After an unconfirmed write: connected, but nothing is reported yet."""
        await self.start()
        await self.lose_answer('manual', profile='away')
        self.assertTrue(await self.runtime.resync())
        await asyncio.wait({self.device.task}, timeout=2)
        report, self.device.report = self.device.report, lambda: None
        await self.device.connect()
        await self.wait(lambda: self.t._session is not None and self.t._session.report_until is not None)
        self.device.actions.clear()
        return report

    async def test_requests_wait_for_the_startup_settings(self):
        self.t.outdoor_temperature = lambda: 4.5
        await self.reconnect_silently()
        self.device.publish('/event/' + ID.endpoint, {'action': 'WeatherInfoRequest'})
        self.device.publish('/node/' + ID.endpoint, {'action': 'nodeSetup', 'node': auto.NODE_REQ})
        self.device.telemetry(node=ID.node, temperature=21.4, humidity=50.0)  # not sent again
        self.device.control()
        self.device.telemetry(
            openWindowEnable=True,
            openWindowDuration=15,
            combiState='off',
            pairState='connected',
            failState='false',
            schedule=PROGRAM,
            schedulePresetType=4,
        )
        self.device.publish(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        await self.ready()
        await self.wait(lambda: len(self.device.actions) >= 5)
        self.assertEqual(
            self.device.actions, ['config', 'configRelaySchedule', 'subscription', 'WeatherInfoResponse', 'nodeSetup']
        )

    async def test_waiting_messages_are_limited(self):
        for count, ends in ((self.t.MAX_WAITING, False), (self.t.MAX_WAITING + 1, True)):
            with self.subTest(count):
                await self.reconnect_silently()
                session = self.c.session
                for _ in range(count):
                    self.device.telemetry(node=ID.node, temperature=21.4, humidity=50.0)
                self.device.writer.write(w.packet(0xC0))
                await asyncio.sleep(0.2)
                self.assertEqual(self.c.session != session, ends)
                self.device.task.cancel()
                self.device.writer.close()
                await self.wait(lambda: self.c.session is None)
                self.c.pending, self.c._unreported = False, frozenset()

    async def test_packet_that_arrives_in_two_halves_around_the_deadline(self):
        report = await self.reconnect_silently()
        session = self.c.session
        packet = w.publish_packet(
            ID.telemetry_topic,
            json.dumps(
                {
                    'action': 'telemetries',
                    'telemetries': {'endpoint': ID.endpoint, 'openWindowEnable': True, 'openWindowDuration': 45},
                }
            ).encode(),
        )
        self.device.writer.write(packet[:20])
        await self.wait(lambda: 'config' in self.device.actions)
        self.device.writer.write(packet[20:])
        await self.wait(lambda: self.c.live.settings.get('openWindowDuration') == 45)
        report()
        await self.ready()
        self.assertEqual(self.c.session, session)

    async def test_resync_gives_a_new_session_time_to_report(self):
        report = await self.reconnect_silently()
        session = self.c.session
        self.assertTrue(await self.runtime.resync())
        self.assertEqual(self.c.session, session)
        report()
        await self.ready()
        self.assertFalse(self.c.review_required)

    async def test_not_needed_without_an_unconfirmed_write(self):
        await self.start()
        session = self.c.session
        self.assertFalse(await self.runtime.resync())
        self.assertEqual(self.c.session, session)

    async def test_entry_that_needs_approval_is_not_disconnected(self):
        await self.start()
        self.runtime.auto = None
        with self.assertRaises(Unavailable):
            await self.runtime.resync()
        self.assertIsNotNone(self.c.session)

    async def test_guard_does_not_take_a_resync_for_a_power_cut(self):
        await self.start()
        self.now = 0
        guard = LocalControl(self.runtime, SimpleNamespace(options={'manual_guard': True}), monotonic=lambda: self.now)
        noon = datetime(2026, 12, 7, 12, 0)

        async def tick():
            self.now += 100
            await guard.tick(noon)

        await tick()
        await self.lose_answer('schedule')
        await tick()  # still shows manual home; the lock keeps the guard quiet
        self.assertTrue(await self.runtime.resync())
        await tick()
        await asyncio.wait({self.device.task}, timeout=2)
        await self.device.connect()
        await self.ready()
        for _ in range(3):
            await tick()
        self.assertEqual((self.device.mode, self.c.snapshot().mode), ('schedule', 'schedule'))
        self.assertEqual(len(self.device.commands), 1)
        # A real power cut is still recognised: hold a profile, return in station mode.
        await self.runtime.execute('manual', profile='sleep')
        await tick()
        self.device.task.cancel()
        self.device.writer.close()
        await self.wait(lambda: self.c.session is None)
        self.device.mode = 'station'
        await self.device.connect()
        await self.ready()
        await tick()
        self.assertEqual((self.device.mode, self.device.option), ('manual', 'sleep'))
        self.assertEqual(len(self.device.commands), 3)


if __name__ == '__main__':
    unittest.main()
