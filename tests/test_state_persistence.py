"""State changes during a slow disk write must not be lost."""

import asyncio
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.const import PHYSICAL
from custom_components.cosa_local.ha_runtime import EntryRuntime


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
