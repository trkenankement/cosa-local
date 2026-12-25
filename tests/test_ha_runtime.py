"""HA adapter pure-Python tests, not tests in an installed Home Assistant Core."""

import asyncio
import os
from pathlib import Path
import tempfile
import unittest

from custom_components.cosa_local.ha_runtime import OldEntryError, create_runtime
from custom_components.cosa_local.private import (
    create_entry_directory,
    entry_directory,
    EntryStoreError,
    remove_entry_directory,
)
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.runtime import Unavailable


class EntryRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / '.storage').mkdir()
        self.token = create_entry_directory(str(self.root))
        self.path = entry_directory(str(self.root), self.token)
        self.store = FilePendingStore(self.path)
        await self.store.provision_new()
        self.data = {'kind': 'simulation', 'storage': self.token}
        self.runtime = None

    async def asyncTearDown(self):
        if self.runtime:
            await self.runtime.close()

    async def start(self, reconcile=False):
        self.runtime = await create_runtime(str(self.root), self.data, asyncio.to_thread)
        if reconcile:
            await self.runtime.controller.reconcile()
            self.runtime.refresh()
        return self.runtime

    async def test_demo_readiness_pending_initially(self):
        r = await self.start()
        self.assertTrue(r.simulation)
        self.assertEqual(r.snapshot().open_window_duration, 15)
        self.assertEqual(r.sensor('temperature'), 23.8)
        self.assertIsNone(r.sensor('batteryChargeRatio'))
        self.assertTrue(r.controller.pending)
        with self.assertRaises(Unavailable):
            await r.execute('window_duration', minutes=30)

    async def test_entry_approved_by_hand_is_refused(self):
        """Versions before 1.0 kept such an entry's files elsewhere and never stored a format."""
        self.data = {'kind': 'device', 'storage': self.token, 'profile': 'home'}
        with self.assertRaises(OldEntryError):
            await self.start()

    async def test_demo_four_operations(self):
        r = await self.start(True)
        for action, params in [
            ('window_duration', {'minutes': 30}),
            ('window_duration', {'minutes': 15}),
            ('ventilation_on', {}),
            ('ventilation_off', {}),
        ]:
            self.assertEqual((await r.execute(action, **params)).result, 'confirmed')
        self.assertEqual(r.snapshot().mode, 'manual')
        self.assertEqual(r.snapshot().open_window_duration, 15)
        self.assertFalse(await self.store.load_pending())

    async def test_demo_profile_schedule(self):
        r = await self.start(True)
        await r.execute('temperature', profile='home', value=22.2)
        self.assertEqual(r.snapshot().target, 22.2)
        await r.execute('program', schedule=r.snapshot().program.edit_slot(6, 42, 'custom').encode())
        self.assertEqual(r.snapshot().program.profile_at(6, 42), 'custom')
        await r.execute('schedule')
        self.assertEqual(r.snapshot().mode, 'schedule')
        await r.execute('manual', profile='sleep')
        self.assertEqual(r.snapshot().target, 19.0)

    async def test_dial_leaves_schedule_and_named_temperatures_untouched(self):
        r = await self.start(True)
        await r.execute('schedule')
        before = r.snapshot()
        self.assertEqual((await r.execute('manual_target', value=before.target)).result, 'already_set')
        self.assertEqual(r.snapshot(), before)
        await r.execute('manual_target', value=21.2)
        after = r.snapshot()
        self.assertEqual((after.mode, after.option, after.target), ('manual', 'custom', 21.2))
        self.assertEqual(after.program, before.program)
        self.assertEqual(dict(after.profiles), {**before.profiles, 'custom': 21.2})

    async def test_dial_does_not_switch_when_device_changes_after_profile_write(self):
        from unittest.mock import AsyncMock, patch
        from custom_components.cosa_local.protocol_core.runtime import UncertainWrite

        r = await self.start(True)
        await r.execute('schedule')
        real = r.controller._execute_locked

        async def race(operation, **fields):
            result = await real(operation, **fields)
            if operation == 'temperature':
                r.backend.option = 'sleep'
                r.backend._seed()
            return result

        with patch.object(r.controller, '_execute_locked', AsyncMock(side_effect=race)) as wrapped:
            with self.assertRaises(UncertainWrite):
                await r.execute('manual_target', value=21.6)
        self.assertEqual([call.args[0] for call in wrapped.await_args_list], ['manual_target', 'temperature'])
        self.assertEqual(r.snapshot().mode, 'schedule')

    async def test_demo_no_lock_or_unsafe_writes(self):
        r = await self.start(True)
        for action, params in [
            ('child_lock', {'enabled': True}),
            ('relay', {'enabled': True}),
            ('temperature', {'profile': 'home', 'value': 33}),
            ('window_duration', {'minutes': 16}),
        ]:
            with self.assertRaises(ValueError):
                await r.execute(action, **params)
        self.assertFalse(r.snapshot().child_lock)
        self.assertFalse(r.controller.pending)

    async def test_listener_change_only_and_removal(self):
        r = await self.start(True)
        events = []
        remove = r.add_listener(lambda: events.append(r.snapshot().mode))
        r.refresh()
        r.refresh()
        self.assertEqual(len(events), 0)
        await r.execute('ventilation_on')
        self.assertEqual(events[-1], 'ventilation')
        remove()
        await r.execute('ventilation_off')
        self.assertEqual(len(events), 1)

    async def test_native_command_rejects_queued_stale_state(self):
        r = await self.start(True)
        # A native entity request starts in one physical state but must not
        # be reinterpreted after a different state arrives during the queue.
        lock = r.controller._lock
        await lock.acquire()
        try:
            task = asyncio.create_task(r.execute('window_duration', minutes=45))
            await asyncio.sleep(0)
            r.backend.duration = 30
            r.backend._seed()
        finally:
            lock.release()
        with self.assertRaises(Unavailable):
            await task
        self.assertEqual(r.snapshot().open_window_duration, 30)
        self.assertFalse(r.controller.pending)
        self.assertFalse(await self.store.load_pending())

    async def test_close_clears_callbacks_even_on_backend_failure(self):
        r = await self.start(True)
        r.add_listener(lambda: None)

        async def fail():
            raise OSError('fixture')

        original = r.backend.close
        r.backend.close = fail
        try:
            with self.assertRaises(OSError):
                await r.close()
            self.assertTrue(r.closed)
            self.assertEqual(r._listeners, set())
            self.assertIsNone(r.snapshot())
        finally:
            r.backend.close = original

    async def test_closed_runtime_unavailable(self):
        r = await self.start(True)
        removed = []
        r.remove_tick = lambda: removed.append(True)
        await r.close()
        self.assertEqual(removed, [True])
        self.assertIsNone(r.snapshot())
        self.assertIsNone(r.sensor('temperature'))
        with self.assertRaises(RuntimeError):
            await r.execute('window_duration', minutes=30)

    async def test_diagnostics_only_boolean_no_details(self):
        r = await self.start(True)
        self.assertEqual(
            set(r.diagnostics()), {'initialized', 'connected', 'live_ready', 'pending_write', 'simulation', 'closed'}
        )
        self.assertTrue(all(type(v) is bool for v in r.diagnostics().values()))

    async def test_existing_missing_marker_not_recreated(self):
        (self.path / 'pending.json').unlink()
        with self.assertRaises(FileNotFoundError):
            await self.start()
        self.assertFalse((self.path / 'pending.json').exists())

    async def test_entry_bound_storage_and_traversal(self):
        another = create_entry_directory(str(self.root))
        self.assertNotEqual(another, self.token)
        self.assertNotEqual(entry_directory(str(self.root), another), self.path)
        with self.assertRaises(EntryStoreError):
            entry_directory(str(self.root), '../abc')

    async def test_entry_symlink_rejected(self):
        name = 'f' * 32
        (self.path.parent / name).symlink_to(self.path, target_is_directory=True)
        with self.assertRaises(OSError):
            entry_directory(str(self.root), name)

    async def test_reload_preserves_pending_and_no_demo_persistence(self):
        r = await self.start(True)
        await r.execute('window_duration', minutes=30)
        await self.store.save_pending(True)
        await r.close()
        r = await self.start()
        self.assertTrue(r.controller.pending)
        self.assertEqual(r.snapshot().open_window_duration, 15)  # synthetic values reset


class RemoveEntryDirectoryTests(unittest.TestCase):
    """Deleting an entry removes only its own private directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_removes_own_directory_only(self):
        mine, other = create_entry_directory(str(self.root)), create_entry_directory(str(self.root))
        path = entry_directory(str(self.root), mine)
        (path / 'server.key').write_bytes(b'secret')
        self.assertTrue(remove_entry_directory(str(self.root), mine))
        self.assertFalse(path.exists())
        self.assertTrue(entry_directory(str(self.root), other).exists())
        self.assertFalse(remove_entry_directory(str(self.root), mine))  # already gone

    def test_rejects_symlink_and_bad_token(self):
        outside = self.root / 'outside'
        outside.mkdir(mode=0o700)
        (outside / 'keep').write_bytes(b'x')
        create_entry_directory(str(self.root))
        link = 'a' * 32
        os.symlink(outside, self.root / '.storage' / 'cosa_local' / link)
        with self.assertRaises(OSError):
            remove_entry_directory(str(self.root), link)
        with self.assertRaises(EntryStoreError):
            remove_entry_directory(str(self.root), '../outside')
        self.assertTrue((outside / 'keep').exists())
