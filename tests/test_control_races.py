"""Regression checks for command ownership, revision and cancellation."""

import asyncio
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.ha_runtime import EntryRuntime
from custom_components.cosa_local.local_control import LocalControl
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable
from tests import test_runtime as fixture


class ControlRaces(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        t = self.device = fixture.RuntimeTests()
        await t.asyncSetUp()
        self.runtime = EntryRuntime(
            SimpleNamespace(controller=t.c, connection_status=lambda: {}, expire_pairing=lambda: None), 'device'
        )
        self.runtime.refresh = lambda: None
        self.entry = SimpleNamespace(options={'ha_schedule': True})
        self.control = LocalControl(self.runtime, self.entry)
        self.before_wire = lambda: None
        original = t.transport.publish

        async def publish(session, topic, payload):
            self.before_wire()
            t.c.prepare_wire_send(session, topic, payload)
            await original(session, topic, payload)
            t.control(option='sleep', targetTemperature=19)
            t.receive({'targetTemperatures': fixture.PROFILES}, action='deviceSetTemp')

        t.transport.publish = publish
        t.receiver(schedule=','.join(['3' * 96] * 7), schedulePresetType=4)
        t.control(mode='schedule')

    async def test_allowed_schedule(self):
        await self.control.tick(fixture.NOW)
        self.assertEqual(len(self.device.transport.sent), 1)

    async def test_no_automatic_send_after_disable_in_queue(self):
        async with self.device.c._lock:
            task = asyncio.create_task(self.control.tick(fixture.NOW))
            await asyncio.sleep(0)
            self.entry.options = {}
        await task
        self.assertFalse(self.device.transport.sent)

    async def test_no_automatic_send_after_disable_at_wire(self):
        self.before_wire = lambda: setattr(self.entry, 'options', {})
        await self.control.tick(fixture.NOW)
        self.assertFalse(self.device.transport.sent)

    async def test_no_send_if_reconnected_while_auto_clearing(self):
        t = self.device
        old = t.session

        def reconnect(pending):
            if not pending and t.session == old:
                t.c.disconnected(old)
                t.session = t.c.connected()
                t.seed()

        t.c.pending = t.c.auto_reconcile = True
        t.store.hook = reconnect
        with self.assertRaises(Unavailable):
            await self.runtime.execute('manual', profile='sleep')
        self.assertNotEqual(t.session, old)
        self.assertFalse(t.transport.sent)

    async def test_pid_edit_during_send_lock_is_not_overwritten(self):
        t = self.device
        t.control()
        old = {'heating': True, 'cooling': False, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2}
        t.receiver(combiSettings=old)
        self.before_wire = lambda: t.receiver(combiSettings={**old, 'pidWindowHigh': 0.7})
        with self.assertRaises(StaleState):
            await t.c.execute_if_revision(t.c.control_revision(), 'pid_window', low=0.3, high=0.2)
        self.assertFalse(t.transport.sent)
