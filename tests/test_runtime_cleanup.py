"""One failing shutdown component must not strand the other resources."""

import asyncio
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.const import PHYSICAL
from custom_components.cosa_local.ha_runtime import EntryRuntime


class RuntimeCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def check_cleanup(self, failure):
        events, saved = [], []

        async def backend_close():
            events.append('backend')
            if failure == 'backend':
                raise OSError('synthetic backend failure')
            if failure == 'cancelled':
                raise asyncio.CancelledError

        async def service_close():
            events.append('services')
            if failure == 'services':
                raise OSError('synthetic service failure')

        async def executor(function, *args):
            events.append('save')
            return function(*args)

        backend = SimpleNamespace(controller=object(), close=backend_close)
        services = SimpleNamespace(close=service_close)
        state = SimpleNamespace(to_json=lambda: {'fixture': 'last-state'})
        runtime = EntryRuntime(
            backend,
            PHYSICAL,
            auto=SimpleNamespace(state=state),
            services=services,
            store=SimpleNamespace(save_state=saved.append),
            executor=executor,
        )
        runtime.add_listener(lambda: None)
        expected = asyncio.CancelledError if failure == 'cancelled' else OSError
        with self.assertRaises(expected):
            await runtime.close()
        self.assertEqual(events, ['backend', 'services', 'save'])
        self.assertEqual(saved, [{'fixture': 'last-state'}])
        self.assertTrue(runtime.closed)
        self.assertFalse(runtime._listeners)

    async def test_backend_failure_still_closes_services_and_flushes_state(self):
        await self.check_cleanup('backend')

    async def test_service_failure_still_flushes_state(self):
        await self.check_cleanup('services')

    async def test_backend_cancellation_still_closes_services_and_flushes_state(self):
        await self.check_cleanup('cancelled')
