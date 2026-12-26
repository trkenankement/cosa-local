"""Automatic local operation: ESPTouch, /configure, DNS/clock, template, pairing.

Synthetic identities and loopback sockets only; no device, router or internet.
"""

import asyncio
from datetime import datetime, timezone
import errno
import hmac
import ipaddress
import json
import os
from pathlib import Path
import ssl
import struct
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from custom_components.cosa_local.protocol_core import esptouch, native_config, local_services as ls, mqtt_wire as w
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.bootstrap import (
    AutoStartup,
    DeviceState,
    TemplateError,
    import_bootstrap,
)
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.runtime import Unavailable
from custom_components.cosa_local.protocol_core.transport import LocalMQTT, PeerAuth

E, R, N = 'a' * 24, 'b' * 24, 'c' * 24
ID = p.DeviceIdentity(E, R, N)
NODE_REQ = {'device': R, 'macAddress': '02:00:00:00:00:01', 'name': 'abc', 'version': '3.4.0', 'serialNo': 'SERIAL0001'}
PROGRAM = ','.join(['2' * 96] * 7)
PROFILES = {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}


def bootstrap(**endpoint_changes):
    endpoint = {
        'homeTemperature': 22.0,
        'sleepTemperature': 19.0,
        'awayTemperature': 17.0,
        'customTemperature': 23.0,
        'targetTemperature': 22.0,
        'rollback': {},
        'rollbackAt': None,
        'option': 'home',
        'mode': 'manual',
        'operationMode': 'heating',
        'schedulePresetType': 4,
        'openWindowDuration': 15,
        'openWindowEnable': True,
        'openWindowState': False,
        'timeZone': 'Europe/Istanbul',
        'combiSettings': {'heating': True, 'cooling': False, 'pidWindowHigh': 0.2, 'pidWindowLow': 0.2},
        **endpoint_changes,
    }
    node = {**NODE_REQ, 'endpoint': E, 'id': N, 'details': None}

    def msg(topic, payload):
        return {'topic': topic, 'payload': payload, 'payload_b64': ''}

    return json.dumps(
        {
            'format': 'cosa-local-v11-bootstrap-v1',
            'messages': {
                'config': msg(
                    '/endpoint/' + E,
                    {
                        'action': 'config',
                        'device': {
                            'id': R,
                            'macAddress': '02:00:00:00:00:02',
                            'version': '3.4.0',
                            'hardwareVersion': 'KKU1_230V',
                        },
                        'endpoint': endpoint,
                    },
                ),
                'configSchedule': msg('/endpoint/' + E, {'action': 'configSchedule', 'schedule': PROGRAM}),
                'configRelaySchedule': msg(
                    '/endpoint/' + E, {'action': 'configRelaySchedule', 'relaySchedule': PROGRAM}
                ),
                'subscription': msg(
                    '/subscription/' + R, {'action': 'subscription', 'updates': {'combi': {'subscriptionLength': -1}}}
                ),
                'nodeSetup': msg('/endpoint/' + E, {'action': 'nodeSetup', 'node': node}),
            },
        }
    ).encode()


def decode_datum(lengths):
    """Independent decoder: rebuilds ESPTouch fields from UDP lengths."""
    assert len(lengths) % 3 == 0
    values = {}
    for i in range(0, len(lengths), 3):
        a, b, c = (x - esptouch.EXTRA_LEN for x in lengths[i : i + 3])
        assert b >> 8 == 1 and a >> 8 == 0 and c >> 8 == 0
        index = b & 0xFF
        value = ((a & 0x0F) << 4) | (c & 0x0F)
        crc = ((a >> 4) << 4) | (c >> 4)
        assert crc == esptouch.crc8([value, index]), 'crc'
        values[index] = value
    return values


class EsptouchTests(unittest.TestCase):
    def test_values_that_cannot_be_sent(self):
        ok = {'ssid': b'Home', 'password': b'secret', 'bssid': b'\x00' * 6, 'sender_ip': '192.168.1.2'}
        esptouch.datum_lengths(**ok)
        for change in ({'ssid': b''}, {'ssid': b'x' * 33}, {'password': b'x' * 65}, {'bssid': b'\x00' * 5}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                esptouch.datum_lengths(**{**ok, **change})

    def test_crc8_maxim_check_value(self):
        self.assertEqual(esptouch.crc8(b'123456789'), 0xA1)

    def test_datum_round_trip(self):
        ssid, pwd, bssid = b'HomeWiFi', b'secret-pass', bytes.fromhex('a1b2c3d4e5f6')
        lengths = esptouch.datum_lengths(ssid, bssid, pwd, '192.168.0.10')
        vals = decode_datum(lengths)
        total = vals[0]
        self.assertEqual(total, 5 + 4 + len(pwd) + len(ssid))
        self.assertEqual(vals[1], len(pwd))
        self.assertEqual(vals[2], esptouch.crc8(ssid))
        self.assertEqual(vals[3], esptouch.crc8(bssid))
        body = bytes(vals[i] for i in range(5, total))
        self.assertEqual(body, bytes([192, 168, 0, 10]) + pwd + ssid)
        x = 0
        for i in list(range(0, 4)) + list(range(5, total)):
            x ^= vals[i]
        self.assertEqual(vals[4], x)
        self.assertEqual(bytes(vals[total + i] for i in range(6)), bssid)
        self.assertEqual(len(lengths), 3 * (total + 6))
        # Reference ordering: header codes, then the xor at position 4.
        self.assertEqual([(lengths[i + 1] - 40) & 0xFF for i in range(0, 15, 3)], [0, 1, 2, 3, 4])
        self.assertEqual((lengths[16] - 40) & 0xFF, total)  # first BSSID byte inserted at position 5

    def test_limits_and_reply(self):
        with self.assertRaises(ValueError):
            esptouch.datum_lengths(b'', b'\0' * 6, b'', '192.168.0.2')
        with self.assertRaises(ValueError):
            esptouch._parse_bssid('nope')
        pkt = bytes([len(b'ab') + len(b'cd') + 9]) + bytes.fromhex('0a0b0c0d0e0f') + bytes([192, 168, 0, 50])
        self.assertEqual(
            esptouch.parse_reply(pkt, b'ab', b'cd'), esptouch.EsptouchResult('192.168.0.50', '0a:0b:0c:0d:0e:0f')
        )
        self.assertIsNone(esptouch.parse_reply(pkt, b'abc', b'cd'))
        self.assertIsNone(esptouch.parse_reply(pkt[:-1], b'ab', b'cd'))


class FakeDevice(asyncio.DatagramProtocol):
    """Collects datum lengths, decodes them and answers like the firmware."""

    def __init__(self):
        self.lengths = []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.lengths.append(len(data))
        seq = [x for x in self.lengths if x < 512]
        try:
            # Find an aligned complete datum (starts with index 0 triple).
            for start in range(len(seq) - 2):
                if seq[start + 1] - 40 == 0x100:
                    vals = decode_datum(seq[start : start + 3 * ((seq[start] - 40) & 0xFF) + 300][: 3 * 60])
                    break
            else:
                return
        except (AssertionError, IndexError):
            return
        if 0 in vals and all(i in vals for i in range(vals[0])):
            total, pwd_len = vals[0], vals[1]
            ip = bytes(vals[i] for i in range(5, 9))
            ssid_len = total - 9 - pwd_len
            self.transport.sendto(
                bytes([ssid_len + pwd_len + 9]) + bytes.fromhex('020000000099') + bytes([127, 0, 0, 1]),
                (str(ipaddress.IPv4Address(ip)), self.reply_port),
            )


class NetworkTests(unittest.IsolatedAsyncioTestCase):
    async def test_reply_records_every_distinct_answer(self):
        rep = esptouch._Reply(b'ab', b'cd')

        def pkt(last):
            return bytes([13]) + bytes.fromhex('0a0b0c0d0e0f') + bytes([192, 168, 0, last])

        rep.datagram_received(pkt(50), ('192.168.0.50', 1))
        rep.datagram_received(pkt(66), ('192.168.0.66', 1))  # a second LAN host answers too
        rep.datagram_received(pkt(70), ('192.168.0.71', 1))  # embedded IP != sender: ignored
        self.assertEqual(rep.result.result().ip, '192.168.0.50')
        self.assertEqual({ip for ip, _ in rep.seen}, {'192.168.0.50', '192.168.0.66'})

    async def test_pairing_bound_to_provisioned_ip(self):
        from time import monotonic

        m = object.__new__(LocalMQTT)
        m.identity, m.auth, m._on_paired = p.DeviceIdentity(E, 'b' * 24, 'c' * 24), None, None
        m._auto, m._pairing_until, m._pairing_peer = object(), monotonic() + 60, None
        m.bind_pairing('192.168.0.50')
        self.assertFalse(await m._pair(w.Connect('x', E, b'secret', 60), '192.168.0.66'))
        self.assertIsNone(m.auth)
        self.assertTrue(await m._pair(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertIsNone(m._pairing_peer)

    async def test_failed_repair_does_not_lock_out_paired_device(self):
        from time import monotonic
        from custom_components.cosa_local.protocol_core.transport import PeerAuth

        m = object.__new__(LocalMQTT)
        m.identity, m._on_paired = p.DeviceIdentity(E, 'b' * 24, 'c' * 24), None
        m._auto, m._pairing_until, m._pairing_peer, m._previous_auth = object(), None, None, None
        old = PeerAuth.enroll(w.Connect('dev', E, b'secret', 60))
        m.auth = old
        m.open_pairing(60)
        self.assertIsNone(m.auth)
        # The paired device reconnects during the window: still accepted.
        self.assertTrue(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertIs(m.auth, old)
        # A window that ran out without a new device restores the old login.
        m.open_pairing(60)
        m._pairing_until = monotonic() - 1
        self.assertFalse(await m._login_ok(w.Connect('x', E, b'other', 60), '192.168.0.66'))
        self.assertIs(m.auth, old)

    async def test_close_pairing(self):
        from custom_components.cosa_local.protocol_core.transport import PeerAuth

        m = object.__new__(LocalMQTT)
        m.identity, m._on_paired = p.DeviceIdentity(E, 'b' * 24, 'c' * 24), None
        m._auto, m._pairing_until, m._pairing_peer, m._previous_auth, m.auth = object(), None, None, None, None
        # Never paired: the window closes and every login is refused again.
        m.open_pairing(60)
        self.assertTrue(m.pairing)
        m.close_pairing()
        self.assertFalse(m.pairing)
        self.assertIsNone(m.auth)
        self.assertFalse(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.66'))
        # Re-pair window: closing it gives the paired device its pairing back.
        old = PeerAuth.enroll(w.Connect('dev', E, b'secret', 60))
        m.auth = old
        m.open_pairing(60)
        m.close_pairing()
        self.assertIs(m.auth, old)
        self.assertFalse(m.pairing)
        m.close_pairing()  # nothing open: no change
        self.assertIs(m.auth, old)

    async def test_esptouch_goes_on_when_the_network_refuses_a_packet(self):
        """The Wi-Fi of the machine itself may drop out for a moment while the Cosa listens."""
        loop = asyncio.get_running_loop()
        device = FakeDevice()
        transport, _ = await loop.create_datagram_endpoint(lambda: device, local_addr=('127.0.0.1', 0))
        device.reply_port = listen = socket_port()
        send, refused = loop.sock_sendto, []

        async def sendto(*args):
            if len(refused) < 5:
                refused.append(True)
                raise OSError(errno.ENETUNREACH, 'network unreachable')
            return await send(*args)

        try:
            with mock.patch.object(esptouch, 'CONFLICT_WINDOW', 0.1), mock.patch.object(loop, 'sock_sendto', sendto):
                res = await esptouch.provision(
                    'Wifi',
                    'pw123456',
                    '01:02:03:04:05:06',
                    '127.0.0.1',
                    timeout=12,
                    broadcast='127.0.0.1',
                    target_port=transport.get_extra_info('sockname')[1],
                    listen_port=listen,
                )
        finally:
            transport.close()
        self.assertEqual((len(refused), res.ip), (5, '127.0.0.1'))

    async def test_esptouch_frees_its_port_when_it_cannot_send(self):
        listen = socket_port()
        with self.assertRaises(ValueError):
            await esptouch.provision('Wifi', 'pw', '01:02:03:04:05:06', '127.0.0.1', timeout=1, listen_port=listen)
        real = esptouch.socket.socket
        with (
            mock.patch.object(esptouch.socket, 'socket', side_effect=[real(type=2), OSError(errno.EMFILE, 'full')]),
            self.assertRaises(OSError),
        ):
            await esptouch.provision('Wifi', 'pw', '01:02:03:04:05:06', '127.0.0.1', listen_port=listen)
        await asyncio.sleep(0)
        with real(type=2) as again:
            again.bind(('127.0.0.1', listen))

    async def test_esptouch_loopback(self):
        loop = asyncio.get_running_loop()
        device = FakeDevice()
        transport, _ = await loop.create_datagram_endpoint(lambda: device, local_addr=('127.0.0.1', 0))
        listen = socket_port()
        device.reply_port = listen
        try:
            res = await esptouch.provision(
                'Wifi',
                'pw123456',
                '01:02:03:04:05:06',
                '127.0.0.1',
                timeout=12,
                broadcast='127.0.0.1',
                target_port=transport.get_extra_info('sockname')[1],
                listen_port=listen,
            )
        finally:
            transport.close()
        self.assertEqual(res, esptouch.EsptouchResult('127.0.0.1', '02:00:00:00:00:99'))
        self.assertIn(515, device.lengths)

    async def test_esptouch_two_answers_raise_conflict(self):

        loop = asyncio.get_running_loop()
        device = FakeDevice()
        transport, _ = await loop.create_datagram_endpoint(lambda: device, local_addr=('127.0.0.1', 0))
        listen = socket_port()
        device.reply_port = listen
        # A second LAN host sends a well-formed reply for itself as well.
        spoof = bytes([len(b'Wifi') + len(b'pw123456') + 9]) + bytes.fromhex('0a0b0c0d0e0f') + bytes([127, 0, 0, 2])
        other, _ = await loop.create_datagram_endpoint(asyncio.DatagramProtocol, local_addr=('127.0.0.2', 0))
        answered = asyncio.Event()
        real_sendto = transport.sendto
        transport.sendto = lambda *a: (real_sendto(*a), answered.set())

        async def spoofer():
            await answered.wait()
            for _ in range(5):
                other.sendto(spoof, ('127.0.0.1', listen))
                await asyncio.sleep(0.05)

        task = asyncio.create_task(spoofer())
        try:
            with mock.patch.object(esptouch, 'CONFLICT_WINDOW', 1.0), self.assertRaises(esptouch.MultipleAnswersError):
                await esptouch.provision(
                    'Wifi',
                    'pw123456',
                    '01:02:03:04:05:06',
                    '127.0.0.1',
                    timeout=12,
                    broadcast='127.0.0.1',
                    target_port=transport.get_extra_info('sockname')[1],
                    listen_port=listen,
                )
        finally:
            task.cancel()
            transport.close()
            other.close()
        self.assertTrue(issubclass(esptouch.MultipleAnswersError, ValueError))

    async def test_configure_request_and_retry(self):
        seen = []

        async def handler(reader, writer):
            raw = await reader.readuntil(b'\r\n\r\n')
            seen.append(raw)
            if len(seen) == 1:
                writer.close()
                return
            body = b'{"ok":true}'
            writer.write(
                b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n' % len(body) + body
            )
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        try:
            self.assertTrue(await native_config.configure('127.0.0.1', E, '192.168.0.10', port=port, delay=0.01))
        finally:
            server.close()
        line = seen[-1].split(b'\r\n')[0].decode().split()[1]
        url = urlsplit(line)
        self.assertEqual(url.path, '/configure')
        self.assertEqual(parse_qs(url.query), {'endpoint': [E], 'apiUrl': ['https://192.168.0.10']})
        self.assertFalse(native_config.parse_response(b'HTTP/1.1 200 OK\r\n\r\n{"ok":false}'))
        self.assertTrue(
            native_config.parse_response(
                b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nb\r\n{"ok":true}\r\n0\r\n\r\n'
            )
        )
        with self.assertRaises(ValueError):
            native_config.api_url('8.8.8.8')
        with self.assertRaises(ValueError):
            native_config.request_bytes('192.168.0.5', 'xyz', 'https://192.168.0.1')


def socket_port():
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def dns_query(name, qtype=1, qid=0x1234):
    q = b''.join(bytes([len(x)]) + x.encode() for x in name.split('.')) + b'\0'
    return struct.pack('!6H', qid, 0x0100, 1, 0, 0, 0) + q + struct.pack('!2H', qtype, 1)


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    def test_dns_answers(self):
        resp, name = ls.dns_answer(dns_query('kiwi-iot.cosa.com.tr'), '192.168.0.10')
        self.assertEqual(name, ls.MQTT_HOST)
        qid, flags, qd, an, ns, ar = struct.unpack('!6H', resp[:12])
        self.assertEqual((qid, flags & 0xF, qd, an), (0x1234, 0, 1, 1))
        self.assertEqual(resp[-4:], bytes([192, 168, 0, 10]))
        resp, name = ls.dns_answer(dns_query('TIME.nuvia.com.tr', qtype=28), '192.168.0.10')
        self.assertEqual(struct.unpack('!6H', resp[:12])[1] & 0xF, 0)
        self.assertEqual(struct.unpack('!6H', resp[:12])[3], 0)
        resp, name = ls.dns_answer(dns_query('example.com'), '192.168.0.10')
        self.assertEqual((struct.unpack('!6H', resp[:12])[1] & 0xF, name), (5, None))
        self.assertIsNone(ls.dns_answer(b'\0' * 5, '192.168.0.10'))
        self.assertIsNone(ls.dns_answer(dns_query('a.b')[:-2], '192.168.0.10'))

    async def test_services_loopback(self):
        fixed = datetime(2026, 12, 6, 20, 41, 49, 533000, tzinfo=timezone.utc)
        svc = ls.LocalServices('127.0.0.1', dns=True, clock=True, now=lambda: fixed, dns_port=0, clock_port=0)
        status = await svc.start()
        self.assertTrue(status['dns_running'] and status['clock_running'])
        try:
            clock_port = (
                [s for s in svc._servers if hasattr(s, 'sockets') and s.sockets][-1].sockets[0].getsockname()[1]
            )
            r, wr = await asyncio.open_connection('127.0.0.1', clock_port)
            wr.write(b'GET / HTTP/1.1\r\nHost: time.nuvia.com.tr\r\n\r\n')
            await wr.drain()
            raw = await r.read()
            self.assertTrue(raw.startswith(b'HTTP/1.1 200 OK'))
            self.assertTrue(raw.endswith(b'2026-12-06T20:41:49.533Z'))
            r, wr = await asyncio.open_connection('127.0.0.1', clock_port)
            # Like the real server: any path and Host, HTTP/1.0 without Host, HEAD.
            wr.write(b'GET /time?x=1 HTTP/1.0\r\n\r\n')
            await wr.drain()
            self.assertTrue((await r.read()).endswith(b'2026-12-06T20:41:49.533Z'))
            # No Host and no allow-list: the foreign path is not logged.
            self.assertEqual(svc.last_clock_request, 'GET …')
            r, wr = await asyncio.open_connection('127.0.0.1', clock_port)
            wr.write(b'HEAD / HTTP/1.1\r\nHost: example.com\r\n\r\n')
            await wr.drain()
            raw = await r.read()
            self.assertTrue(raw.startswith(b'HTTP/1.1 200 OK') and raw.endswith(b'\r\n\r\n'))
            r, wr = await asyncio.open_connection('127.0.0.1', clock_port)
            wr.write(b'POST / HTTP/1.1\r\nHost: time.nuvia.com.tr\r\n\r\n')
            await wr.drain()
            self.assertTrue((await r.read()).startswith(b'HTTP/1.1 404'))
            udp = svc._servers[0]
            dns_port = udp.get_extra_info('sockname')[1]
            loop = asyncio.get_running_loop()
            got = loop.create_future()

            class C(asyncio.DatagramProtocol):
                def datagram_received(self, data, addr):
                    got.set_result(data)

            t, _ = await loop.create_datagram_endpoint(C, remote_addr=('127.0.0.1', dns_port))
            t.sendto(dns_query('kiwi-iot.cosa.com.tr'))
            data = await asyncio.wait_for(got, 2)
            t.close()
            self.assertEqual(data[-4:], bytes([127, 0, 0, 1]))
            self.assertEqual(svc.status['clock_requests'], 3)
            self.assertEqual(svc.status['clock_host_requests'], 1)
        finally:
            await svc.close()
        restricted = ls.LocalServices('127.0.0.1', dns=True, clock=False, clients=['192.168.0.50'], dns_port=0)
        restricted._stamp = {'dns': 0.0, 'clock': 0.0}
        self.assertIsNone(restricted.handle(dns_query('kiwi-iot.cosa.com.tr'), '127.0.0.1'))


class TemplateTests(unittest.TestCase):
    def test_import_and_overlay(self):
        t = import_bootstrap(bootstrap())
        self.assertEqual(t['identity'], {'endpoint': E, 'receiver': R, 'node': N})
        state = DeviceState(ID)
        auto = AutoStartup(t, state)
        self.assertEqual(json.loads(auto.config())['endpoint']['option'], 'home')
        self.assertTrue(
            state.update(
                'telemetries',
                {
                    'endpoint': E,
                    'mode': 'schedule',
                    'option': 'sleep',
                    'targetTemperature': 19.0,
                    'rollbackAt': '',
                    'combiSettings': {'pidWindowLow': 0.3, 'pidWindowHigh': None},
                    'hasTime': 'nuvia',
                },
            )
        )
        self.assertTrue(state.update('deviceSetTemp', {'targetTemperatures': {**PROFILES, 'home': 21.5}}))
        self.assertFalse(state.update('telemetries', {'endpoint': E, 'node': N, 'temperature': 20}))
        cfg = json.loads(auto.config())['endpoint']
        self.assertEqual(
            (cfg['mode'], cfg['option'], cfg['homeTemperature'], cfg['rollbackAt']), ('schedule', 'sleep', 21.5, None)
        )
        self.assertEqual(
            cfg['combiSettings'], {'heating': True, 'cooling': False, 'pidWindowHigh': 0.2, 'pidWindowLow': 0.3}
        )
        self.assertEqual(cfg['timeZone'], 'Europe/Istanbul')
        self.assertEqual(state.extra['hasTime'], 'nuvia')
        restored = DeviceState(ID, json.loads(json.dumps(state.to_json())))
        self.assertEqual(restored.endpoint, state.endpoint)
        self.assertEqual(json.loads(auto.relay_schedule())['action'], 'configRelaySchedule')
        self.assertEqual(json.loads(auto.subscription())['action'], 'subscription')

    def test_time_received_reanchors_only_on_value_change(self):
        # The device re-reports the same clock value in routine telemetry; the
        # reception anchor must move only when the value changes, otherwise the
        # measured offset drifts ~1 s per second within a session.
        from custom_components.cosa_local.protocol_core import bootstrap as b

        clock = [1000.0]
        orig = b._time.time
        b._time.time = lambda: clock[0]
        try:
            state = DeviceState(ID)
            state.update('telemetries', {'endpoint': E, 'hasTime': 'boot', 'time': 1_700_000_000})
            self.assertEqual(state.extra['time_received'], 1000.0)
            clock[0] = 1300.0  # 5 minutes later, same time value re-reported
            state.update('telemetries', {'endpoint': E, 'hasTime': 'boot', 'time': 1_700_000_000})
            self.assertEqual(state.extra['time_received'], 1000.0)  # not re-anchored
            clock[0] = 1600.0  # device reports an advanced clock
            state.update('telemetries', {'endpoint': E, 'hasTime': 'boot', 'time': 1_700_000_600})
            self.assertEqual(state.extra['time_received'], 1600.0)  # re-anchored
        finally:
            b._time.time = orig

    def test_node_reply(self):
        auto = AutoStartup(import_bootstrap(bootstrap()), DeviceState(ID))
        reply = json.loads(auto.node_reply({**NODE_REQ, 'version': '3.5.0', 'macAddress': '02:00:00:00:00:01'.upper()}))
        self.assertEqual((reply['node']['id'], reply['node']['version']), (N, '3.5.0'))
        self.assertIsNone(auto.node_reply({**NODE_REQ, 'serialNo': 'OTHER'}))
        self.assertIsNone(auto.node_reply(None))

    def test_rejections(self):
        for raw in (
            b'',
            b'{}',
            b'not json',
            bootstrap(operationMode='cooling'),
            bootstrap(password='x'),
            bootstrap().replace(('/subscription/' + R).encode(), ('/subscription/' + E).encode()),
        ):
            with self.assertRaises(TemplateError):
                import_bootstrap(raw)

    def test_startup_file_with_a_missing_part_is_refused(self):
        def change(*path, value=None):
            data = json.loads(bootstrap())
            part = data['messages']
            for name in path[:-1]:
                part = part[name]
            if value is None:
                del part[path[-1]]
            else:
                part[path[-1]] = value
            return json.dumps(data).encode()

        node = ('nodeSetup', 'payload', 'node')
        for raw in (
            change('config'),
            change('config', 'topic'),
            change('config', 'payload', 'action', value='configSchedule'),
            change('config', 'payload', 'endpoint'),
            change('config', 'payload', 'device', value=[]),
            change(*node),
            change(*node, 'id', value='short'),
            change(*node, 'serialNo'),
            change(*node, 'macAddress', value=''),
            change(*node, 'macAddress', value='02-00-00-00-00-01'),
        ):
            with self.subTest(raw=raw[:60]), self.assertRaises(TemplateError):
                import_bootstrap(raw)
        with self.assertRaises(ValueError):  # settings of another device
            AutoStartup(import_bootstrap(bootstrap()), DeviceState(p.DeviceIdentity('d' * 24, R, N)))


class AutoTransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        try:
            import cryptography  # noqa: F401  (ships with HA Core)
            from custom_components.cosa_local import device_store
        except ImportError as exc:
            self.skipTest('cryptography not installed: ' + str(exc))
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.chmod(self.tmp.name, 0o700)
        self.ds = device_store.DeviceStore(self.tmp.name)
        self.profile = self.ds.create(import_bootstrap(bootstrap()), '127.0.0.1')
        self.pending = FilePendingStore(self.tmp.name)
        await self.pending.provision_new()
        await self.pending.save_pending(False)
        self.state = DeviceState(ID)
        self.auto = AutoStartup(self.profile['template'], self.state)
        self.paired, self.saves = [], 0

        def on_state():
            self.saves += 1

        from time import monotonic

        self.t = LocalMQTT(
            ID,
            None,
            self.ds.tls_context(),
            self.pending,
            auto=self.auto,
            pairing_until=monotonic() + 60,
            on_paired=self.paired.append,
            on_state=on_state,
            auto_reconcile=True,
            packet_timeout=3,
            connect_timeout=2,
            command_timeout=0.5,
        )
        self.port = await self.t.start('127.0.0.1', 0)
        self.writers = []

    async def asyncTearDown(self):
        for wr in self.writers:
            wr.close()
        await asyncio.wait_for(self.t.close(), 3)

    async def connect(self, user=E, password=b'device-secret', client='cosa-client', source='127.0.0.1'):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # like the device firmware
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        r, wr = await asyncio.wait_for(
            asyncio.open_connection('127.0.0.1', self.port, ssl=ctx, local_addr=(source, 0)), 2
        )
        self.writers.append(wr)
        self.assertEqual(wr.get_extra_info('ssl_object').cipher()[0], 'ECDHE-RSA-AES128-GCM-SHA256')
        body = (
            w.text_field('MQTT')
            + bytes((4, 0xC2, 0, 60))
            + w.text_field(client)
            + w.text_field(user)
            + w.field_bytes(password)
        )
        wr.write(w.packet(0x10, body))
        await wr.drain()
        return r, wr, await asyncio.wait_for(w.read_packet(r), 2)

    async def recv(self, r):
        head, body = await asyncio.wait_for(w.read_packet(r), 3)
        return w.parse_publish(head, body)

    async def test_pairing_startup_and_command(self):
        r, wr, ack = await self.connect(user=R)
        self.assertEqual(ack, (0x20, b'\x00\x05'))
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        self.assertEqual(len(self.paired), 1)
        self.assertEqual(len(self.paired[0].credentials_salt), 32)
        self.assertTrue(self.paired[0].accepts(w.Connect('cosa-client', E, b'device-secret', 60)))
        subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
        wr.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
        await wr.drain()
        self.assertEqual((await asyncio.wait_for(w.read_packet(r), 2))[0], 0x90)
        topic, raw = await self.recv(r)
        self.assertEqual((topic, json.loads(raw)['action']), (ID.control_topic, 'config'))
        self.assertEqual(json.loads((await self.recv(r))[1])['action'], 'configRelaySchedule')
        topic, raw = await self.recv(r)
        self.assertEqual((topic, json.loads(raw)['action']), ('/subscription/' + R, 'subscription'))

        def pub(topic, obj):
            return wr.write(w.publish_packet(topic, json.dumps(obj).encode()))

        pub('/node/' + E, {'action': 'nodeSetup', 'node': NODE_REQ})
        await wr.drain()
        topic, raw = await self.recv(r)
        self.assertEqual(json.loads(raw)['node']['id'], N)
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'endpoint': E,
                    'currentMaster': R,
                    'mode': 'manual',
                    'option': 'home',
                    'operationMode': 'heating',
                    'targetTemperature': 22.0,
                    'rollback': {},
                    'rollbackAt': '',
                    'openWindowState': False,
                    'openWindowEnable': True,
                    'openWindowDuration': 15,
                    'combiState': 'off',
                    'pairState': 'connected',
                    'failState': 'false',
                    'combiSettings': {'heating': True, 'pidWindowLow': 0.2, 'pidWindowHigh': 0.2},
                    'hasTime': 'nuvia',
                },
            },
        )
        pub(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        pub(
            ID.telemetry_topic,
            {'action': 'telemetries', 'telemetries': {'schedule': PROGRAM, 'schedulePresetType': 4, 'endpoint': E}},
        )
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'temperature': 21.4,
                    'humidity': 50.0,
                    'powerSource': 'battery',
                    'node': N,
                    'endpoint': E,
                },
            },
        )
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))
        self.assertGreater(self.saves, 0)
        snap = self.t.controller.snapshot()
        self.assertIsNotNone(snap)
        # An uncertain write is not retried. Since 0.13.11 it also blocks new
        # writes until the receiver reports fresh state after it.
        task = asyncio.create_task(self.t.controller.execute('temperature', profile='home', value=22.3))
        topic, raw = await self.recv(r)
        self.assertEqual(json.loads(raw)['updates']['homeTemperature'], 22.3)
        with self.assertRaises(Exception):
            await task
        self.assertTrue(self.t.controller.pending)
        with self.assertRaises(Unavailable):
            await self.t.controller.execute('manual', profile='sleep')
        self.assertTrue(self.t.controller.pending)
        # Fresh receiver state (the write did not apply), then a ping round trip
        # so the server has processed it before the retry.
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'endpoint': E,
                    'mode': 'manual',
                    'option': 'home',
                    'operationMode': 'heating',
                    'targetTemperature': 22.0,
                },
            },
        )
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))
        task = asyncio.create_task(self.t.controller.execute('manual', profile='sleep'))
        topic, raw = await self.recv(r)
        self.assertEqual(json.loads(raw)['updates']['option'], 'sleep')
        pub(
            ID.telemetry_topic,
            {
                'action': 'telemetries',
                'telemetries': {
                    'endpoint': E,
                    'mode': 'manual',
                    'option': 'sleep',
                    'operationMode': 'heating',
                    'targetTemperature': 19.0,
                },
            },
        )
        pub(ID.telemetry_topic, {'action': 'deviceSetTemp', 'targetTemperatures': PROFILES})
        await wr.drain()
        self.assertEqual((await task).result, 'confirmed')
        self.assertFalse(self.t.controller.pending)

    async def test_unpaired_without_window_refuses_until_opened(self):
        # No device IP at setup: the entry loads unpaired, pairing closed until the admin opens it.
        await self.t.close()
        self.t = LocalMQTT(
            ID,
            None,
            self.ds.tls_context(),
            self.pending,
            auto=self.auto,
            pairing_until=None,
            on_paired=self.paired.append,
            packet_timeout=3,
            connect_timeout=2,
            command_timeout=0.5,
        )
        self.port = await self.t.start('127.0.0.1', 0)
        self.assertFalse(self.t.pairing)
        self.assertEqual((await self.connect())[2], (0x20, b'\x00\x05'))
        self.assertEqual(self.paired, [])
        self.t.open_pairing(60)
        self.assertEqual((await self.connect())[2], (0x20, b'\x00\x00'))
        self.assertEqual(len(self.paired), 1)

    async def test_status_read_does_not_restore_expired_repair(self):
        from time import monotonic

        old = PeerAuth.enroll(w.Connect('dev', E, b'secret', 60))
        self.t.auth = old
        self.t.open_pairing(60)
        self.assertTrue(self.t.connection_status()['pairing_open'])
        self.t._pairing_until = monotonic() - 1
        status = self.t.connection_status()
        self.assertEqual((status['pairing_open'], status['paired']), (False, True))
        self.assertIsNone(self.t.auth)  # the read changed nothing
        self.t.expire_pairing()  # the periodic tick restores it
        self.assertIs(self.t.auth, old)
        self.assertEqual(self.t.connection_status()['paired'], True)

    async def test_slow_node_after_power_on_keeps_session(self):
        # Observed on the real device: after power-on the battery thermostat
        # reports late; the session must survive.
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
        wr.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
        await wr.drain()
        for _ in range(4):
            await asyncio.wait_for(w.read_packet(r), 2)
        await asyncio.sleep(2.6)  # below packet_timeout=3
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))
        self.assertTrue(self.t.controller.diagnostics()['connected'])

    async def test_research_settings_cannot_change_startup_or_send_packets(self):
        # Even an injected legacy research attribute is inert in the runtime candidate.
        self.auto.experiment = {
            'config_endpoint': {'time': 123, 'hasTime': 'server'},
            'messages': [{'topic': 'control', 'payload': {'action': 'time'}}],
            'cloud_shadow': True,
            'reconnect_after': 0.1,
        }
        self.auto.experiment_active = True
        r, wr, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
        wr.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
        await wr.drain()
        await asyncio.wait_for(w.read_packet(r), 2)
        cfg = json.loads((await self.recv(r))[1])
        self.assertNotIn('hasTime', cfg['endpoint'])
        self.assertNotIn('time', cfg['endpoint'])
        await self.recv(r)
        await self.recv(r)
        await asyncio.sleep(0.2)
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))

    async def test_weather_request_answered_like_cloud(self):
        self.t.outdoor_temperature = lambda: 2.64
        r, wr, ack = await self.connect()
        subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
        wr.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
        await wr.drain()
        for _ in range(4):
            await asyncio.wait_for(w.read_packet(r), 2)
        wr.write(w.publish_packet('/event/' + E, b'{"action":"WeatherInfoRequest"}'))
        await wr.drain()
        topic, raw = await self.recv(r)
        self.assertEqual(topic, ID.control_topic)
        self.assertEqual(json.loads(raw), {'action': 'WeatherInfoResponse', 'updates': {'temperature': 2.6}})
        # No outdoor value: no reply, session stays up.
        self.t.outdoor_temperature = lambda: None
        wr.write(w.publish_packet('/event/' + E, b'{"action":"WeatherInfoRequest"}'))
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))

    async def test_paired_peer_requires_same_secret(self):
        r, wr, ack = await self.connect()
        self.assertEqual(ack[1], b'\x00\x00')
        wr.write(w.packet(0xE0))
        await wr.drain()
        for _ in range(100):
            if self.t._task is None or self.t._task.done():
                break
            await asyncio.sleep(0.01)
        r, wr, ack = await self.connect(password=b'other')
        self.assertEqual(ack[1], b'\x00\x05')
        status = self.t.connection_status()
        self.assertTrue(status['paired'] and not status['pairing_open'])

    async def ping_ok(self, r, wr):
        wr.write(w.packet(0xC0))
        await wr.drain()
        self.assertEqual(await asyncio.wait_for(w.read_packet(r), 2), (0xD0, b''))

    async def test_paired_device_relogin_replaces_silently_dropped_session(self):
        # Wi-Fi blip: the old TCP session is still open on our side when the
        # device logs in again. It must not wait for the read timeout.
        r1, wr1, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        old_sid, old_task = self.t.controller.session, self.t._task
        r2, wr2, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        # The previous session was closed and fully torn down first.
        self.assertEqual(await asyncio.wait_for(r1.read(1), 2), b'')
        self.assertTrue(old_task.done())
        self.assertNotIn(old_task, self.t._connections)
        self.assertIsNotNone(self.t.controller.session)
        self.assertNotEqual(self.t.controller.session, old_sid)
        self.assertIsNot(self.t._task, old_task)
        self.assertEqual(len(self.paired), 1)  # a takeover never re-pairs
        await self.ping_ok(r2, wr2)
        # The new session gets the full startup sequence.
        subs = (ID.control_topic, '/remote/' + E, '/device/' + R, '/subscription/' + R)
        wr2.write(w.packet(0x82, b'\x00\x01' + b''.join(w.text_field(t) + b'\x00' for t in subs)))
        await wr2.drain()
        self.assertEqual((await asyncio.wait_for(w.read_packet(r2), 2))[0], 0x90)
        self.assertEqual(json.loads((await self.recv(r2))[1])['action'], 'config')

    async def test_relogin_while_the_previous_session_ends(self):
        # The old connection breaks while the new login is still being checked.
        _r, old, ack = await self.connect()
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        check, ended = LocalMQTT._credential_work, []

        async def previous_session_ends(operation, connect):
            result = await check(operation, connect)
            if not ended:
                ended.append(self.t._task)
                old.transport.abort()
                await asyncio.wait({ended[0]}, timeout=2)
            return result

        with mock.patch.object(self.t, '_credential_work', previous_session_ends):
            r, wr, ack = await self.connect()
        self.assertTrue(ended[0].done())
        self.assertEqual(ack, (0x20, b'\x00\x00'))
        self.assertEqual(len(self.paired), 1)
        await self.ping_ok(r, wr)

    async def refused(self, **kwargs):
        """A newcomer during a live session is closed (before TLS or without CONNACK)."""
        count = len(self.writers)
        with self.assertRaises((asyncio.IncompleteReadError, ConnectionError, ssl.SSLError)):
            await self.connect(**kwargs)
        for wr in self.writers[count:]:
            wr.close()
        for _ in range(300):
            if len(self.t._connections) == 1:
                break
            await asyncio.sleep(0.01)
        self.assertEqual(len(self.t._connections), 1)

    async def test_wrong_credentials_cannot_displace_live_session(self):
        r, wr, ack = await self.connect()
        sid = self.t.controller.session
        for kwargs in ({'password': b'other'}, {'user': R}, {'client': 'someone-else'}):
            await self.refused(**kwargs)
            self.assertEqual(self.t.controller.session, sid)
            await self.ping_ok(r, wr)
        self.assertEqual(len(self.paired), 1)

    async def test_unauthenticated_newcomer_cannot_displace_live_session(self):
        r, wr, ack = await self.connect()
        sid = self.t.controller.session
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        # TLS completes, then a CONNECT without credentials.
        r2, wr2 = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', self.port, ssl=ctx), 2)
        self.writers.append(wr2)
        wr2.write(w.packet(0x10, w.text_field('MQTT') + bytes((4, 2, 0, 60)) + w.text_field('cosa-client')))
        await wr2.drain()
        self.assertEqual(await asyncio.wait_for(r2.read(1), 2), b'')
        wr2.close()
        for _ in range(300):
            if len(self.t._connections) == 1:
                break
            await asyncio.sleep(0.01)
        # TLS completes, then nothing: the connect timeout ends it, not the session.
        r3, wr3 = await asyncio.wait_for(asyncio.open_connection('127.0.0.1', self.port, ssl=ctx), 2)
        self.writers.append(wr3)
        self.assertEqual(await asyncio.wait_for(r3.read(1), 4), b'')
        self.assertEqual(self.t.controller.session, sid)
        await self.ping_ok(r, wr)

    async def test_other_address_cannot_displace_live_session(self):
        r, wr, ack = await self.connect()
        sid = self.t.controller.session
        # Even the right secret from another LAN address is closed before TLS.
        with self.assertRaises((OSError, ssl.SSLError, asyncio.IncompleteReadError)):
            await self.connect(source='127.0.0.2')
        self.assertEqual(self.t.controller.session, sid)
        await self.ping_ok(r, wr)

    async def test_no_takeover_during_pairing_window(self):
        r, wr, ack = await self.connect()
        sid = self.t.controller.session
        self.t.open_pairing(60)  # re-pair: a pairing login must not replace the live device
        await self.refused(password=b'new-secret')
        self.assertEqual(self.t.controller.session, sid)
        self.assertEqual(len(self.paired), 1)
        await self.ping_ok(r, wr)

    async def test_only_the_same_address_may_take_over(self):
        r, wr, ack = await self.connect()
        self.assertFalse(self.t._session_busy('127.0.0.1'))
        self.assertTrue(self.t._session_busy('127.0.0.2'))

    async def test_store_permissions_and_reload(self):
        for name in ('device.json', 'server.key', 'server.pem'):
            self.assertEqual(os.stat(Path(self.tmp.name) / name).st_mode & 0o777, 0o600)
        self.assertIsNone(self.ds.peer_auth(self.ds.load()))
        self.ds.save_state(self.state.to_json())
        self.assertEqual(self.ds.load_state(), {'version': 1, 'endpoint': {}})
        key = (Path(self.tmp.name) / 'server.key').read_bytes()
        self.assertNotIn(b'device-secret', (Path(self.tmp.name) / 'device.json').read_bytes())
        self.assertIn(b'PRIVATE KEY', key)


if __name__ == '__main__':
    unittest.main()


class StationModeTest(unittest.TestCase):
    def test_leave_station_for_manual_only(self):
        from custom_components.cosa_local.protocol_core import protocol as p

        prog = p.WeeklyProgram.decode(PROGRAM)
        s = p.Snapshot('station', 'sleep', 'heating', PROFILES['sleep'], PROFILES, prog, True, 15, False, None)
        cmd = p.mode_command(s, 'manual', 'home')
        self.assertIsNotNone(cmd)
        with self.assertRaises(ValueError):
            p.temperature_command(
                s, 'sleep', 19.5, __import__('datetime').datetime.now(__import__('datetime').timezone.utc)
            )
        vent = p.Snapshot('station', 'sleep', 'heating', PROFILES['sleep'], PROFILES, prog, True, 15, True, None)
        with self.assertRaises(ValueError):
            p.mode_command(vent, 'manual', 'home')


class ServiceBudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_clock_flood_does_not_starve_dns(self):
        svc = ls.LocalServices('127.0.0.1', dns=True, clock=True, dns_port=0, clock_port=0, rate_per_second=5)
        svc._stamp = dict.fromkeys(svc._stamp, asyncio.get_running_loop().time())
        for _ in range(20):
            svc._allow('clock')
        self.assertFalse(svc._allow('clock'))
        self.assertIsNotNone(svc.handle(dns_query('kiwi-iot.cosa.com.tr'), '127.0.0.1'))


class DnsTcpGuardTests(unittest.IsolatedAsyncioTestCase):
    class _Writer:
        def __init__(self, ip):
            self.ip, self.closed = ip, False

        def get_extra_info(self, key):
            return (self.ip, 5353) if key == 'peername' else None

        def close(self):
            self.closed = True

    class _Reader:
        def __init__(self):
            self.reads = 0

        async def readexactly(self, n):
            self.reads += 1
            await asyncio.sleep(10)

    async def test_refused_before_reading(self):
        svc = ls.LocalServices('192.168.0.10', dns=True, clock=False, clients=['192.168.0.50'])
        reader, writer = self._Reader(), self._Writer('192.168.0.66')  # not the device
        await svc._dns_tcp(reader, writer)
        self.assertEqual((reader.reads, writer.closed, svc._tcp_open), (0, True, 0))
        svc._tcp_open = ls.MAX_DNS_TCP  # all slots busy
        reader, writer = self._Reader(), self._Writer('192.168.0.50')
        await svc._dns_tcp(reader, writer)
        self.assertEqual((reader.reads, writer.closed, svc._tcp_open), (0, True, ls.MAX_DNS_TCP))

    async def test_one_lan_host_cannot_starve_the_device(self):
        svc = ls.LocalServices('192.168.0.10', dns=False, clock=True, clients=[])
        flood = [svc._allow_source('192.168.0.66') for _ in range(20)]
        self.assertEqual(sum(flood), int(ls.SOURCE_BURST))  # burst, then refused
        self.assertTrue(svc._allow_source('192.168.0.50'))  # the device still gets in
        svc._clock_open = ls.MAX_CLOCK  # all clock slots busy
        reader, writer = self._Reader(), self._Writer('192.168.0.50')
        await svc._clock(reader, writer)
        self.assertEqual((writer.closed, svc._clock_open), (True, ls.MAX_CLOCK))


class OversizedTemplateTests(unittest.TestCase):
    def test_config_larger_than_one_packet_is_refused(self):
        from custom_components.cosa_local.protocol_core import bootstrap as b

        with self.assertRaises(b.TemplateError):
            b.import_bootstrap(bootstrap(note='x' * 15000))
        b.import_bootstrap(bootstrap())  # the normal one still imports


class StoredStateValidationTests(unittest.TestCase):
    def test_bad_or_oversized_values_are_not_replayed(self):
        ident = p.DeviceIdentity(E, R, N)
        st = DeviceState(
            ident,
            {
                'endpoint': {
                    'mode': 'manual',
                    'targetTemperature': 'hot',
                    'openWindowDuration': 10**9,
                    'rollback': {'x': 'y' * 5000},
                    'openWindowEnable': True,
                }
            },
        )
        self.assertEqual(st.endpoint, {'mode': 'manual', 'openWindowEnable': True})
        st.update(
            'telemetries',
            {
                'endpoint': E,
                'mode': 'x' * 100,
                'targetTemperature': 21.5,
                'combiSettings': {'heating': {'z': 'q' * 5000}, 'pidWindowLow': 0.5},
            },
        )
        self.assertEqual(st.endpoint['mode'], 'manual')
        self.assertEqual(st.endpoint['targetTemperature'], 21.5)
        self.assertEqual(st.endpoint['combiSettings'], {'pidWindowLow': 0.5})


class SecurityHardeningTests(unittest.IsolatedAsyncioTestCase):
    async def test_configured_device_skips_shared_dns_budget(self):
        svc = ls.LocalServices('192.168.0.10', dns=True, clock=False, clients=['192.168.0.50'], rate_per_second=5)
        svc._stamp = dict.fromkeys(svc._stamp, asyncio.get_running_loop().time())
        svc._tokens['dns'] = 0  # shared budget used up by a spoofed flood
        self.assertIsNotNone(svc.handle(dns_query('kiwi-iot.cosa.com.tr'), '192.168.0.50'))

    async def test_login_records_trusted_peer(self):
        m = object.__new__(LocalMQTT)
        m.identity, m._on_paired = p.DeviceIdentity(E, R, N), None
        m._auto, m._pairing_until, m._pairing_peer, m._previous_auth = object(), None, None, None
        m.auth = PeerAuth.enroll(w.Connect('dev', E, b'secret', 60))
        self.assertFalse(await m._login_ok(w.Connect('x', E, b'other', 60), '192.168.0.66'))
        self.assertIsNone(m._trusted_peer)
        self.assertTrue(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertEqual(m._trusted_peer, '192.168.0.50')

    async def test_outdated_verifier_is_renewed_at_the_next_login(self):
        saved, salt = [], b'k' * 32
        data = w.text_field(E) + w.field_bytes(b'secret')
        old = PeerAuth('dev', hmac.new(salt, data, 'sha256').digest(), salt, outdated=True)
        m = object.__new__(LocalMQTT)
        m.identity, m._on_paired = p.DeviceIdentity(E, R, N), saved.append
        m._auto, m._pairing_until, m._pairing_peer, m._previous_auth, m._trusted_peer = object(), None, None, None, None
        m.auth = old
        self.assertFalse(await m._login_ok(w.Connect('dev', E, b'wrong', 60), '192.168.0.50'))
        self.assertIs(m.auth, old)  # a refused login changes nothing
        self.assertTrue(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertEqual(saved, [m.auth])
        self.assertFalse(m.auth.outdated)
        self.assertTrue(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertFalse(await m._login_ok(w.Connect('dev', E, b'wrong', 60), '192.168.0.50'))
        self.assertEqual(len(saved), 1)  # only once

        # A pairing window that opens meanwhile is not closed by the renewal.
        m.auth = old

        async def window_opens(operation, connect):
            result = await LocalMQTT._credential_work(operation, connect)
            if operation == PeerAuth.enroll:
                m.open_pairing(60)
            return result

        m._credential_work = window_opens
        await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50')
        self.assertTrue(m.pairing)
        self.assertIs(m._previous_auth, old)
        self.assertEqual(len(saved), 1)

    async def test_closing_window_during_enrollment_does_not_pair(self):
        saved = []
        m = object.__new__(LocalMQTT)
        m.identity, m._on_paired = p.DeviceIdentity(E, R, N), saved.append
        m._auto, m._pairing_until, m._pairing_peer, m._previous_auth, m._trusted_peer = object(), None, None, None, None
        m.auth = None
        m.open_pairing(60)

        async def finish_after_window_closes(operation, connect):
            m.close_pairing()
            return await LocalMQTT._credential_work(operation, connect)

        m._credential_work = finish_after_window_closes
        self.assertFalse(await m._login_ok(w.Connect('dev', E, b'secret', 60), '192.168.0.50'))
        self.assertIsNone(m.auth)
        self.assertEqual(saved, [])

    def test_salted_enrollment_uses_fresh_salt(self):
        c = w.Connect('dev', E, b'secret', 60)
        a, b = PeerAuth.enroll(c), PeerAuth.enroll(c)
        self.assertNotEqual(a.credentials_salt, b.credentials_salt)
        self.assertNotEqual(a.credential_digest, b.credential_digest)
        self.assertTrue(a.accepts(c) and b.accepts(c))
        self.assertFalse(a.accepts(w.Connect('dev', E, b'wrong', 60)))
        with self.assertRaises(ValueError):
            PeerAuth('dev', credential_digest=a.credential_digest, credentials_salt=b'short')

    def test_runtime_binds_pairing_to_configured_ip(self):
        from custom_components.cosa_local.ha_runtime import EntryRuntime

        bound = []

        class Backend:
            def open_pairing(self, seconds):
                self.seconds = seconds

            def bind_pairing(self, ip):
                bound.append(ip)

        r = object.__new__(EntryRuntime)
        r.closed, r.auto, r.backend, r.refresh = False, object(), Backend(), lambda: None
        r.pairing_ip = '192.168.0.50'
        r.open_pairing()
        self.assertEqual(bound, ['192.168.0.50'])
        self.assertEqual(r.backend.seconds, 10 * 60)

    async def test_esptouch_answer_from_other_ip_is_refused(self):
        from custom_components.cosa_local import ha_runtime as hr

        bound, configured = [], []

        class Backend:
            def open_pairing(self, seconds):
                pass

            def bind_pairing(self, ip):
                bound.append(ip)

        r = object.__new__(hr.EntryRuntime)
        r.closed, r.backend, r.refresh = False, Backend(), lambda: None
        r.auto = type('A', (), {'identity': p.DeviceIdentity(E, R, N)})()
        r.pairing_ip = '192.168.0.50'

        async def fake_provision(*a, **k):
            return esptouch.EsptouchResult('192.168.0.66', '0a:0b:0c:0d:0e:0f')

        async def fake_configure(*a, **k):
            configured.append(a)
            return True

        with (
            mock.patch.object(hr.esptouch, 'provision', fake_provision),
            mock.patch.object(hr.native_config, 'configure', fake_configure),
        ):
            result = await r.native_setup('wifi', 'pw', None, '192.168.0.10')
        self.assertEqual(result, {'result': 'esptouch_ip_mismatch'})
        self.assertEqual(configured, [])  # the endpoint id never left HA
        self.assertEqual(bound, ['192.168.0.50'])  # binding stays on the configured device

    async def test_native_setup_without_device_ip_closes_unbound_window(self):
        from custom_components.cosa_local import ha_runtime as hr

        class Backend:
            def __init__(self):
                self.events = []

            def open_pairing(self, seconds):
                self.events.append('open')

            def bind_pairing(self, ip):
                self.events.append('bind ' + ip)

            def close_pairing(self):
                self.events.append('close')

        def runtime():
            r = object.__new__(hr.EntryRuntime)
            r.closed, r.backend, r.refresh = False, Backend(), lambda: None
            r.auto = type('A', (), {'identity': p.DeviceIdentity(E, R, N)})()
            r.pairing_ip = None
            return r

        async def no_answer(*a, **k):
            return None

        async def two_answers(*a, **k):
            raise esptouch.MultipleAnswersError('more than one device answered ESPTouch')

        async def answer(*a, **k):
            return esptouch.EsptouchResult('192.168.0.66', '0a:0b:0c:0d:0e:0f')

        async def configure(*a, **k):
            return False

        with mock.patch.object(hr.native_config, 'configure', configure):
            r = runtime()
            with mock.patch.object(hr.esptouch, 'provision', no_answer):
                self.assertEqual(
                    await r.native_setup('wifi', 'pw', None, '192.168.0.10'), {'result': 'esptouch_timeout'}
                )
            self.assertEqual(r.backend.events, ['open', 'close'])  # nobody answered: no unbound window left
            r = runtime()
            with mock.patch.object(hr.esptouch, 'provision', two_answers):
                # Its own result, not the generic "setup failed".
                self.assertEqual(await r.native_setup('wifi', 'pw', None, '192.168.0.10'), {'result': 'conflict'})
            self.assertEqual(r.backend.events, ['open', 'close'])
            self.assertEqual(r.provisioning, 'conflict')
            r = runtime()
            with mock.patch.object(hr.esptouch, 'provision', answer):
                result = await r.native_setup('wifi', 'pw', None, '192.168.0.10')
            self.assertEqual(result['result'], 'configure_failed')
            # Bound to the device that answered: the window stays open for its login.
            self.assertEqual(r.backend.events, ['open', 'bind 192.168.0.66'])

    async def test_spoofed_flood_cannot_starve_configured_device(self):
        svc = ls.LocalServices('192.168.0.10', dns=True, clock=False, clients=['192.168.0.50'], rate_per_second=5)
        for _ in range(50):
            svc.handle(dns_query('kiwi-iot.cosa.com.tr'), '192.168.0.50')
        self.assertIsNotNone(svc.handle(dns_query('kiwi-iot.cosa.com.tr'), '192.168.0.50'))
