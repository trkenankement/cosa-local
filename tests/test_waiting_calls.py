"""Several calls from Home Assistant at once: a scene, or + pressed four times.

They wait for each other. What our own confirmed commands change in the
meantime is no reason to refuse the next one; what anybody else changes is.
"""

import asyncio
from types import SimpleNamespace

from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable, UncertainWrite
from tests.test_startup_settings import StartupCase
from tests.test_unconfirmed_writes import PROFILES, SLEEP_WEEK, ControllerCase


PRESSES = [('manual_target', {'value': value}) for value in (22.1, 22.2, 22.3, 22.4)]
SCENE = [
    ('manual', {'profile': 'sleep'}),
    ('window_duration', {'minutes': 30}),
    ('window_detection', {'enabled': False}),
    ('pid_window', {'low': 0.4, 'high': 0.5}),
    ('temperature', {'profile': 'away', 'value': 16.5}),
    ('manual_target', {'value': 20.5}),
    ('schedule', {}),
]


def without_time(commands):
    return [
        {key: value for key, value in command.updates.items() if key not in ('updatedAt', 'rollbackAt')}
        for command in commands
    ]


class AllAtOnceTests(StartupCase):
    """Against the synthetic thermostat, over TLS."""

    async def both_ways(self, calls, mode=None):
        """The same calls one after the other in one home and all at once in another."""
        slowly, at_once = await self.home(mode), await self.home(mode)
        at_once.device.reply_delay = 0.1
        for home in (slowly, at_once):
            home.device.commands.clear()
        for operation, parameters in calls:
            await slowly.runtime.execute(operation, **parameters)
        results = await asyncio.gather(
            *(at_once.runtime.execute(operation, **parameters) for operation, parameters in calls),
            return_exceptions=True,
        )
        self.assertEqual([getattr(result, 'result', result) for result in results], ['confirmed'] * len(calls))
        await at_once.in_sync()
        self.assertEqual(at_once.running(), slowly.running())
        self.assertEqual(without_time(at_once.device.commands), without_time(slowly.device.commands))
        return at_once

    async def test_plus_pressed_four_times(self):
        for mode in ('manual', 'schedule'):
            with self.subTest(mode):
                home = await self.both_ways(PRESSES, mode)
                self.assertEqual(home.running()['target'], 22.4)

    async def test_scene_is_applied_completely(self):
        home = await self.both_ways(SCENE)
        self.assertEqual((home.running()['mode'], home.running()['profiles']['custom']), ('schedule', 20.5))

    async def test_ventilation_and_back(self):
        await self.both_ways([('ventilation_on', {}), ('ventilation_off', {}), ('manual', {'profile': 'away'})])


class SomebodyElseTests(ControllerCase):
    """The first call changes the profile; the second one waits for it."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.runtime = EntryRuntime(
            SimpleNamespace(controller=self.c, connection_status=lambda: {}, expire_pairing=lambda: None), 'device'
        )
        self.with_answer = lambda: None
        loop = asyncio.get_running_loop()
        self.device.transport.callback = lambda _: loop.call_later(0.005, self.answer)

    @property
    def sent(self):
        return [message['updates'] for _, _, message in self.device.transport.sent]

    def answer(self):
        updates = self.sent[-1]
        if 'mode' in updates:
            option = updates['option']
            self.device.receive({'targetTemperatures': PROFILES}, action='deviceSetTemp')
            self.device.control(option=option, targetTemperature=PROFILES[option])
            self.with_answer()
        elif 'openWindowDuration' in updates:
            self.device.receiver(openWindowDuration=updates['openWindowDuration'])
        elif 'customTemperature' in updates:
            profiles = {name: updates[name + 'Temperature'] for name in p.PROFILES}
            snap = self.c.snapshot()
            self.device.receive({'targetTemperatures': profiles}, action='deviceSetTemp')
            self.device.control(mode=snap.mode, option=snap.option, targetTemperature=profiles[snap.option])

    async def two_calls(self, second=('window_duration', {'minutes': 30}), first='away'):
        operation, parameters = second
        return await asyncio.gather(
            self.runtime.execute('manual', profile=first),
            self.runtime.execute(operation, **parameters),
            return_exceptions=True,
        )

    async def test_nobody_else(self):
        self.assertEqual([r.result for r in await self.two_calls()], ['confirmed', 'confirmed'])

    async def test_change_by_hand_refuses_the_second(self):
        other_program = ','.join(SLEEP_WEEK)
        changes = {
            'mode': lambda: self.device.control(option='sleep', targetTemperature=19),
            'mode, back as it was': lambda: self.device.control(),
            'temperature': lambda: self.device.receive(
                {'targetTemperatures': {**PROFILES, 'sleep': 16}}, action='deviceSetTemp'
            ),
            'duration': lambda: self.device.receiver(openWindowDuration=45),
            'program': lambda: self.device.receiver(schedule=other_program, schedulePresetType=4),
            'open window': lambda: self.device.receiver(openWindowState=True),
            'band': lambda: self.device.receiver(combiSettings={'heating': True, 'pidWindowLow': 0.7}),
        }
        for name, change in changes.items():
            with self.subTest('after the confirmation: ' + name):
                await self.asyncSetUp()
                self.device.store.hook = lambda pending, change=change: None if pending else change()
                first, second = await self.two_calls()
                self.assertEqual((first.result, type(second), len(self.sent)), ('confirmed', StaleState, 1))
        for name in ('duration', 'program', 'band'):
            with self.subTest('together with the confirmation: ' + name):
                await self.asyncSetUp()
                self.with_answer = changes[name]
                first, second = await self.two_calls()
                self.assertEqual((first.result, type(second), len(self.sent)), ('confirmed', StaleState, 1))

    async def test_change_by_hand_between_two_of_ours(self):
        """The third call is refused although our second command came after the change."""
        self.with_answer = lambda: setattr(self.device.store, 'hook', by_hand)

        def by_hand(pending):
            if not pending:
                self.device.store.hook = None
                self.device.receiver(openWindowEnable=False)

        first = asyncio.create_task(self.runtime.execute('manual', profile='away'))
        await asyncio.sleep(0)
        waiting = asyncio.create_task(self.runtime.execute('window_duration', minutes=30))
        while self.c.snapshot().open_window_enabled:
            await asyncio.sleep(0)
        # Asked after the change, so it is carried out.
        later = asyncio.create_task(self.runtime.execute('window_duration', minutes=45))
        results = await asyncio.gather(first, waiting, later, return_exceptions=True)
        self.assertIsInstance(results[1], StaleState)
        self.assertEqual((results[2].result, self.c.snapshot().open_window_duration), ('confirmed', 45))

    async def test_program_moves_the_running_profile_later(self):
        """The new profile is reported after the confirmation; then a temperature is set."""
        self.device.control(mode='schedule')
        answer = self.answer

        def program_too():
            if 'schedule' not in self.sent[-1]:
                return answer()
            self.device.receiver(schedule=self.sent[-1]['schedule'], schedulePresetType=4)
            self.device.store.hook = moved

        def moved(pending):
            if not pending:
                self.device.store.hook = None
                self.device.control(mode='schedule', option='sleep', targetTemperature=19)

        self.answer = program_too
        results = await asyncio.gather(
            self.c.apply_program_draft(self.c.program_revision(), SLEEP_WEEK),
            self.runtime.execute('temperature', profile='sleep', value=18.0),
            self.runtime.execute('temperature', profile='sleep', value=18.5),
            return_exceptions=True,
        )
        self.assertEqual(results[0]['result'], 'confirmed')
        self.assertEqual([getattr(result, 'result', result) for result in results[1:]], ['confirmed', 'confirmed'])
        self.assertEqual(self.c.snapshot().target, 18.5)

    async def test_unconfirmed_command_refuses_the_waiting_ones(self):
        self.device.transport.callback = None
        first, second = await self.two_calls()
        self.assertIsInstance(first, UncertainWrite)
        self.assertIsInstance(second, Unavailable)
        self.assertEqual(len(self.sent), 1)

    async def test_unconfirmed_but_reported_in_the_meantime(self):
        """The marker is cleared at once, but nobody knows what became of the first."""
        self.device.transport.callback = lambda _: self.device.control()  # it stayed as it was
        first, second = await self.two_calls()
        self.assertIsInstance(first, UncertainWrite)
        self.assertIsInstance(second, Unavailable)
        self.assertEqual(len(self.sent), 1)

    async def test_new_session_refuses_the_waiting_ones(self):
        self.device.store.hook = lambda pending: (
            None if pending else self.reconnect(option='away', targetTemperature=17)
        )
        _, second = await self.two_calls()
        self.assertIsInstance(second, StaleState)
        self.assertEqual(len(self.sent), 1)

    async def test_target_goes_to_the_profile_the_caller_meant(self):
        """The program uses Custom, so a new target changes the active profile for good."""
        custom_program = '5' * 96 + ',' + ','.join(['2' * 96] * 6)
        target = ('manual_target', {'value': 18.0})
        self.device.receiver(schedule=custom_program, schedulePresetType=4)
        first, second = await self.two_calls(target)  # a scene: first the preset, then its temperature
        self.assertEqual((first.result, second.result), ('confirmed', 'confirmed'))
        self.assertEqual(self.c.snapshot().profiles['away'], 18.0)

        await self.asyncSetUp()
        self.device.receiver(schedule=custom_program, schedulePresetType=4)
        # The weekly program of Home Assistant or the panel moved it, not the caller.
        results = await asyncio.gather(
            self.runtime.guarded_manual('away', lambda: True),
            self.runtime.execute('manual_target', value=18.0),
            return_exceptions=True,
        )
        self.assertEqual((results[0].result, type(results[1]), len(self.sent)), ('confirmed', StaleState, 1))
