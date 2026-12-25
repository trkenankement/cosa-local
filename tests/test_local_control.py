"""HA-side control authority: manual guard and HA-run schedule (opt-in)."""

import asyncio
import unittest
from datetime import datetime
from types import SimpleNamespace

from custom_components.cosa_local.local_control import CLOCK_SETTLES, MIN_INTERVAL, LocalControl
from custom_components.cosa_local.protocol_core import protocol as p
from tests.fakes import FakeRuntime


def program(home_everywhere_but_sleep_from_slot=None):
    row = ['2'] * 96  # all 'home'
    if home_everywhere_but_sleep_from_slot is not None:
        for s in range(home_everywhere_but_sleep_from_slot, 96):
            row[s] = '3'  # 'sleep'
    return p.WeeklyProgram(tuple(''.join(row) for _ in range(7)))


def snap(mode='manual', option='home', *, prog=None, window=False, rollback=None, rollback_at=None):
    return p.Snapshot(
        mode=mode,
        option=option,
        operation_mode='heating',
        target=20.0,
        profiles={k: 20.0 for k in p.PROFILES},
        program=prog or program(),
        open_window_enabled=True,
        open_window_duration=15,
        open_window_state=window,
        child_lock=False,
        rollback=rollback,
        rollback_at=rollback_at,
    )


def fake(options, snapshot, clock):
    calls = []

    async def execute(op, **kw):
        calls.append((op, kw))
        return SimpleNamespace(result='confirmed')

    runtime = FakeRuntime(snapshot=lambda: snapshot[0], execute=execute, auto=object())
    entry = SimpleNamespace(options=options)
    lc = LocalControl(runtime, entry, monotonic=lambda: clock[0])
    return lc, calls


AT_HOME = datetime(2026, 12, 7, 9, 0)  # slot 36
AT_SLEEP = datetime(2026, 12, 7, 23, 0)  # slot 92


class ManualGuardTests(unittest.TestCase):
    def test_restores_manual_after_station_revert(self):
        s = [snap('manual', 'sleep')]
        lc, calls = fake({'manual_guard': True}, s, [0.0])
        self.assertIsNone(lc.desired(s[0], AT_HOME))  # records intent 'sleep'
        s[0] = snap('station', 'home')  # power-on revert
        self.assertEqual(lc.desired(s[0], AT_HOME), 'sleep')  # restore held profile

    def test_no_intent_no_action(self):
        s = [snap('station', 'home')]
        lc, _ = fake({'manual_guard': True}, s, [0.0])
        self.assertIsNone(lc.desired(s[0], AT_HOME))  # never held manual yet

    def test_inactive_when_off(self):
        s = [snap('station', 'home')]
        lc, _ = fake({}, s, [0.0])
        self.assertFalse(lc.active)


class RestartTests(unittest.TestCase):
    def test_manual_hold_survives_ha_restart(self):
        # Before the restart the user held 'sleep' during a 'home' block. A fresh
        # LocalControl (memory lost) must not force 'home' on its first tick...
        s = [snap('manual', 'sleep', prog=program(80))]
        lc, _ = fake({'ha_schedule': True}, s, [0.0])
        self.assertIsNone(lc.desired(s[0], AT_HOME))
        # ...but the next scheduled transition (home -> sleep at slot 80) still
        # applies when the device is on another profile.
        s[0] = snap('manual', 'home', prog=program(80))
        self.assertEqual(lc.desired(s[0], AT_SLEEP), 'sleep')


class MissedTransitionTests(unittest.TestCase):
    """The program changes to 'sleep' at 20:00 while Home Assistant is off."""

    def setUp(self):
        self.snap, self.clock, self.stored = [snap('manual', 'home', prog=program(80))], [0.0], {}
        self.options = {'ha_schedule': True}

    async def start(self):
        lc, calls = fake(self.options, self.snap, self.clock)

        async def load():
            return self.stored.get('data')

        async def save(data):
            self.stored['data'] = data

        await lc.attach(SimpleNamespace(async_load=load, async_save=save))
        return lc, calls

    def run_until(self, at, *, crash=False):
        async def run():
            lc, _calls = await self.start()
            await lc.tick(at)
            if not crash:
                await lc.close()

        asyncio.run(run())

    def after_start(self, *times):
        async def run():
            lc, calls = await self.start()
            for at in times:
                await lc.tick(at)
                self.clock[0] += MIN_INTERVAL + 1
            return [kw['profile'] for _op, kw in calls]

        return asyncio.run(run())

    def test_made_up_for_after_a_restart(self):
        self.run_until(datetime(2026, 12, 7, 19, 58))
        self.assertEqual(self.after_start(datetime(2026, 12, 7, 20, 2)), ['sleep'])

    def test_made_up_for_after_a_power_cut(self):
        self.run_until(AT_HOME, crash=True)
        self.assertEqual(self.after_start(AT_SLEEP), ['sleep'])

    def test_hold_in_the_same_block_is_kept(self):
        self.run_until(AT_HOME)
        self.snap[0] = snap('manual', 'away', prog=program(80))
        self.assertEqual(self.after_start(datetime(2026, 12, 7, 15, 0)), [])

    def test_hold_after_the_transition_is_kept(self):
        self.snap[0] = snap('manual', 'away', prog=program(80))
        self.run_until(AT_SLEEP)
        self.assertEqual(self.after_start(datetime(2026, 12, 7, 23, 30)), [])

    def test_late_clock_at_the_start_does_not_end_a_hold(self):
        self.snap[0] = snap('manual', 'away', prog=program(80))
        self.run_until(AT_SLEEP)
        late, right = datetime(2026, 12, 7, 18, 0), datetime(2026, 12, 7, 23, 30)
        self.assertEqual(self.after_start(late, right), [])

    def test_stored_slot_of_a_wrong_clock_does_not_stop_the_program(self):
        self.run_until(datetime(2026, 12, 10, 9, 0))  # the clock was three days ahead

        async def run():
            lc, calls = await self.start()
            self.snap[0] = snap('manual', 'away', prog=program(80))
            await lc.tick(AT_HOME)
            self.clock[0] += CLOCK_SETTLES
            await lc.tick(AT_HOME)
            self.assertEqual(calls, [])  # a hold until the next transition, as ever
            self.clock[0] += MIN_INTERVAL + 1
            await lc.tick(AT_SLEEP)
            return calls

        self.assertEqual(asyncio.run(run()), [('manual', {'profile': 'sleep'})])

    def test_failed_transition_is_made_up_for(self):
        self.run_until(AT_HOME)
        self.snap[0] = None  # the thermostat is offline from 20:00 until after the restart
        self.run_until(AT_SLEEP)
        self.snap[0] = snap('manual', 'home', prog=program(80))
        self.assertEqual(self.after_start(datetime(2026, 12, 7, 23, 30)), ['sleep'])

    def test_not_written_in_every_slot(self):
        writes = []

        async def run():
            lc, _calls = await self.start()

            async def save(data):
                writes.append(data)

            lc.store.async_save = save
            for hour in range(9, 20):
                await lc.tick(datetime(2026, 12, 7, hour, 0))

        asyncio.run(run())
        self.assertEqual(len(writes), 1)

    def test_forgotten_when_switched_off(self):
        self.run_until(AT_HOME)
        self.options = {}
        self.run_until(AT_HOME)
        self.assertEqual(self.stored['data'], {'profile': None})

    def test_unreadable_store_starts_without_a_memory(self):
        async def fail():
            raise OSError('secret path')

        lc, calls = fake({'ha_schedule': True}, [snap()], [0.0])
        with self.assertLogs('custom_components.cosa_local', 'WARNING') as logged:
            asyncio.run(lc.attach(SimpleNamespace(async_load=fail)))
        self.assertIn('could not be loaded (OSError)', logged.output[0])
        self.assertNotIn('secret path', logged.output[0])
        self.assertEqual(calls, [])

    def test_program_with_unknown_codes_changes_nothing(self):
        """Such a program is only shown: which profile it means is not known."""
        unknown = snap('station', prog=p.WeeklyProgram(('9' * 96,) * 7))
        lc, calls = fake({'ha_schedule': True}, [unknown], [100.0])
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [])

    def test_unreadable_slot_is_ignored(self):
        self.stored['data'] = {'profile': None, 'slot': 'x'}
        self.assertEqual(self.after_start(AT_SLEEP), [])


class SwitchOnTests(unittest.TestCase):
    """Turning the option on applies the running slot, not only the next one."""

    def test_current_slot_is_applied_when_switched_on(self):
        s, clock = [snap('manual', 'sleep', prog=program(80))], [0.0]
        lc, calls = fake({}, s, clock)
        asyncio.run(lc.tick(AT_HOME))
        lc.entry.options = {'ha_schedule': True}
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [('manual', {'profile': 'home'})])
        # Once only: a manual choice made afterwards is held as before.
        s[0] = snap('manual', 'away', prog=program(80))
        clock[0] += MIN_INTERVAL + 1
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(len(calls), 1)

    def test_waits_for_a_device_that_is_unavailable(self):
        s = [None]
        lc, calls = fake({'manual_guard': True}, s, [0.0])
        lc.entry.options = {'ha_schedule': True}
        asyncio.run(lc.tick(AT_HOME))
        s[0] = snap('manual', 'sleep')
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [('manual', {'profile': 'home'})])

    def test_switched_off_again_before_it_was_applied(self):
        s = [None]
        lc, calls = fake({}, s, [0.0])
        for options in ({'ha_schedule': True}, {}):
            lc.entry.options = options
            asyncio.run(lc.tick(AT_HOME))
        s[0] = snap('manual', 'sleep')
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [])

    def test_already_on_the_scheduled_profile(self):
        s = [snap('manual', 'home')]
        lc, calls = fake({}, s, [0.0])
        lc.entry.options = {'ha_schedule': True}
        asyncio.run(lc.tick(AT_HOME))
        s[0] = snap('manual', 'sleep')
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [])


class RetryTests(unittest.TestCase):
    def test_failed_transition_is_retried_until_confirmed(self):
        s = [snap('manual', 'home', prog=program(92))]
        clock, calls, failures = [0.0], [], [True]

        async def execute(op, **kw):
            calls.append(kw['profile'])
            if failures:
                failures.pop()
                raise RuntimeError('stale')

        runtime = FakeRuntime(snapshot=lambda: s[0], execute=execute, auto=object())
        lc = LocalControl(runtime, SimpleNamespace(options={'ha_schedule': True}), monotonic=lambda: clock[0])

        async def run():
            await lc.tick(AT_HOME)
            for _ in range(3):
                await lc.tick(AT_SLEEP)
                clock[0] += MIN_INTERVAL + 1

        asyncio.run(run())
        self.assertEqual(calls, ['sleep', 'sleep'])  # failed once, succeeded, then quiet


class HaScheduleTests(unittest.TestCase):
    def test_converts_firmware_schedule_to_manual(self):
        s = [snap('schedule', 'home')]
        lc, _ = fake({'ha_schedule': True}, s, [0.0])
        self.assertEqual(lc.desired(s[0], AT_HOME), 'home')

    def test_aligned_is_left_alone(self):
        s = [snap('manual', 'home')]
        lc, _ = fake({'ha_schedule': True}, s, [0.0])
        self.assertIsNone(lc.desired(s[0], AT_HOME))

    def test_mid_block_manual_hold_is_respected(self):
        prog = program()  # all home
        s = [snap('manual', 'home', prog=prog)]
        lc, _ = fake({'ha_schedule': True}, s, [0.0])
        lc.desired(s[0], AT_HOME)  # establish slot profile 'home'
        s[0] = snap('manual', 'sleep', prog=prog)  # user holds sleep
        self.assertIsNone(lc.desired(s[0], AT_HOME))  # not fought mid-block

    def test_scheduled_transition_enforced_over_hold(self):
        prog = program(home_everywhere_but_sleep_from_slot=92)
        s = [snap('manual', 'home', prog=prog)]
        lc, _ = fake({'ha_schedule': True}, s, [0.0])
        self.assertIsNone(lc.desired(s[0], AT_HOME))  # 09:00 home aligned
        s[0] = snap('manual', 'home', prog=prog)  # still home while clock reaches 23:00
        self.assertEqual(lc.desired(s[0], AT_SLEEP), 'sleep')  # transition enforced

    def test_schedule_implies_guard(self):
        lc, _ = fake({'ha_schedule': True}, [snap()], [0.0])
        self.assertTrue(lc.manual_guard)


class SafetyTests(unittest.TestCase):
    def test_never_acts_during_window_or_ventilation_or_rollback(self):
        lc, _ = fake({'ha_schedule': True}, [None], [0.0])
        self.assertIsNone(lc.desired(snap(window=True), AT_SLEEP))
        self.assertIsNone(lc.desired(snap('ventilation', 'home'), AT_SLEEP))
        self.assertIsNone(lc.desired(snap(rollback={'mode': 'manual'}), AT_SLEEP))
        self.assertIsNone(lc.desired(snap(rollback_at='2026-12-07T20:00:00.000Z'), AT_SLEEP))

    def test_tick_issues_command_and_rate_limits(self):
        clock = [1000.0]
        s = [snap('station', 'sleep')]
        lc, calls = fake({'manual_guard': True}, s, clock)
        lc._intent = 'sleep'
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(calls, [('manual', {'profile': 'sleep'})])
        asyncio.run(lc.tick(AT_HOME))  # within MIN_INTERVAL: no repeat
        self.assertEqual(len(calls), 1)
        clock[0] += MIN_INTERVAL + 1
        asyncio.run(lc.tick(AT_HOME))
        self.assertEqual(len(calls), 2)


class RecoveryTests(unittest.TestCase):
    def test_schedule_cancels_guard_after_restart(self):
        from unittest.mock import AsyncMock

        store = SimpleNamespace(async_load=AsyncMock(return_value={'profile': 'sleep'}), async_save=AsyncMock())
        state = [snap('station')]
        control, calls = fake({'manual_guard': True}, state, [0.0])
        asyncio.run(control.attach(store))
        asyncio.run(control.tick(AT_HOME))
        self.assertEqual(calls, [('manual', {'profile': 'sleep'})])
        self.assertEqual(control.last_action['profile'], 'sleep')
        self.assertFalse(control.last_action['scheduled'])
        state[0] = snap('schedule')
        asyncio.run(control.tick(AT_HOME))
        store.async_save.assert_awaited_once_with({'profile': None})
        self.assertIsNone(control.desired(snap('station'), AT_HOME))

    def test_two_missed_transitions(self):
        state = [snap('manual', 'away', prog=program(92))]
        control, calls = fake({'ha_schedule': True}, state, [0.0])
        asyncio.run(control.tick(AT_HOME))
        asyncio.run(control.tick(datetime(2026, 12, 8, 0, 10)))
        self.assertEqual(calls, [('manual', {'profile': 'home'})])
        self.assertTrue(control.last_action['scheduled'])

    def test_schedule_clears_intent_even_offline(self):
        state = [snap('manual', 'away')]
        control, calls = fake({'manual_guard': True}, state, [0.0])
        asyncio.run(control.tick(AT_HOME))
        state[0] = None
        control.entry.options = {'ha_schedule': True}
        asyncio.run(control.tick(AT_HOME))
        control.entry.options = {'manual_guard': True}
        state[0] = snap('station')
        asyncio.run(control.tick(AT_HOME))
        self.assertEqual(calls, [])

    def test_seeded_schedule_outages(self):
        from datetime import timedelta
        from random import Random

        rng = Random(144)
        week = ''.join(rng.choice('2345') * 8 for _ in range(84))
        prog = p.WeeklyProgram(tuple(week[i : i + 96] for i in range(0, 672, 96)))
        for _ in range(500):
            start = rng.randrange(672)
            end = start + rng.randrange(1, 800)
            day = AT_HOME.replace(hour=0)
            before = p.CODE_PROFILES[week[start]]
            after = p.CODE_PROFILES[week[end % 672]]
            held = rng.choice(p.PROFILES)
            control, _ = fake({'ha_schedule': True}, [None], [0.0])
            control.desired(snap('manual', before, prog=prog), day + timedelta(minutes=start * 15))
            wanted = control.desired(snap('manual', held, prog=prog), day + timedelta(minutes=end * 15))
            changed = len(set((week * 3)[start : end + 1])) > 1
            self.assertEqual(wanted, after if changed and held != after else None)

    def test_guard_saves_changes_only(self):
        from unittest.mock import AsyncMock

        state = [snap('manual', 'away')]
        control, _ = fake({'manual_guard': True}, state, [0.0])
        control.store = AsyncMock()
        for _ in range(2):
            asyncio.run(control.tick(AT_HOME))
        control.store.async_save.assert_awaited_once_with({'profile': 'away'})
        control.entry.options.clear()
        asyncio.run(control.tick(AT_HOME))
        control.store.async_save.assert_awaited_with({'profile': None})


if __name__ == '__main__':
    unittest.main()
