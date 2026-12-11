"""Adversarial, local-only tests. Never connect to a real device or remote host."""
import asyncio
import json
import random
from types import SimpleNamespace
import unittest

from custom_components.cosa_local.diagnostics import export_diagnostics, async_get_config_entry_diagnostics
from custom_components.cosa_local.protocol_core import mqtt_wire as wire
from custom_components.cosa_local.protocol_core.transport import _PacketBudget, LocalMQTT, StartupPlan
from tests.test_tls_transport import plan, ID, encode


class SecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_packet_budget_burst_and_refill(self):
        clock = [0.0]
        b = _PacketBudget(2, 3, 10, 100, clock=lambda: clock[0])
        for _ in range(3): b.consume(0)
        with self.assertRaises(wire.WireError): b.consume(0)
        clock[0] = .5
        b.consume(0)
        with self.assertRaises(wire.WireError): b.consume(0)
        clock[0] = 100
        for _ in range(3): b.consume(0)
        with self.assertRaises(wire.WireError): b.consume(0)

    def test_byte_budget_is_independent(self):
        clock = [0.0]
        b = _PacketBudget(100, 100, 50, 100, clock=lambda: clock[0])
        b.consume(75); b.consume(15)
        with self.assertRaises(wire.WireError): b.consume(0)
        clock[0] = 1.0
        b.consume(45)
        with self.assertRaises(wire.WireError): b.consume(0)

    def test_ip_scope(self):
        for addr in ('127.0.0.1','192.168.1.2','10.0.0.2','172.16.0.1','::1','fd12::1'):
            self.assertTrue(LocalMQTT._local_host(addr))
        for addr in ('0.0.0.0','::','8.8.8.8','2001:4860:4860::8888','169.254.1.1','localhost','::ffff:192.168.1.2','fd00::1%eth0',None,1):
            self.assertFalse(LocalMQTT._local_host(addr))

    def test_private_startup_rejects_credential_keys(self):
        for key in ('auth_token','access-token','refresh.token','private_key','apiKey','authorization','token','wifiPassword','wifi_passphrase','PSK','credential_digest'):
            with self.subTest(key=key):
                obj=wire.decode_json(plan().config)
                obj['endpoint']['nested']=[{'settings':{key:'synthetic-secret'}}]
                with self.assertRaises(ValueError):
                    StartupPlan(ID,encode(obj),plan().node_setup)

    def test_diagnostics_allowlist_and_strict_types(self):
        source={'initialized':True,'connected':False,'live_ready':1,'pending_write':'true',
                'child_lock':False,'temperature':22.2,'program':['synthetic-program'],
                'ip':'192.168.1.1','serial':'fixture','private_key':'fixture',
                'future_telemetry':True}
        self.assertEqual(export_diagnostics(source),{'initialized':True,'connected':False})

    async def test_ha_diagnostic_export_cannot_leak_new_runtime_fields(self):
        entry=SimpleNamespace(runtime_data=SimpleNamespace(diagnostics=lambda:{'simulation':True,'closed':False,'schedule':'synthetic','ssid':'synthetic','profile':{'home':22},'access_token':'synthetic','startup_approved':True}))
        self.assertEqual(await async_get_config_entry_diagnostics(None,entry),{'simulation':True,'closed':False,'startup_approved':True})

    def test_random_wire_parsers_fail_bounded(self):
        rng=random.Random(71031)
        # Structured truncations and randomized bytes; only synthetic inputs.
        parsers=((0x10,wire.parse_connect),(0x82,wire.parse_subscribe),(0x30,wire.parse_publish))
        for i in range(2000):
            data=rng.randbytes(rng.randrange(0,257))
            for head,parser in parsers:
                try:parser(head,data)
                except wire.WireError:pass
            try:wire.decode_json(data)
            except wire.WireError:pass

    async def test_random_mqtt_frame_lengths(self):
        rng=random.Random(71032)
        for i in range(1000):
            data=rng.randbytes(rng.randrange(0,100))
            reader=asyncio.StreamReader()
            reader.feed_data(data);reader.feed_eof()
            try:
                head,body=await wire.read_packet(reader)
                self.assertLessEqual(len(body),wire.MAX_PACKET)
                self.assertTrue(data.startswith(wire.packet(head,body)))
            except (wire.WireError,asyncio.IncompleteReadError):pass

    def test_json_adversarial_complexity(self):
        for raw in (b'{"a":'+b'['*2000+b'0'+b']'*2000+b'}',
                    b'{"a":1,"\\u0061":2}', b'{"a":-Infinity}',
                    b'{"a":1e999999}',b'{"a":'+b'9'*6000+b'}',
                    b'{"a":"\\ud800"}',b'{"a":['+b'0,'*2048+b'0]}'):
            with self.subTest(size=len(raw)):
                with self.assertRaises(wire.WireError):wire.decode_json(raw)
