"""Adversarial, local-only tests. Never connect to a real device or remote host."""

import asyncio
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
        for _ in range(3):
            b.consume(0)
        with self.assertRaises(wire.WireError):
            b.consume(0)
        clock[0] = 0.5
        b.consume(0)
        with self.assertRaises(wire.WireError):
            b.consume(0)
        clock[0] = 100
        for _ in range(3):
            b.consume(0)
        with self.assertRaises(wire.WireError):
            b.consume(0)

    def test_byte_budget_is_independent(self):
        clock = [0.0]
        b = _PacketBudget(100, 100, 50, 100, clock=lambda: clock[0])
        b.consume(75)
        b.consume(15)
        with self.assertRaises(wire.WireError):
            b.consume(0)
        clock[0] = 1.0
        b.consume(45)
        with self.assertRaises(wire.WireError):
            b.consume(0)

    def test_ip_scope(self):
        for addr in ('127.0.0.1', '192.168.1.2', '10.0.0.2', '172.16.0.1', '::1', 'fd12::1'):
            self.assertTrue(LocalMQTT._local_host(addr))
        for addr in (
            '0.0.0.0',
            '::',
            '8.8.8.8',
            '2001:4860:4860::8888',
            '169.254.1.1',
            'localhost',
            '::ffff:192.168.1.2',
            'fd00::1%eth0',
            None,
            1,
        ):
            self.assertFalse(LocalMQTT._local_host(addr))

    def test_private_startup_rejects_credential_keys(self):
        for key in (
            'auth_token',
            'access-token',
            'refresh.token',
            'private_key',
            'apiKey',
            'authorization',
            'token',
            'wifiPassword',
            'wifi_passphrase',
            'PSK',
            'credential_digest',
        ):
            with self.subTest(key=key):
                obj = wire.decode_json(plan().config)
                obj['endpoint']['nested'] = [{'settings': {key: 'synthetic-secret'}}]
                with self.assertRaises(ValueError):
                    StartupPlan(ID, encode(obj), plan().node_setup)

    def test_diagnostics_allowlist_and_strict_types(self):
        source = {
            'initialized': True,
            'connected': False,
            'live_ready': 1,
            'pending_write': 'true',
            'child_lock': False,
            'temperature': 22.2,
            'program': ['synthetic-program'],
            'ip': '192.168.1.1',
            'serial': 'fixture',
            'private_key': 'fixture',
            'future_telemetry': True,
        }
        self.assertEqual(export_diagnostics(source), {'initialized': True, 'connected': False})

    async def test_ha_diagnostic_export_cannot_leak_new_runtime_fields(self):
        entry = SimpleNamespace(
            runtime_data=SimpleNamespace(
                diagnostics=lambda: {
                    'simulation': True,
                    'closed': False,
                    'schedule': 'synthetic',
                    'ssid': 'synthetic',
                    'profile': {'home': 22},
                    'access_token': 'synthetic',
                    'startup_approved': True,
                }
            )
        )
        self.assertEqual(
            await async_get_config_entry_diagnostics(None, entry),
            {'simulation': True, 'closed': False, 'startup_approved': True},
        )

    def test_diagnostic_details_allowlist(self):
        from custom_components.cosa_local.diagnostics import export_details

        source = {
            'integration_version': '0.13.14',
            'receiver_firmware': '3.4.0',
            'thermostat_firmware': '3.4.0',
            'hardware_version': 'KKU1_230V',
            'entry_kind': 'device',
            'entry_format': 3,
            'dns_queries': 12,
            'dns_unknown_queries': 2,
            'clock_requests': True,
            'clock_host_requests': -1,
            'serial': 'SERIAL0001',
            'mac': '02:00:00:00:00:01',
            'endpoint': 'a' * 24,
            'host': '192.168.1.10',
        }
        self.assertEqual(
            export_details(source),
            {
                'integration_version': '0.13.14',
                'receiver_firmware': '3.4.0',
                'thermostat_firmware': '3.4.0',
                'hardware_version': 'KKU1_230V',
                'entry_kind': 'device',
                'entry_format': 3,
                'dns_queries': 12,
                'dns_unknown_queries': 2,
            },
        )
        # Shape checks: a device-supplied "version" cannot smuggle identifiers or long text.
        for bad in ('02:00:00:00:00:01 x', 'a' * 33, '', '../x', '3.4.0\n', '<b>'):
            with self.subTest(bad=bad):
                self.assertEqual(export_details({'receiver_firmware': bad}), {})
        self.assertEqual(export_details({'entry_kind': 'legacy', 'entry_format': '3'}), {})

    async def test_ha_diagnostic_export_details(self):
        from custom_components.cosa_local.ha_runtime import EntryRuntime

        backend = SimpleNamespace(
            controller=SimpleNamespace(diagnostics=lambda: {'initialized': True}),
            connection_status=lambda: {'paired': True},
        )
        auto = SimpleNamespace(
            template={
                'versions': {'receiver': '3.4.0', 'node': '3.4.1', 'hardware': 'KKU1_230V'},
                'identity': {'endpoint': 'a' * 24},
            }
        )
        services = SimpleNamespace(
            status={
                'dns_running': True,
                'dns_unknown_queries': 3,
                'dns_queries': 9,
                'clock_requests': 0,
                'clock_host_requests': 0,
            },
            last_names=(),
        )
        runtime = EntryRuntime(backend, 'device', auto=auto, services=services)
        self.assertEqual(runtime.device_versions(), ('3.4.0', '3.4.1', 'KKU1_230V'))
        # HA's ConfigEntry.data is a read-only MappingProxyType, not a dict.
        from types import MappingProxyType

        entry = SimpleNamespace(
            runtime_data=runtime, data=MappingProxyType({'kind': 'device', 'storage': 'f' * 32, 'format': 3})
        )
        out = await async_get_config_entry_diagnostics(None, entry)
        self.assertEqual(out['receiver_firmware'], '3.4.0')
        self.assertEqual(out['hardware_version'], 'KKU1_230V')
        self.assertEqual((out['entry_kind'], out['entry_format'], out['dns_unknown_queries']), ('device', 3, 3))
        self.assertTrue(out['paired'] and out['initialized'] and out['dns_running'])
        self.assertNotIn('f' * 32, repr(out))
        self.assertNotIn('a' * 24, repr(out))
        # Demo runtime: no template, no versions.
        demo = EntryRuntime(backend, 'simulation')
        self.assertEqual(demo.device_versions(), (None, None, None))
        # Set up without a file: only the version the thermostat reported, never the
        # placeholders sent in config (stored by older releases in 'versions').
        fresh = SimpleNamespace(
            template={'learn_node': True, 'versions': {'receiver': '3.4.0', 'node': '3.4.0', 'hardware': 'KKU1_230V'}},
            state=SimpleNamespace(node={'macAddress': '24:6f:28:aa:bb:cc', 'serialNo': 'SN', 'version': '3.5.1'}),
        )
        self.assertEqual(EntryRuntime(backend, 'device', auto=fresh).device_versions(), (None, '3.5.1', None))
        fresh.state.node = None
        self.assertEqual(EntryRuntime(backend, 'device', auto=fresh).device_versions(), (None, None, None))

    def test_random_wire_parsers_fail_bounded(self):
        rng = random.Random(71031)
        # Structured truncations and randomized bytes; only synthetic inputs.
        parsers = ((0x10, wire.parse_connect), (0x82, wire.parse_subscribe), (0x30, wire.parse_publish))
        for i in range(2000):
            data = rng.randbytes(rng.randrange(0, 257))
            for head, parser in parsers:
                try:
                    parser(head, data)
                except wire.WireError:
                    pass
            try:
                wire.decode_json(data)
            except wire.WireError:
                pass

    async def test_random_mqtt_frame_lengths(self):
        rng = random.Random(71032)
        for i in range(1000):
            data = rng.randbytes(rng.randrange(0, 100))
            reader = asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()
            try:
                head, body = await wire.read_packet(reader)
                self.assertLessEqual(len(body), wire.MAX_PACKET)
                self.assertTrue(data.startswith(wire.packet(head, body)))
            except (wire.WireError, asyncio.IncompleteReadError):
                pass

    def test_json_adversarial_complexity(self):
        for raw in (
            b'{"a":' + b'[' * 2000 + b'0' + b']' * 2000 + b'}',
            b'{"a":1,"\\u0061":2}',
            b'{"a":-Infinity}',
            b'{"a":1e999999}',
            b'{"a":' + b'9' * 6000 + b'}',
            b'{"a":"\\ud800"}',
            b'{"a":[' + b'0,' * 2048 + b'0]}',
        ):
            with self.subTest(size=len(raw)):
                with self.assertRaises(wire.WireError):
                    wire.decode_json(raw)
