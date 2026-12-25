"""HA adapter pure-Python tests, not tests in an installed Home Assistant Core."""

import asyncio
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import unittest

from custom_components.cosa_local.ha_runtime import create_runtime
from custom_components.cosa_local.private import (
    create_entry_directory,
    entry_directory,
    load_enrollment,
    EnrollmentError,
    remove_entry_directory,
)
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.runtime import Unavailable
from custom_components.cosa_local.protocol_core.transport import PeerAuth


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
            await self.runtime.reconcile()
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
        with self.assertRaises(ValueError):
            r.approve()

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
        with self.assertRaises(EnrollmentError):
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


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL CLI for synthetic fixture only')
class EnrollmentTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.certdir = Path(cls.tmp.name)
        subprocess.run(
            [
                'openssl',
                'req',
                '-x509',
                '-newkey',
                'rsa:2048',
                '-nodes',
                '-days',
                '1',
                '-subj',
                '/CN=Local fixture',
                '-keyout',
                str(cls.certdir / 'server.key'),
                '-out',
                str(cls.certdir / 'server.pem'),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / '.storage').mkdir()
        token = create_entry_directory(str(self.root))
        self.store = FilePendingStore(entry_directory(str(self.root), token))
        await self.store.provision_new()
        self.data = {'kind': 'device', 'storage': token, 'profile': 'fixture'}
        base = self.root / 'cosa_local_private'
        base.mkdir(mode=0o700)
        self.profile = base / 'fixture'
        self.profile.mkdir(mode=0o700)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        identity = {'endpoint': 'a' * 24, 'receiver': 'b' * 24, 'node': 'c' * 24}
        self.enrollment = {
            'version': 1,
            'host': '127.0.0.1',
            'port': port,
            'identity': identity,
            'client_id': 'fixture-client',
            'credential_digest_sha256': PeerAuth.digest_credentials('fixture-user', secrets.token_bytes(32)).hex(),
        }
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        self.write(
            'config.json',
            json.dumps(
                {
                    'action': 'config',
                    'device': {'id': identity['receiver'], 'version': '3.4.0', 'hardwareVersion': 'KKU1_230V'},
                    'endpoint': {
                        'operationMode': 'heating',
                        'mode': 'manual',
                        'option': 'home',
                        'targetTemperature': 22,
                    },
                }
            ).encode(),
        )
        self.write(
            'node_setup.json',
            json.dumps(
                {
                    'action': 'nodeSetup',
                    'node': {
                        'device': identity['receiver'],
                        'endpoint': identity['endpoint'],
                        'id': identity['node'],
                        'macAddress': '02:00:00:00:00:01',
                        'name': 'Synthetic node',
                        'version': '3.4.0',
                        'serialNo': 'fixture-node',
                    },
                }
            ).encode(),
        )
        for name in ('server.pem', 'server.key'):
            self.write(name, (self.certdir / name).read_bytes())

    def write(self, name, raw):
        path = self.profile / name
        path.write_bytes(raw)
        path.chmod(0o600)

    async def test_physical_entry_no_automatic_startup(self):
        r = await create_runtime(str(self.root), self.data, asyncio.to_thread)
        try:
            self.assertFalse(r.simulation)
            self.assertIsNone(r.snapshot())
            self.assertIsNone(r.backend._approval)
            self.assertTrue(r.controller.pending)
            self.assertTrue(r.diagnostics()['discovery_enabled'])
            self.assertTrue(r.diagnostics()['startup_approval_required'])
            self.assertFalse(r.diagnostics()['discovery_peer_recent'])
            self.assertTrue(all(type(v) is bool for v in r.diagnostics().values()))
            with self.assertRaises(Unavailable):
                await r.reconcile()
            r.approve()
            self.assertIsNotNone(r.backend._approval)
        finally:
            await r.close()
        self.assertIsNone(r.backend._approval)
        self.assertTrue(await self.store.load_pending())

    async def test_offline_enrollment_preflight_is_not_live_proof(self):
        from tools.setup_preflight import inspect_enrollment

        result = inspect_enrollment(str(self.root), 'fixture')
        self.assertTrue(result['enrollment_files_valid'])
        self.assertTrue(result['local_tls_context_valid'])
        self.assertTrue(result['mqtt_credential_check_configured'])
        self.assertFalse(result['client_certificate_check_configured'])
        self.assertFalse(result['device_authentication_verified'])
        self.assertFalse(result['device_server_trust_verified'])
        self.assertFalse(result['network_reachability_verified'])
        self.assertFalse(result['startup_approved'])
        self.assertTrue(all(type(v) is bool for v in result.values()))

    async def test_v2_discovery_profile_without_mutable_startup_files(self):
        self.enrollment.update(version=2, startup_policy='discovery_only')
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        (self.profile / 'config.json').unlink()
        (self.profile / 'node_setup.json').unlink()
        self.assertIsNone(load_enrollment(str(self.root), 'fixture').plan)
        from tools.setup_preflight import inspect_enrollment

        report = inspect_enrollment(str(self.root), 'fixture')
        self.assertTrue(report['discovery_only'])
        self.assertFalse(report['startup_approved'])
        r = await create_runtime(str(self.root), self.data, asyncio.to_thread)
        try:
            self.assertTrue(r.diagnostics()['discovery_only'])
            self.assertFalse(r.diagnostics()['startup_approval_required'])
            self.assertIsNone(r.snapshot())
            with self.assertRaises(ValueError):
                r.approve()
            with self.assertRaises(Unavailable):
                await r.reconcile()
            self.assertTrue(await self.store.load_pending())
        finally:
            await r.close()

    async def test_v2_rejects_unsafe_policy_and_missing_auth(self):
        self.enrollment.update(version=2, startup_policy='auto')
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')
        self.enrollment['startup_policy'] = 'discovery_only'
        self.enrollment.pop('credential_digest_sha256')
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')

    async def test_reject_missing_auth(self):
        self.enrollment.pop('credential_digest_sha256')
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')

    async def test_reject_public_bind(self):
        self.enrollment['host'] = '0.0.0.0'
        self.write('enrollment.json', json.dumps(self.enrollment).encode())
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')

    async def test_reject_readable_key(self):
        (self.profile / 'server.key').chmod(0o644)
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')

    async def test_reject_symlink_startup_file(self):
        f = self.profile / 'config.json'
        f.rename(self.profile / 'old.json')
        f.symlink_to(self.profile / 'old.json')
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')

    async def test_reject_path_escape(self):
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), '../fixture')

    async def test_reject_duplicate_json_key(self):
        self.write('enrollment.json', b'{"version":1,"version":1}')
        with self.assertRaises(EnrollmentError):
            load_enrollment(str(self.root), 'fixture')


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
        with self.assertRaises(EnrollmentError):
            remove_entry_directory(str(self.root), '../outside')
        self.assertTrue((outside / 'keep').exists())
