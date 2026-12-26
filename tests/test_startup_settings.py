"""Startup settings after an unconfirmed write: real files, TLS and restarts.

The entry runs as Home Assistant creates it; the thermostat is the synthetic
one of the end-to-end tests, in every kind that is possible on the real device.
"""

import asyncio
from contextlib import suppress
import itertools
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest import mock

from custom_components.cosa_local.const import PHYSICAL
from custom_components.cosa_local.ha_runtime import create_runtime
from custom_components.cosa_local.private import create_entry_directory, entry_directory
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.bootstrap import fresh_template, import_bootstrap
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable, UncertainWrite
from custom_components.cosa_local.protocol_core.transport import LocalMQTT
from tests.e2e.device import Identity, SyntheticDevice
from tests.test_local_auto import NODE_REQ, bootstrap

SLEEP_WEEK = ','.join(['3' * 96] * 7)
MARKED, CLEAR = b'{"version":1,"pending":true}\n', b'{"version":1,"pending":false}\n'

# Every kind of command, with the state it is sent in.
WRITES = {
    'manual': ('manual', {'profile': 'away'}, None),
    'schedule': ('schedule', {}, None),
    'active temperature': ('temperature', {'profile': 'home', 'value': 20.7}, None),
    'other temperature': ('temperature', {'profile': 'sleep', 'value': 17.3}, None),
    'target': ('manual_target', {'value': 20.5}, None),
    'program in manual mode': ('program', {'schedule': SLEEP_WEEK}, None),
    'program in weekly mode': ('program', {'schedule': SLEEP_WEEK}, 'schedule'),
    'window detection': ('window_detection', {'enabled': False}, None),
    'window duration': ('window_duration', {'minutes': 30}, None),
    'band': ('pid_window', {'low': 0.4, 'high': 0.5}, None),
    'ventilation on': ('ventilation_on', {}, None),
    'ventilation off': ('ventilation_off', {}, 'ventilation'),
}
TEMPERATURES = ('active temperature', 'other temperature', 'target')
KINDS_OF_DEVICE = {
    'reports first': {'reports_first': True},
    'waits for config': {},
    'reports first, temperatures on request': {'reports_first': True, 'temperatures_on_request': True},
    'waits for config, temperatures on request': {'temperatures_on_request': True},
}


_ports = itertools.count(28800)


def unused_port():
    """A different one for each entry, also when they start at the same time."""
    while True:
        port = next(_ports)
        with socket.socket() as probe, suppress(OSError):
            probe.bind(('127.0.0.1', port))
            return port


class Home:
    """One entry on disk, its running integration and its thermostat."""

    def __init__(self, folder, *, file=True, **kind):
        self.config = Path(folder) / 'config'
        self.config.mkdir()
        self.template = import_bootstrap(bootstrap()) if file else fresh_template('Europe/Istanbul')
        self.kind, self.port = kind, unused_port()
        self.runtime = self.device = None

    async def start(self, mode=None):
        """First pairing; afterwards the thermostat holds "home" unless told otherwise."""
        from custom_components.cosa_local.device_store import DeviceStore

        token = create_entry_directory(str(self.config))
        self.path = entry_directory(str(self.config), token)
        DeviceStore(self.path).create(self.template, '127.0.0.1', port=self.port)
        await FilePendingStore(self.path).provision_new()
        self.data = {'kind': PHYSICAL, 'format': 3, 'storage': token}
        await self.load()
        self.runtime.open_pairing()
        self.device = SyntheticDevice('127.0.0.1', '127.0.0.1', Identity(**self.template['identity']), port=self.port)
        self.device.serial = NODE_REQ['serialNo']
        self.device.simulate_heating, self.device.obeys_config = False, True
        self.device.reply_delay, self.device.retry_seconds = 0.01, 0.05
        for option, value in self.kind.items():
            setattr(self.device, option, value)
        self.device.start()
        await self.ready()
        await asyncio.to_thread(self.device.set_mode, mode or 'manual', 'home')
        await self.wait(lambda: (self.path / 'state.json').exists(), 'the settings are not stored')
        await self.in_sync()

    async def load(self):
        self.runtime = await create_runtime(str(self.config), self.data, asyncio.to_thread)
        self.controller.timeout = 0.3

    @property
    def controller(self):
        return self.runtime.controller

    async def close(self):
        if self.device is not None:
            await asyncio.to_thread(self.device.stop)
        if self.runtime is not None:
            await self.runtime.close()

    async def crash_and_restart(self, change=None):
        """Power cut: only what is on disk at this moment survives."""
        files = {name: self.on_disk(name) for name in ('state.json', 'pending.json')}
        await self.runtime.close()
        for name, content in files.items():
            (self.path / name).write_bytes(content)
        if change is not None:
            change(self.path)
        self.device.received.clear()
        await self.load()

    async def lose_answer(self, write, *, applied=True):
        operation, parameters, _ = WRITES[write]
        self.device.drop_replies, self.device.drop_commands = applied, not applied
        try:
            await self.runtime.execute(operation, **parameters)
        except UncertainWrite:
            return
        finally:
            self.device.drop_replies = self.device.drop_commands = False
        raise AssertionError('the write was confirmed')

    async def wait(self, condition, what, timeout=8):
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                raise AssertionError(f'{what}; device log: {self.device.log[-3:] if self.device else None}')
            await asyncio.sleep(0.02)

    async def ready(self):
        await self.wait(lambda: self.runtime.snapshot() is not None, 'the entry stays unavailable')

    async def in_sync(self):
        """The lock is released and the entry shows what the device runs."""
        await self.ready()
        await self.wait(lambda: self.controller.writable, 'the lock stays')
        with suppress(AssertionError):
            await self.wait(lambda: self.shown() == self.running(), 'different', 2)
        if self.shown() != self.running():
            raise AssertionError(f'shown {self.shown()} but running {self.running()}')
        await self.wait(lambda: self.on_disk('pending.json') == CLEAR, 'the marker stays on disk')
        if 'unconfirmed' in json.loads(self.on_disk('state.json')):
            raise AssertionError('settled, but the names are still on disk')

    def on_disk(self, name):
        return (self.path / name).read_bytes()

    def stored(self):
        return json.loads(self.on_disk('state.json'))

    def shown(self):
        snap = self.runtime.snapshot()
        if snap is None:
            return None
        band = {**self.runtime.auto.combi_settings(), **(self.controller.live.combi or {})}
        return {
            'mode': snap.mode,
            'option': snap.option,
            'target': snap.target,
            'profiles': dict(snap.profiles),
            'program': list(snap.program.rows),
            'detection': snap.open_window_enabled,
            'duration': snap.open_window_duration,
            'rollback': dict(snap.rollback or {}),
            'band': (band['pidWindowLow'], band['pidWindowHigh']),
        }

    def running(self):
        device = self.device.thermostat
        control = device.control_fields()
        return {
            'mode': control['mode'],
            'option': control['option'],
            'target': control['targetTemperature'],
            'profiles': dict(device.profiles),
            'program': list(device.program),
            'detection': device.window_enabled,
            'duration': device.window_duration,
            'rollback': dict(device.rollback),
            'band': (device.pid_low, device.pid_high),
        }

    def configs(self):
        return [message['endpoint'] for message in list(self.device.received) if message['action'] == 'config']


class StartupCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            import cryptography  # noqa: F401  (ships with HA Core)
        except ImportError as exc:
            self.skipTest('cryptography not installed: ' + str(exc))
        for name, value in (('REPORT_FIRST_SECONDS', 0.3), ('COMPLETE_AFTER_SECONDS', 0.6)):
            patch = mock.patch.object(LocalMQTT, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)

    async def home(self, mode=None, **options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chmod(folder.name, 0o700)
        home = Home(folder.name, **options)
        self.addAsyncCleanup(home.close)
        await home.start(mode)
        return home

    async def for_every_write(self, scenario, **options):
        """All kinds of command at the same time, each in its own entry."""

        async def one(write):
            home = await self.home(WRITES[write][2], **options)
            await scenario(home, write)

        # The complete settings are the last resort, which only this device needs, and only after a
        # temperature. On a busy machine the others may take longer than the short time limit.
        needs_all = TEMPERATURES if options.get('temperatures_on_request') else ()
        failures = {}
        for writes, limit in (
            (needs_all, LocalMQTT.COMPLETE_AFTER_SECONDS),
            ([write for write in WRITES if write not in needs_all], 5),
        ):
            with mock.patch.object(LocalMQTT, 'COMPLETE_AFTER_SECONDS', limit):
                results = await asyncio.gather(*(one(write) for write in writes), return_exceptions=True)
            failures |= {
                w: f'{type(result).__name__}: {result}' for w, result in zip(writes, results) if result is not None
            }
        self.assertEqual(failures, {})


class UnconfirmedWriteTests(StartupCase):
    """The change that the device made must survive, the entry must come back."""

    def check(self, home, write, before):
        if home.device.temperatures_on_request and write in TEMPERATURES:
            return  # the complete settings were needed; they carry the last reported temperatures
        self.assertEqual(home.running(), before, write)

    async def test_restart(self):
        async def scenario(home, write):
            await home.lose_answer(write)
            before = home.running()
            await home.crash_and_restart()
            await home.in_sync()
            self.check(home, write, before)

        for name, kind in KINDS_OF_DEVICE.items():
            for file in (True, False):
                with self.subTest(device=name, bootstrap_file=file):
                    await self.for_every_write(scenario, file=file, **kind)

    async def test_resync(self):
        async def scenario(home, write):
            await home.lose_answer(write)
            before = home.running()
            commands = len(home.device.commands)
            self.assertTrue(await home.runtime.resync())
            await home.in_sync()
            self.check(home, write, before)
            self.assertEqual(len(home.device.commands), commands)  # nothing is sent again

        for name, kind in KINDS_OF_DEVICE.items():
            with self.subTest(device=name):
                await self.for_every_write(scenario, **kind)

    async def test_lost_command(self):
        async def scenario(home, write):
            before = home.running()
            await home.lose_answer(write, applied=False)
            await home.crash_and_restart()
            await home.in_sync()
            self.assertEqual(home.running(), before)

        for name in ('reports first', 'waits for config, temperatures on request'):
            with self.subTest(device=name):
                await self.for_every_write(scenario, **KINDS_OF_DEVICE[name])


class MarkerTests(StartupCase):
    async def test_marker_without_names_sends_everything_at_once(self):
        """First pairing, or a marker that names no settings."""
        for file in (True, False):
            with self.subTest(bootstrap_file=file):
                home = await self.home(file=file, temperatures_on_request=True)
                complete = set(home.configs()[0])

                def without_names(path):
                    state = json.loads((path / 'state.json').read_bytes())
                    (path / 'state.json').write_text(
                        json.dumps({key: state[key] for key in ('version', 'endpoint', 'node') if key in state})
                    )
                    (path / 'pending.json').write_bytes(MARKED)

                with mock.patch.object(LocalMQTT, 'REPORT_FIRST_SECONDS', 60):
                    await home.crash_and_restart(without_names)
                    await home.in_sync()
                self.assertEqual([set(config) for config in home.configs()], [complete])

    async def test_names_are_on_disk_before_the_command_is_sent(self):
        home = await self.home()
        seen = []

        def look(updates):
            seen.append((home.stored().get('unconfirmed'), home.on_disk('pending.json')))

        home.device.on_command = look
        await home.runtime.execute('window_duration', minutes=30)
        self.assertEqual(seen, [(['openWindowDuration'], MARKED)])
        self.assertNotIn('unconfirmed', home.stored())
        self.assertEqual(home.on_disk('pending.json'), CLEAR)

    async def test_nothing_is_sent_when_the_names_cannot_be_written(self):
        home = await self.home()
        store, commands = home.runtime.device_store, len(home.device.commands)
        with mock.patch.object(store, 'save_state', side_effect=OSError):
            with self.assertRaises(Unavailable):
                await home.runtime.execute('window_duration', minutes=30)
        self.assertEqual(len(home.device.commands), commands)
        self.assertEqual(home.on_disk('pending.json'), CLEAR)
        await home.runtime.execute('window_duration', minutes=30)
        await home.in_sync()

    async def test_confirmed_setting_is_stored_before_the_marker_is_cleared(self):
        """A power cut right after a confirmation must not undo the change."""
        home = await self.home()
        store, at_clearing = home.controller.store, []
        save = store.save_pending

        async def watch(pending):
            if not pending:
                at_clearing.append(home.stored())
            await save(pending)

        with mock.patch.object(store, 'save_pending', watch):
            await home.runtime.execute('manual', profile='away')
        self.assertEqual(
            [(state['endpoint']['option'], 'unconfirmed' in state) for state in at_clearing], [('away', False)]
        )
        await home.crash_and_restart()
        await home.in_sync()
        self.assertEqual(home.configs()[0]['option'], 'away')
        self.assertEqual(home.running()['option'], 'away')

    async def test_cancelled_state_write_never_replaces_a_newer_one(self):
        home = await self.home()
        runtime, store = home.runtime, home.runtime.device_store
        await asyncio.sleep(2.2)  # the delayed save after pairing
        save, calls, endpoint = store.save_state, [], runtime.auto.state.endpoint

        def slow_first(state):
            calls.append(state)
            if len(calls) == 1:
                time.sleep(0.5)
            return save(state)

        with mock.patch.object(store, 'save_state', slow_first):
            endpoint['openWindowDuration'] = 15
            write = asyncio.create_task(runtime._write_state())
            await asyncio.sleep(0.1)
            for _ in range(2):
                write.cancel()
                await asyncio.sleep(0.05)
            self.assertTrue(write.cancelled())
            endpoint['openWindowDuration'] = 60
            await runtime._write_state()
        await asyncio.sleep(0.6)
        self.assertEqual(home.stored()['endpoint']['openWindowDuration'], 60)

    async def test_only_written_settings_are_left_out(self):
        home = await self.home()
        complete = set(home.configs()[0])
        await home.lose_answer('window duration')
        await home.crash_and_restart()
        await home.in_sync()
        self.assertEqual(complete - set(home.configs()[0]), {'openWindowDuration'})
        self.assertEqual(len(home.configs()), 1)

    async def test_program_leaves_the_active_profile_out_only_in_weekly_mode(self):
        """A message that comes too early does not count as a report."""
        for write, left_out in (
            ('program in manual mode', set()),
            ('program in weekly mode', {'option', 'targetTemperature'}),
        ):
            with self.subTest(write):
                home = await self.home(WRITES[write][2])
                complete = set(home.configs()[0])
                await home.lose_answer(write)
                await home.crash_and_restart()
                await home.in_sync()
                self.assertEqual(complete - set(home.configs()[0]), left_out)


class CompleteSettingsTests(StartupCase):
    """Fallback: the device needs a setting that was left out."""

    async def test_complete_settings_are_sent_once(self):
        home = await self.home(temperatures_on_request=True)
        await home.lose_answer('other temperature')
        with self.assertLogs('custom_components.cosa_local.protocol_core.transport', 'INFO') as log:
            await home.crash_and_restart()
            await home.in_sync()
            await asyncio.sleep(1)
        configs = home.configs()
        self.assertEqual(['sleepTemperature' in config for config in configs], [False, True])
        # The last reported value; the panel shows what the device runs now.
        self.assertEqual(configs[1]['sleepTemperature'], home.running()['profiles']['sleep'])
        complete = [line for line in log.output if 'complete startup settings' in line]
        self.assertEqual(len(complete), 1)
        self.assertNotRegex(complete[0], r'\d')

    async def test_unreported_band_gets_a_way_out(self):
        """A new session alone does not prove which band the device runs."""
        home = await self.home()
        thermostat = home.device.thermostat
        await home.lose_answer('band')
        report = type(thermostat).combi_fields
        with (
            mock.patch.object(type(thermostat), 'combi_fields', lambda _: {}),
            mock.patch.object(LocalMQTT, 'COMPLETE_AFTER_SECONDS', 1.5),
        ):
            self.assertTrue(await home.runtime.resync())
            await home.ready()
            self.assertFalse(home.controller.writable)
            with self.assertRaises(Unavailable):
                await home.runtime.execute('window_duration', minutes=30)
            await home.wait(lambda: home.controller.writable, 'the lock stays')
            configs = home.configs()
            await home.in_sync()
        self.assertEqual([p.BAND_FIELDS[0] in config['combiSettings'] for config in configs[-2:]], [False, True])
        self.assertEqual(report(thermostat)['combiSettings']['pidWindowLow'], 0.2)

    async def test_device_that_hangs_up_on_shortened_settings(self):
        """No session lasts long enough for the time limit, so the sessions count."""
        home = await self.home(temperatures_on_request=True)
        await home.lose_answer('other temperature')
        take = home.device._take_config

        async def hang_up(settings):
            if 'sleepTemperature' not in settings:
                home.device._writer.transport.abort()
                return
            await take(settings)

        with mock.patch.object(home.device, '_take_config', hang_up):
            await home.crash_and_restart()
            await home.in_sync()
        self.assertIn('sleepTemperature', home.configs()[-1])

    async def test_device_that_does_not_wait_for_settings(self):
        """It hangs up during the wait for its report, in every session."""
        for kind in ({'reports_first': False}, {'temperatures_on_request': True}):
            for write in ('manual', 'other temperature'):
                with self.subTest(write=write, **kind):
                    home = await self.home(**kind)
                    await home.lose_answer(write)
                    before, login, hang_ups = home.running(), home.device._login, []

                    async def impatient(reader, device=home.device, login=login, hang_ups=hang_ups):
                        await login(reader)
                        connection, messages = device._writer, len(device.received)

                        async def watch():
                            await asyncio.sleep(0.15)  # shorter than REPORT_FIRST_SECONDS
                            if len(device.received) == messages:
                                hang_ups.append(time.monotonic())
                                connection.transport.abort()

                        device._spawn(watch())

                    with mock.patch.object(home.device, '_login', impatient):
                        await home.crash_and_restart()
                        await home.in_sync()
                    self.assertLessEqual(len(hang_ups), 1)
                    if write == 'manual':
                        self.assertEqual(home.running(), before)

    async def test_time_offline_does_not_count(self):
        """Connection lost before the report: the applied change is still not undone."""
        home = await self.home(reports_first=False)
        await home.lose_answer('manual')
        before = home.running()
        take, configs = home.device._take_config, []

        async def drop_first(settings):
            configs.append(settings)
            if len(configs) == 1:
                home.device._online.clear()  # runs in the device's own thread
                home.device._writer.transport.abort()
                return
            await take(settings)

        with mock.patch.object(home.device, '_take_config', drop_first):
            await home.crash_and_restart()
            await home.wait(lambda: configs, 'the shortened settings')
            await asyncio.sleep(1)  # longer than COMPLETE_AFTER_SECONDS
            await asyncio.to_thread(home.device.reconnect)
            await home.in_sync()
        self.assertEqual(home.running(), before)
        self.assertTrue(all('option' not in settings for settings in configs))

    async def test_no_second_config_when_everything_was_reported(self):
        for kind in KINDS_OF_DEVICE.values():
            home = await self.home(**kind)
            await home.lose_answer('manual')
            await home.crash_and_restart()
            await home.in_sync()
            await asyncio.sleep(1)
            self.assertEqual(len(home.configs()), 1)


class WaitingTargetTests(StartupCase):
    """A new target asked while our own program save is running."""

    async def crossing(self, before, after):
        home = await self.home('schedule')
        await asyncio.to_thread(home.device.set_program, before)
        await home.in_sync()
        home.device.reply_delay = 0.1
        c = home.controller
        save = asyncio.create_task(c.apply_program_draft(c.program_revision(), after))
        await home.wait(lambda: c._lock.locked(), 'the save does not run')
        call = asyncio.create_task(home.runtime.execute('manual_target', value=20.5))
        self.assertEqual((await save)['result'], 'confirmed')
        await asyncio.wait({call})
        return home, call

    async def test_refused_when_it_would_change_another_profile(self):
        home_week, sleep_week, custom_week = (['2' * 96] * 7, ['3' * 96] * 7, ['5' * 96] * 7)
        half_custom = [*custom_week[:6], '2' * 96]
        now = time.localtime()
        later = (now.tm_hour * 4 + now.tm_min // 15 + 48) % 96  # never the slot that is running
        custom_later = ['3' * later + '5' + '3' * (95 - later)] * 7
        for before, after in ((home_week, custom_week), (custom_week, home_week), (custom_week, custom_later)):
            with self.subTest(before=before[0][:1], after=after[0][:1]):
                home, call = await self.crossing(before, after)
                self.assertIsInstance(call.exception(), StaleState)
                self.assertEqual(len(home.device.commands), 1)
        for before, after in ((home_week, sleep_week), (custom_week, half_custom)):
            with self.subTest('same meaning', after=after[0][:1]):
                if after is half_custom and time.localtime().tm_wday == 6:
                    continue  # Sunday is the day that changes
                home, call = await self.crossing(before, after)
                self.assertEqual(call.result().result, 'confirmed')
                await home.in_sync()


if __name__ == '__main__':
    unittest.main()
