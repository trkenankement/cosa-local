"""What the panel is told, and what "Weekly program" and +/- do, while Home
Assistant runs the weekly program itself (the thermostat then stays in manual)."""

from datetime import datetime, timedelta
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.control_panel import control, panel_view
from custom_components.cosa_local.demo import DemoPeer
from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.local_control import LocalControl
from custom_components.cosa_local.protocol_core.protocol import WeeklyProgram
from tests.test_control_panel import Store

HOME_THEN_SLEEP = '2' * 92 + '3' * 4  # sleep from 23:00
MONDAY_MORNING = datetime(2026, 12, 7, 9, 0)


class NextChangeTests(unittest.TestCase):
    def program(self, *rows):
        return WeeklyProgram((*rows, *['2' * 96] * (7 - len(rows))))

    def test_next_change(self):
        week = self.program(HOME_THEN_SLEEP, '4' * 96)
        for now, expected in {
            (0, 36): (0, 92, 'sleep'),
            (0, 92): (1, 0, 'away'),
            (1, 5): (2, 0, 'home'),
            (2, 0): (0, 92, 'sleep'),  # over the end of the week
        }.items():
            with self.subTest(now):
                self.assertEqual(week.next_change(*now), expected)

    def test_a_week_with_one_profile_never_changes(self):
        self.assertIsNone(self.program().next_change(3, 10))

    def test_change_to_an_unknown_code_is_not_announced(self):
        self.assertIsNone(self.program('2' * 95 + '9').next_change(0, 3))


class ProgramByHomeAssistantTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.peer = DemoPeer(Store())
        self.runtime = EntryRuntime(self.peer, 'simulation')
        await self.peer.start()
        self.addAsyncCleanup(self.runtime.close)
        self.c = self.peer.controller
        self.options = {'ha_schedule': True}
        self.now, self.elapsed = MONDAY_MORNING, 0.0
        self.runtime.local_now = lambda: self.now
        self.runtime.local_control = LocalControl(
            self.runtime, SimpleNamespace(options=self.options), monotonic=lambda: self.elapsed
        )
        await self.save_week([HOME_THEN_SLEEP] * 7)
        await self.c.execute('manual', profile='home')

    async def save_week(self, rows):
        await self.c.apply_program_draft(self.c.program_revision(), rows)

    async def tick(self, **later):
        self.now += timedelta(**later)
        self.elapsed += 60
        await self.runtime.local_control.tick(self.now)

    def shown(self, *names):
        view = panel_view(self.runtime)['control']
        return tuple(view[name] for name in names)

    def state(self):
        snap = self.c.snapshot()
        return snap.mode, snap.option

    async def test_panel_says_who_runs_the_program(self):
        change = {'day': 0, 'slot': 92, 'profile': 'sleep'}
        self.assertEqual(self.shown('program_by_ha', 'program_hold', 'next_change'), (True, False, change))
        self.options['ha_schedule'] = False
        self.assertEqual(self.shown('program_by_ha', 'program_hold', 'next_change'), (False, False, None))
        await self.c.execute('schedule')
        self.assertEqual(self.shown('program_by_ha', 'program_hold', 'next_change'), (False, False, change))
        await self.c.execute('ventilation_on')  # the thermostat goes back to its program
        self.assertEqual(self.shown('next_change'), (change,))

    async def test_without_a_change_there_is_none_to_announce(self):
        await self.save_week(['2' * 96] * 7)
        self.assertEqual(self.shown('program_by_ha', 'next_change'), (True, None))

    async def test_weekly_program_leads_back_at_once(self):
        async def from_the_panel():
            await control(self.runtime, self.c.control_revision(), 'schedule', {})

        for name, back in {'panel': from_the_panel, 'entity': lambda: self.runtime.execute('schedule')}.items():
            with self.subTest(name):
                await self.tick()
                await self.runtime.execute('manual', profile='away')
                await self.tick()
                self.assertEqual((self.state(), self.shown('program_hold')), (('manual', 'away'), (True,)))
                await back()
                self.assertEqual((self.state(), self.shown('program_hold')), (('manual', 'home'), (False,)))
                await self.tick()  # nothing is put back 25 seconds later
                self.assertEqual(self.state(), ('manual', 'home'))
        await self.tick(hours=14)
        self.assertEqual(self.state(), ('manual', 'sleep'))

    async def test_weekly_program_stays_the_thermostats_own_otherwise(self):
        self.options['ha_schedule'] = False
        await self.runtime.execute('schedule')
        self.assertEqual(self.state()[0], 'schedule')

    async def test_new_target_lasts_until_the_next_change(self):
        await self.tick()
        self.assertEqual(self.shown('target_lasts'), ('next_change',))
        await self.runtime.execute('manual_target', value=20.5)
        await self.tick(hours=1)
        self.assertEqual((self.state(), self.c.snapshot().target), (('manual', 'custom'), 20.5))
        await self.tick(hours=13)
        self.assertEqual(self.state(), ('manual', 'sleep'))

    async def test_how_long_a_new_target_lasts_otherwise(self):
        await self.save_week([HOME_THEN_SLEEP[:90] + '5' * 6] * 7)
        self.assertEqual(self.shown('target_lasts', 'target_profile'), ('always', 'home'))  # Custom is in the program
        await self.save_week(['2' * 96] * 7)
        self.assertEqual(self.shown('target_lasts'), ('by_hand',))  # no change will come
        self.options['ha_schedule'] = False
        await self.save_week([HOME_THEN_SLEEP] * 7)
        await self.c.execute('schedule')
        self.assertEqual(self.shown('target_lasts'), ('by_hand',))  # the thermostat leaves its program
        await self.c.execute('ventilation_on')
        self.assertEqual(self.shown('target_lasts'), (None,))

    async def test_last_action_names_the_mode_before(self):
        """The panel showed Sleep → Sleep, which says nothing: the thermostat had left manual."""
        await self.c.execute('schedule')
        await self.tick()
        action = self.runtime.local_control.last_action
        self.assertEqual((action['previous_mode'], action['previous'], action['profile']), ('schedule', 'home', 'home'))
