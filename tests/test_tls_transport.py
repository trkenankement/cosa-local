"""Real loopback TCP/TLS/MQTT, synthetic Cosa peer, ephemeral test certificates."""

import asyncio
import json
from pathlib import Path
import secrets
import shutil
import ssl
import subprocess
import tempfile
import unittest

from custom_components.cosa_local.protocol_core import mqtt_wire as w, protocol as p
from custom_components.cosa_local.protocol_core.bootstrap import AutoStartup, DeviceState, import_bootstrap
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.runtime import StaleState, Unavailable, UncertainWrite
from custom_components.cosa_local.protocol_core.transport import LocalMQTT, PeerAuth, server_context
from tests.test_local_auto import NODE_REQ as REQ, bootstrap

ID = p.DeviceIdentity('a' * 24, 'b' * 24, 'c' * 24)
SUBS = (ID.control_topic, '/remote/' + ID.endpoint, '/device/' + ID.receiver, '/subscription/' + ID.receiver)
NODE_TOPIC = '/node/' + ID.endpoint
EVENT_TOPIC = '/event/' + ID.endpoint
PROFILES = {'home': 22, 'sleep': 19, 'away': 17, 'custom': 23}
PROGRAM = ','.join(['2' * 96] * 7)


def encode(obj):
    return json.dumps(obj, separators=(',', ':')).encode()


async def until(condition, timeout=5.0):
    """Wait until condition() is true or the timeout passes (the caller asserts)."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not condition() and loop.time() < deadline:
        await asyncio.sleep(0.001)


def startup(identity=ID):
    """Startup settings of the synthetic device; without the relay schedule, which is sent after a pause."""
    template = import_bootstrap(bootstrap())
    template['configRelaySchedule'] = None
    return AutoStartup(template, DeviceState(identity))


@unittest.skipUnless(shutil.which('openssl'), 'OpenSSL CLI needed for ephemeral test certificates')
class TransportTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.path = Path(cls.tmp.name)

        def run(*args):
            subprocess.run(
                ['openssl', *args],
                cwd=cls.path,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )

        run(
            'req',
            '-x509',
            '-newkey',
            'rsa:2048',
            '-nodes',
            '-days',
            '2',
            '-subj',
            '/CN=Fixture CA',
            '-keyout',
            'ca.key',
            '-out',
            'ca.pem',
            '-addext',
            'basicConstraints=critical,CA:TRUE',
            '-addext',
            'keyUsage=critical,keyCertSign,cRLSign',
            '-addext',
            'subjectKeyIdentifier=hash',
        )
        run(
            'req',
            '-newkey',
            'rsa:2048',
            '-nodes',
            '-subj',
            '/CN=localhost',
            '-keyout',
            'server.key',
            '-out',
            'server.csr',
        )
        (cls.path / 'server.ext').write_text(
            'basicConstraints=CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n'
            'keyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost\n'
        )
        run(
            'x509',
            '-req',
            '-in',
            'server.csr',
            '-CA',
            'ca.pem',
            '-CAkey',
            'ca.key',
            '-CAcreateserial',
            '-days',
            '2',
            '-out',
            'server.pem',
            '-extfile',
            'server.ext',
        )

    async def asyncSetUp(self):
        self.storage = tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        self.store = FilePendingStore(self.storage.name)
        await self.store.provision_new()
        await self.store.save_pending(False)
        self.password = secrets.token_bytes(32)
        self.auth = PeerAuth.enroll(w.Connect('fixture-client', 'fixture-user', self.password, 60))
        self.t = None
        self.clients = []

    def ctx(self):
        return server_context(str(self.path / 'server.pem'), str(self.path / 'server.key'))

    async def start(self):
        self.auto = startup()
        self.t = LocalMQTT(
            ID,
            self.auth,
            self.ctx(),
            self.store,
            auto=self.auto,
            auto_reconcile=True,
            packet_timeout=3,
            connect_timeout=2,
            command_timeout=0.45,
        )
        self.port = await self.t.start('127.0.0.1', 0)

    async def asyncTearDown(self):
        for writer in self.clients:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 1)
            except (OSError, TimeoutError):
                writer.transport.abort()
        if self.t:
            await asyncio.wait_for(self.t.close(), 3)

    async def socket(self):
        ctx = ssl.create_default_context(cafile=str(self.path / 'ca.pem'))
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        r, wr = await asyncio.wait_for(
            asyncio.open_connection('127.0.0.1', self.port, ssl=ctx, server_hostname='localhost'), 2
        )
        self.clients.append(wr)
        return r, wr

    async def receive(self, r):
        return await asyncio.wait_for(w.read_packet(r), 2)

    async def send(self, wr, packet):
        wr.write(packet)
        await wr.drain()

    def login(self, *, password=None, client_id='fixture-client'):
        body = w.text_field('MQTT') + bytes((4, 0xC2, 0, 60)) + w.text_field(client_id)
        body += w.text_field('fixture-user') + w.field_bytes(self.password if password is None else password)
        return w.packet(0x10, body)

    async def connect(self, **login):
        r, wr = await self.socket()
        await self.send(wr, self.login(**login))
        return r, wr, await self.receive(r)

    async def message(self, r):
        """The next publication as (topic, action)."""
        topic, raw = w.parse_publish(*(await self.receive(r)))
        return topic, w.decode_json(raw)['action']

    async def event(self, wr, obj, topic=ID.telemetry_topic):
        await self.send(wr, w.publish_packet(topic, encode(obj)))

    async def telemetry(self, wr, **fields):
        await self.event(wr, {'action': 'telemetries', 'telemetries': {'endpoint': ID.endpoint, **fields}})

    async def subscribe(self, r, wr, topics=SUBS):
        await self.send(wr, w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in topics)))
        return await self.receive(r)

    async def boot(self, r, wr):
        self.assertEqual(await self.subscribe(r, wr), (0x90, b'\x00\x01' + b'\x00' * 4))
        self.assertEqual(await self.message(r), (ID.control_topic, 'config'))
        self.assertEqual(await self.message(r), ('/subscription/' + ID.receiver, 'subscription'))
        await self.event(wr, {'action': 'nodeSetup', 'node': REQ}, NODE_TOPIC)
        self.assertEqual(await self.message(r), (ID.control_topic, 'nodeSetup'))
        await self.telemetry(
            wr,
            device=ID.receiver,
            mode='manual',
            option='home',
            operationMode='heating',
            targetTemperature=22,
            pairState='connected',
            failState='false',
            combiState='off',
            openWindowState=False,
            rollback={},
            rollbackAt='',
            openWindowEnable=True,
            openWindowDuration=15,
            schedule=PROGRAM,
            schedulePresetType=4,
        )
        await self.event(wr, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        await self.telemetry(wr, node=ID.node, temperature=23.8, humidity=54.4, powerSource='battery')
        await self.telemetry(wr, childLock=False)
        await self.send(wr, w.packet(0xC0))
        self.assertEqual(await self.receive(r), (0xD0, b''))
        self.assertIsNotNone(self.t.controller.snapshot())

    async def ready(self):
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        await self.boot(r, wr)
        return r, wr

    async def disconnect(self, r, wr):
        await self.send(wr, w.packet(0xE0))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        for _ in range(50):
            if self.t._task and self.t._task.done():
                break
            await asyncio.sleep(0.01)

    async def test_live_socket_duration_write_and_readonly_lock(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        self.assertFalse(c.snapshot().child_lock)
        await self.telemetry(wr, childLock=True)
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        self.assertTrue(c.snapshot().child_lock)
        task = asyncio.create_task(c.execute('window_duration', minutes=30))
        head, body = await self.receive(r)
        topic, raw = w.parse_publish(head, body)
        self.assertEqual(topic, ID.control_topic)
        self.assertEqual(w.decode_json(raw), {'action': 'updates', 'updates': {'openWindowDuration': 30}})
        self.assertTrue(await self.store.load_pending())
        await self.telemetry(wr, endpoint='d' * 24, openWindowDuration=30)
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        self.assertFalse(task.done())
        await self.telemetry(wr, device=ID.receiver, openWindowDuration=30)
        self.assertEqual((await task).result, 'confirmed')
        self.assertFalse(await self.store.load_pending())
        self.assertEqual(c.snapshot().open_window_duration, 30)
        with self.assertRaises(ValueError):
            await c.execute('child_lock', enabled=False)
        await self.disconnect(r, wr)
        self.assertIsNone(c.snapshot())

    async def test_ventilation_two_commands_on_same_tls_session(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        sid = c.session
        task = asyncio.create_task(c.execute('ventilation_on'))
        _, raw = w.parse_publish(*(await self.receive(r)))
        u = w.decode_json(raw)['updates']
        self.assertEqual(u['mode'], 'ventilation')
        self.assertEqual(u['rollback'], {'mode': 'manual', 'option': 'home'})
        await self.telemetry(
            wr,
            mode='ventilation',
            option='home',
            operationMode='heating',
            targetTemperature=22,
            rollback=u['rollback'],
            rollbackAt=u['rollbackAt'],
            openWindowState=False,
        )
        self.assertEqual((await task).result, 'confirmed')
        task = asyncio.create_task(c.execute('ventilation_off'))
        _, raw = w.parse_publish(*(await self.receive(r)))
        u = w.decode_json(raw)['updates']
        self.assertEqual(u['mode'], 'manual')
        await self.telemetry(
            wr,
            mode='manual',
            option='home',
            operationMode='heating',
            targetTemperature=22,
            rollback={},
            rollbackAt='',
            openWindowState=False,
        )
        self.assertEqual((await task).result, 'confirmed')
        self.assertEqual(c.session, sid)
        self.assertEqual(c.snapshot().open_window_duration, 15)

    async def test_stop_window_ventilation_from_weekly_schedule_over_tls(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        await self.telemetry(
            wr,
            mode='ventilation',
            option='home',
            operationMode='heating',
            targetTemperature=22,
            rollback={'mode': 'schedule', 'option': 'home'},
            rollbackAt='2026-12-05T22:24:00.000Z',
            openWindowState=True,
        )
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        before = c.snapshot()
        task = asyncio.create_task(c.execute('ventilation_off'))
        topic, raw = w.parse_publish(*(await self.receive(r)))
        self.assertEqual(topic, ID.control_topic)
        self.assertEqual(
            w.decode_json(raw)['updates'],
            {
                'mode': 'schedule',
                'previousMode': 'ventilation',
                'previousOption': 'home',
                'previousOperationMode': 'heating',
                'rollback': None,
                'rollbackAt': None,
            },
        )
        await self.telemetry(
            wr,
            mode='schedule',
            option='sleep',
            operationMode='heating',
            targetTemperature=19,
            rollback={},
            rollbackAt='',
            openWindowState=False,
        )
        self.assertEqual((await task).result, 'confirmed')
        after = c.snapshot()
        self.assertEqual(
            (after.mode, after.option, after.program, after.profiles),
            ('schedule', 'sleep', before.program, before.profiles),
        )
        self.assertFalse(await self.store.load_pending())

    async def test_profile_and_program_writes_same_session(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        sid = c.session
        task = asyncio.create_task(c.execute('temperature', profile='sleep', value=19.2))
        _, raw = w.parse_publish(*(await self.receive(r)))
        u = w.decode_json(raw)['updates']
        self.assertEqual(u['sleepTemperature'], 19.2)
        await self.event(wr, {'action': 'deviceSetTemp', 'targetTemperatures': {**PROFILES, 'sleep': 19.2}})
        await self.telemetry(wr, mode='manual', option='home', operationMode='heating', targetTemperature=22)
        self.assertEqual((await task).result, 'confirmed')
        expected = p.WeeklyProgram.decode(PROGRAM).edit_slot(6, 95, 'custom').encode()
        task = asyncio.create_task(c.execute('program', schedule=expected))
        _, raw = w.parse_publish(*(await self.receive(r)))
        u = w.decode_json(raw)['updates']
        self.assertEqual(u, {'schedule': expected, 'schedulePresetType': 4})
        await self.telemetry(wr, schedule=expected, schedulePresetType=4)
        self.assertEqual((await task).result, 'confirmed')
        self.assertEqual(c.session, sid)
        self.assertEqual(c.snapshot().program.encode(), expected)
        self.assertFalse(await self.store.load_pending())

    async def test_program_draft_real_tls(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        sid = c.session
        rows = ['3' * 96] * 7
        task = asyncio.create_task(c.apply_program_draft(c.program_revision(), rows))
        _, raw = w.parse_publish(*(await self.receive(r)))
        u = w.decode_json(raw)['updates']
        self.assertEqual(u, {'schedule': ','.join(rows), 'schedulePresetType': 4})
        self.assertTrue(await self.store.load_pending())
        await self.telemetry(wr, schedule=u['schedule'], schedulePresetType=4)
        self.assertEqual(
            await task, {'result': 'confirmed', 'confirmed': 672, 'requested': 672, 'pending': False, 'conflict': False}
        )
        self.assertEqual(c.session, sid)
        self.assertEqual(list(c.snapshot().program.rows), rows)
        self.assertFalse(await self.store.load_pending())

    async def test_state_change_before_wire_send_fails_closed(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        # Hold the wire lock until an independently originated matching state
        # arrives. It must not be mistaken for the result of a new write.
        lock = self.t._session.send_lock
        await lock.acquire()
        try:
            task = asyncio.create_task(c.execute('window_duration', minutes=30))
            # The pending marker is saved (fsync) in a worker thread before the
            # confirmation exists; that can take well over 50 ms on a busy CI
            # runner, so wait on the condition with a deadline, not a step count.
            await until(lambda: c._confirmation is not None)
            self.assertIsNotNone(c._confirmation)
            await self.telemetry(wr, openWindowDuration=30)
            await until(lambda: c.snapshot().open_window_duration == 30)
            self.assertEqual(c.snapshot().open_window_duration, 30)
        finally:
            lock.release()
        with self.assertRaises(StaleState):
            await task
        self.assertFalse(await self.store.load_pending())  # nothing sent, nothing unconfirmed
        await self.send(wr, w.packet(0xC0))
        self.assertEqual(await self.receive(r), (0xD0, b''))  # no updates packet

    async def test_untrusted_client_id(self):
        await self.start()
        r, wr, ack = await self.connect(client_id='different-client')
        self.assertEqual(ack, (0x20, b'\x00\x05'))
        self.assertIsNone(self.t.controller.session)

    async def test_malformed_json_disconnect_without_command(self):
        await self.start()
        r, wr = await self.ready()
        await self.send(wr, w.publish_packet(ID.telemetry_topic, b'{"action":"telemetries","action":"updates"}'))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        self.assertIsNone(self.t.controller.snapshot())
        self.assertFalse(await self.store.load_pending())

    async def test_wrong_credentials_do_not_lock_the_device_out(self):
        await self.start()
        r, wr, ack = await self.connect(password=b'wrong-fixture')
        self.assertEqual(ack, (0x20, b'\x00\x05'))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        self.assertIsNone(self.t.controller.session)
        for _ in range(50):
            if self.t._task and self.t._task.done():
                break
            await asyncio.sleep(0.01)
        await self.ready()

    async def test_incomplete_subscription_cannot_expose_controls(self):
        await self.start()
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        await self.subscribe(r, wr, (ID.control_topic,))
        await self.receive(r)
        await self.event(wr, {'action': 'nodeSetup', 'node': REQ}, NODE_TOPIC)
        await self.receive(r)
        await self.telemetry(
            wr,
            device=ID.receiver,
            mode='manual',
            option='home',
            operationMode='heating',
            targetTemperature=22,
            pairState='connected',
            failState='false',
            combiState='off',
            openWindowState=False,
            rollback={},
            rollbackAt='',
            openWindowEnable=True,
            openWindowDuration=15,
            schedule=PROGRAM,
            schedulePresetType=4,
        )
        await self.event(wr, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        await self.telemetry(wr, node=ID.node, temperature=23.8, humidity=54.4)
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        self.assertIsNone(self.t.controller.snapshot())
        self.assertIsNotNone(self.t.controller.live.snapshot())
        with self.assertRaises(Unavailable):
            await self.t.controller.execute('window_duration', minutes=30)
        await self.subscribe(r, wr, SUBS[1:])
        self.assertEqual(await self.message(r), ('/subscription/' + ID.receiver, 'subscription'))
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        self.assertIsNotNone(self.t.controller.snapshot())

    async def test_unapproved_subscription_and_no_duplicate_config(self):
        await self.start()
        r, wr = await self.ready()
        self.assertEqual(
            await self.subscribe(r, wr, ('/#', '/other', ID.control_topic)), (0x90, b'\x00\x01\x80\x80\x00')
        )
        await self.send(wr, w.packet(0xC0))
        self.assertEqual(await self.receive(r), (0xD0, b''))

    async def test_disconnect_during_write_persists_pending_no_retry(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        task = asyncio.create_task(c.execute('window_duration', minutes=30))
        await self.receive(r)
        await self.disconnect(r, wr)
        with self.assertRaises(UncertainWrite):
            await task
        self.assertTrue(await FilePendingStore(self.storage.name).load_pending())
        with self.assertRaises(Unavailable):
            await c.execute('window_duration', minutes=30)

    async def test_retained_publication_disconnect(self):
        await self.start()
        r, wr = await self.ready()
        await self.send(wr, w.packet(0x31, w.text_field(ID.telemetry_topic) + b'{}'))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        self.assertIsNone(self.t.controller.snapshot())

    async def test_wrong_node_no_bootstrap_response(self):
        await self.start()
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        await self.subscribe(r, wr)
        self.assertEqual((await self.message(r))[1], 'config')
        self.assertEqual((await self.message(r))[1], 'subscription')
        await self.event(wr, {'action': 'nodeSetup', 'node': {**REQ, 'serialNo': 'wrong-fixture'}}, NODE_TOPIC)
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        self.assertIsNone(self.t.controller.snapshot())

    async def test_raw_publish_denied_and_state_preserved(self):
        await self.start()
        r, wr = await self.ready()
        c = self.t.controller
        with self.assertRaises(UncertainWrite):
            await self.t.publish(
                c.session, ID.control_topic, encode({'action': 'updates', 'updates': {'relayActive': True}})
            )
        await self.send(wr, w.packet(0xC0))
        self.assertEqual(await self.receive(r), (0xD0, b''))
        self.assertFalse(c.pending)
        self.assertEqual(c.snapshot().target, 22)

    async def test_slow_unauthenticated_peer_does_not_own_slot(self):
        await self.start()
        slow, slow_writer = await self.socket()
        # The slow connection completed TLS but sends no MQTT CONNECT.
        r, wr = await self.ready()
        sid = self.t.controller.session
        self.assertIsNotNone(sid)
        self.assertEqual(len(self.t._handlers), 2)
        # The waiting socket may not displace the session without the device's own login.
        await self.send(slow_writer, self.login(password=b'wrong-fixture'))
        self.assertEqual(await asyncio.wait_for(slow.read(1), 2), b'')
        self.assertEqual(self.t.controller.session, sid)
        await self.send(wr, w.packet(0xC0))
        self.assertEqual(await self.receive(r), (0xD0, b''))

    async def test_application_admission_cap_and_shutdown(self):
        await self.start()
        self.t.MAX_PER_PEER = self.t.MAX_HANDLERS  # every test client is 127.0.0.1
        waiting = [await self.socket() for _ in range(self.t.MAX_HANDLERS)]
        for _ in range(100):
            if len(self.t._handlers) == self.t.MAX_HANDLERS:
                break
            await asyncio.sleep(0.001)
        self.assertEqual(len(self.t._handlers), self.t.MAX_HANDLERS)
        # Capacity is now enforced *before* any TLS handshake.
        with self.assertRaises(OSError):
            await self.socket()
        self.assertIsNone(self.t.controller.session)
        await self.t.close()
        self.assertEqual(self.t._handlers, {})
        for reader, writer in waiting:
            self.assertEqual(await asyncio.wait_for(reader.read(1), 2), b'')

    async def test_listener_close_active_session(self):
        await self.start()
        r, wr = await self.ready()
        await asyncio.wait_for(self.t.close(), 3)
        self.assertIsNone(self.t.controller.snapshot())
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')

    async def test_one_peer_cannot_take_every_slot(self):
        await self.start()
        for _ in range(self.t.MAX_PER_PEER):
            r, wr = await asyncio.open_connection('127.0.0.1', self.port)
            self.clients.append(wr)
        for _ in range(100):
            if len(self.t._connections) == self.t.MAX_PER_PEER:
                break
            await asyncio.sleep(0.001)
        r, wr = await asyncio.open_connection('127.0.0.1', self.port)
        self.clients.append(wr)
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')  # closed before TLS
        self.assertEqual(len(self.t._connections), self.t.MAX_PER_PEER)
        self.assertLess(self.t.MAX_PER_PEER, self.t.MAX_HANDLERS)

    async def test_idle_hosts_cannot_lock_the_device_out(self):
        await self.start()
        idle = []
        for src in ('127.0.0.2', '127.0.0.3'):
            for _ in range(self.t.MAX_PER_PEER):
                r, wr = await asyncio.open_connection('127.0.0.1', self.port, local_addr=(src, 0))
                idle.append(r)
                self.clients.append(wr)
        for _ in range(100):
            if len(self.t._connections) == self.t.MAX_HANDLERS:
                break
            await asyncio.sleep(0.001)
        self.assertEqual(len(self.t._connections), self.t.MAX_HANDLERS)
        # A new host is admitted by dropping the oldest unauthenticated socket.
        r, wr = await asyncio.open_connection('127.0.0.1', self.port, local_addr=('127.0.0.4', 0))
        self.clients.append(wr)
        self.assertEqual(await asyncio.wait_for(idle[0].read(1), 2), b'')
        for _ in range(100):
            if '127.0.0.4' in self.t._peers.values():
                break
            await asyncio.sleep(0.001)
        self.assertIn('127.0.0.4', self.t._peers.values())
        self.assertLessEqual(len(self.t._connections), self.t.MAX_HANDLERS)

    async def test_pre_tls_admission_limit_and_close(self):
        await self.start()
        self.t.MAX_PER_PEER = self.t.MAX_HANDLERS
        waiting = []
        for _ in range(self.t.MAX_HANDLERS):
            r, wr = await asyncio.open_connection('127.0.0.1', self.port)
            waiting.append((r, wr))
            self.clients.append(wr)
        for _ in range(100):
            if len(self.t._connections) == self.t.MAX_HANDLERS:
                break
            await asyncio.sleep(0.001)
        self.assertEqual(len(self.t._connections), self.t.MAX_HANDLERS)
        self.assertEqual(len(self.t._handlers), 0)  # raw TCP, no TLS yet
        with self.assertRaises(OSError):
            await self.socket()
        self.assertIsNone(self.t.controller.session)
        await self.t.close()
        self.assertEqual(self.t._connections, {})
        self.assertIsNone(self.t._listener)
        for r, wr in waiting:
            self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')

    async def test_tls_handshake_timeout_releases_capacity(self):
        await self.start()
        self.t.connect_timeout = 0.2
        r, wr = await asyncio.open_connection('127.0.0.1', self.port)
        self.clients.append(wr)
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        for _ in range(100):
            if not self.t._connections:
                break
            await asyncio.sleep(0.001)
        self.assertEqual(self.t._connections, {})
        await self.ready()

    async def test_packet_flood_disconnects_and_keeps_pending(self):
        await self.start()
        self.t.PACKET_RATE = 0.001
        self.t.PACKET_BURST = 16
        r, wr = await self.ready()
        c = self.t.controller
        task = asyncio.create_task(c.execute('window_duration', minutes=30))
        _, raw = w.parse_publish(*(await self.receive(r)))
        self.assertEqual(w.decode_json(raw)['updates']['openWindowDuration'], 30)
        self.assertTrue(await self.store.load_pending())
        # Many legal MQTT packets from the authenticated synthetic peer.
        await self.send(wr, w.packet(0xC0) * 64)
        await asyncio.wait_for(r.read(), 2)
        with self.assertRaises(UncertainWrite):
            await task
        self.assertTrue(await self.store.load_pending())
        self.assertIsNone(c.snapshot())

    async def test_byte_flood_disconnects(self):
        await self.start()
        self.t.BYTE_RATE = 0.001
        self.t.BYTE_BURST = 8192
        r, wr = await self.ready()
        # Event channel is discarded but must still consume byte allowance.
        await self.send(wr, w.publish_packet('/event/' + ID.endpoint, b'x' * 8192))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        self.assertIsNone(self.t.controller.snapshot())
        self.assertFalse(await self.store.load_pending())

    async def test_reconnect_repeats_the_reported_settings(self):
        await self.start()
        r, wr = await self.ready()
        await self.telemetry(wr, openWindowDuration=45)
        await self.send(wr, w.packet(0xC0))
        await self.receive(r)
        await self.disconnect(r, wr)
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        await self.subscribe(r, wr)
        _, raw = w.parse_publish(*(await self.receive(r)))
        self.assertEqual(w.decode_json(raw)['endpoint']['openWindowDuration'], 45)

    async def test_configuration_guards(self):
        for digest in (None, b'short', 'x' * 32):
            with self.assertRaises(ValueError):
                PeerAuth('fixture-client', credential_digest=digest, credentials_salt=b's' * 32)
        with self.assertRaises(ValueError):
            PeerAuth('', credential_digest=b'x' * 32, credentials_salt=b's' * 32)
        with self.assertRaises(ValueError):
            PeerAuth('fixture-client', credential_digest=b'x' * 32, credentials_salt=b'short')
        other = p.DeviceIdentity('d' * 24, ID.receiver, ID.node)
        client = ssl.create_default_context()
        for identity, context, limits in (
            (other, self.ctx(), {}),  # startup settings of another device
            (ID, client, {}),
            (ID, self.ctx(), {'packet_timeout': 0}),
            (ID, self.ctx(), {'connect_timeout': 31}),
        ):
            with self.assertRaises(ValueError):
                LocalMQTT(identity, self.auth, context, self.store, auto=startup(), **limits)
        for host in ('0.0.0.0', '::', 'localhost', '8.8.8.8', 'fe80::1%eth0', None):
            self.assertFalse(LocalMQTT._local_host(host))
        self.assertTrue(LocalMQTT._local_host('192.168.1.5'))
        self.assertTrue(LocalMQTT._local_host('127.0.0.1'))
        await self.start()
        with self.assertRaises(ValueError):
            await self.t.start('127.0.0.1', 0)  # already listening
        with self.assertRaises(ValueError):
            self.t.open_pairing(0)

    async def test_debug_log_tells_what_came_in_without_naming_the_home(self):
        await self.start()
        with self.assertLogs('custom_components.cosa_local', 'DEBUG') as logged:
            r, wr = await self.ready()
            await self.telemetry(wr, temperature=20.7, humidity=51, hasTime='nuvia')
            details = {'bootReason': 'poweron', 'ssid': 'HomeNetwork'}
            await self.event(wr, {'action': 'event', 'event': {'event': 'boot', 'details': details}}, EVENT_TOPIC)
            await self.event(wr, {'action': 'event', 'event': {'event': 'HomeNetwork!', 'details': 5}}, EVENT_TOPIC)
            await self.event(wr, {'action': 'hello'}, 'somewhere/HomeNetwork')
            await self.event(wr, {'action': 'hello'}, ID.telemetry_topic)
            await self.telemetry(wr, node=ID.node, batteryVoltage=3.1)
            await self.send(wr, w.packet(0xC0))
            self.assertEqual(await self.receive(r), (0xD0, b''))  # none of it ends the session
        text = '\n'.join(logged.output)
        self.assertIn("event boot {'bootReason': 'poweron'}", text)
        self.assertIn('ignored publication on', text)
        for private in ('HomeNetwork', ID.endpoint, ID.receiver, ID.node, REQ['macAddress'], REQ['serialNo']):
            self.assertNotIn(private, text)

    async def test_weather_question_is_answered_only_with_a_real_temperature(self):
        await self.start()
        r, wr = await self.ready()

        def fail():
            raise RuntimeError('synthetic')

        for source in (None, fail, lambda: None, lambda: 'mild', lambda: 90, lambda: True):
            self.t.outdoor_temperature = source
            await self.event(wr, {'action': 'WeatherInfoRequest'}, EVENT_TOPIC)
        self.t.outdoor_temperature = lambda: 7.46
        await self.event(wr, {'action': 'WeatherInfoRequest'}, EVENT_TOPIC)
        _, raw = w.parse_publish(*(await self.receive(r)))  # the first and only answer
        self.assertEqual(w.decode_json(raw), {'action': 'WeatherInfoResponse', 'updates': {'temperature': 7.5}})

    async def test_unknown_packet_ends_the_session(self):
        await self.start()
        r, wr = await self.ready()
        await self.send(wr, w.packet(0xA2, b'\x00\x01'))
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')

    async def test_nothing_to_drop_without_a_session(self):
        await self.start()
        await self.t.drop_session()
        self.assertFalse(await self.t._take_over())
        r, wr = await self.ready()
        session = self.t._session
        await self.t.drop_session()
        self.assertEqual(await asyncio.wait_for(r.read(1), 2), b'')
        with self.assertRaises(ConnectionError):
            await self.t._send(session, b'late')

    async def test_port_in_use_is_reported_and_closed(self):
        await self.start()
        second = LocalMQTT(ID, self.auth, self.ctx(), self.store, auto=startup())
        with self.assertRaises(OSError):
            await second.start('127.0.0.1', self.port)
        self.assertIsNone(second._listener)
        await second.close()
