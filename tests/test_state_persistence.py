"""State changes during a slow disk write must not be lost."""

import asyncio
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.const import PHYSICAL
from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.protocol_core.runtime import Unavailable


class StatePersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_change_during_disk_write_is_saved_afterwards(self):
        started, release = asyncio.Event(), asyncio.Event()
        current, saved = {'value': 1}, []

        async def executor(function, *args):
            if not saved:
                started.set()
                await release.wait()
            return function(*args)

        runtime = EntryRuntime(
            SimpleNamespace(controller=object()),
            PHYSICAL,
            auto=SimpleNamespace(state=SimpleNamespace(to_json=lambda: dict(current))),
            store=SimpleNamespace(save_state=saved.append),
            executor=executor,
        )
        runtime.device_clock = lambda: (None, None)
        runtime.state_changed()
        await asyncio.wait_for(started.wait(), 4)
        current['value'] = 2
        runtime.state_changed()
        release.set()
        await runtime._save_task
        self.assertEqual(saved, [{'value': 1}, {'value': 2}])

    async def test_close_waits_for_active_write_before_final_save(self):
        started, release, backend_closed = asyncio.Event(), asyncio.Event(), asyncio.Event()
        current, saved = {'value': 1}, []

        async def executor(function, *args):
            if not started.is_set():
                started.set()
                await release.wait()
            return function(*args)

        async def backend_close():
            backend_closed.set()

        runtime = EntryRuntime(
            SimpleNamespace(controller=object(), close=backend_close),
            PHYSICAL,
            auto=SimpleNamespace(state=SimpleNamespace(to_json=lambda: dict(current))),
            store=SimpleNamespace(save_state=saved.append),
            executor=executor,
        )
        runtime.device_clock = lambda: (None, None)
        runtime.state_changed()
        await asyncio.wait_for(started.wait(), 4)
        current['value'] = 2
        runtime.state_changed()
        closing = asyncio.create_task(runtime.close())
        await backend_closed.wait()
        await asyncio.sleep(0)
        try:
            self.assertFalse(closing.done(), 'Shutdown must wait for the older disk write')
            self.assertEqual(saved, [])
        finally:
            release.set()
            await closing
        self.assertEqual(saved, [{'value': 1}, {'value': 2}])
        self.assertFalse(runtime._save_task.cancelled())

    async def test_close_cancels_debounce_and_saves_latest_state_once(self):
        current, saved = {'value': 1}, []

        async def executor(function, *args):
            return function(*args)

        async def backend_close():
            return None

        runtime = EntryRuntime(
            SimpleNamespace(controller=object(), close=backend_close),
            PHYSICAL,
            auto=SimpleNamespace(state=SimpleNamespace(to_json=lambda: dict(current))),
            store=SimpleNamespace(save_state=saved.append),
            executor=executor,
        )
        runtime.device_clock = lambda: (None, None)
        runtime.state_changed()
        await asyncio.sleep(0)  # debounce has started, but no disk write has begun
        current['value'] = 2
        await runtime.close()
        self.assertTrue(runtime._save_task.done())
        self.assertTrue(runtime._save_task.cancelled())
        self.assertEqual(saved, [{'value': 2}])

    def runtime(self, save, executor=None, **fields):
        async def run(function, *args):
            return function(*args)

        async def close():
            return None

        state = SimpleNamespace(to_json=lambda: {'value': 1}, unconfirmed=frozenset({'before'}))
        return EntryRuntime(
            SimpleNamespace(controller=object(), close=close),
            PHYSICAL,
            auto=SimpleNamespace(state=state),
            store=SimpleNamespace(save_state=save, **fields),
            executor=executor or run,
        )

    async def test_full_disk_is_logged_without_details(self):
        def full(_state):
            raise OSError('secret path')

        runtime = self.runtime(full)
        runtime.device_clock = lambda: (None, None)
        with self.assertLogs('custom_components.cosa_local', 'ERROR') as logged:
            runtime.state_changed()
            await runtime._save_task
            await runtime.close()
        self.assertEqual(sum('could not save device state (OSError)' in line for line in logged.output), 2)
        self.assertNotIn('secret path', ''.join(logged.output))

    async def test_command_is_refused_when_its_note_cannot_be_saved(self):
        """The old note stays: nothing was sent."""
        for error, seen in ((ValueError('damaged'), OSError), (OSError('full'), OSError)):

            def fail(_state, error=error):
                raise error

            runtime = self.runtime(fail)
            with self.assertRaises(seen):
                await runtime.save_unconfirmed(frozenset({'mode'}))
            self.assertEqual(runtime.auto.state.unconfirmed, {'before'})
            self.assertFalse(runtime._state_lock.locked())

    async def test_cancelled_save_waits_for_the_disk(self):
        started, release, saved = asyncio.Event(), asyncio.Event(), []

        async def slow(function, *args):
            started.set()
            await release.wait()
            return function(*args)

        runtime = self.runtime(saved.append, slow)
        writing = asyncio.create_task(runtime._write_state())
        await started.wait()
        writing.cancel()
        await asyncio.sleep(0)
        self.assertFalse(writing.done())
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await writing
        self.assertEqual(saved, [{'value': 1}])
        self.assertFalse(runtime._state_lock.locked())

    async def test_pairing_that_cannot_be_saved_is_logged(self):
        def load():
            raise OSError('secret path')

        runtime = self.runtime(lambda _: None, load=load)
        with self.assertLogs('custom_components.cosa_local', 'ERROR') as logged:
            runtime.paired(SimpleNamespace(client_id='x', credential_digest=b'x' * 32, credentials_salt=b's' * 32))
            await runtime._pair_task
        self.assertIn('could not save device pairing (OSError)', logged.output[0])
        self.assertNotIn('secret path', logged.output[0])

    async def test_closed_entry_takes_nothing(self):
        runtime = self.runtime(lambda _: None)
        await runtime.close()
        runtime.device_clock = lambda: (None, None)
        runtime.state_changed()
        self.assertIsNone(runtime._save_task)
        with self.assertRaises(ValueError):
            runtime.open_pairing()
        with self.assertRaises(ValueError):
            await runtime.native_setup('x', 'y', '00:11:22:33:44:55', '192.168.1.2')
        with self.assertRaises(Unavailable):
            await runtime.resync()
        with self.assertRaises(RuntimeError):
            await runtime.guarded_manual('home', lambda: True)
