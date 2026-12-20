"""Shared LAN IPv4 validator: one table, every caller."""
import ipaddress
import unittest

from custom_components.cosa_local.network_preflight import check_ports
from custom_components.cosa_local.protocol_core import esptouch, native_config
from custom_components.cosa_local.protocol_core.addresses import is_lan_ipv4, lan_ipv4
from custom_components.cosa_local.protocol_core.local_services import LocalServices, _client_ok

# (address, accepted as a typed LAN address, accepted when loopback is allowed)
TABLE = (
    ('10.0.0.1', True, True),
    ('10.255.255.254', True, True),
    ('172.16.0.1', True, True),
    ('172.31.255.254', True, True),
    ('192.168.0.10', True, True),
    (' 192.168.1.20 ', True, True),       # surrounding blanks from a form are stripped
    ('172.15.255.255', False, False),     # just outside 172.16/12
    ('172.32.0.1', False, False),
    ('127.0.0.1', False, True),           # loopback: protocol tests only
    ('127.1.2.3', False, True),
    ('0.0.0.0', False, False),            # unspecified
    ('0.1.2.3', False, False),            # "this network"
    ('255.255.255.255', False, False),    # limited broadcast
    ('240.0.0.1', False, False),          # reserved 240/4
    ('198.18.0.1', False, False),         # benchmarking 198.18/15
    ('198.19.255.254', False, False),
    ('192.0.2.10', False, False),         # documentation TEST-NET-1
    ('198.51.100.10', False, False),      # documentation TEST-NET-2
    ('203.0.113.10', False, False),       # documentation TEST-NET-3
    ('169.254.1.1', False, False),        # link-local
    ('224.0.0.251', False, False),        # multicast
    ('239.255.255.250', False, False),
    ('100.64.0.1', False, False),         # carrier-grade NAT: rejected on purpose
    ('100.127.255.254', False, False),
    ('8.8.8.8', False, False),            # public
    ('192.0.0.8', False, False),          # IETF protocol assignments
    ('::1', False, False),                # IPv6 is never accepted
    ('fd00::1', False, False),
    ('::ffff:192.168.0.10', False, False),
    ('192.168.000.010', False, False),    # leading zeros are ambiguous
    ('192.168.0', False, False),
    ('example.test', False, False),
    ('', False, False),
)


class LanIpv4Tests(unittest.TestCase):
    def test_table(self):
        for address, typed, loopback in TABLE:
            with self.subTest(address=address):
                self.assertIs(is_lan_ipv4(address.strip()), typed)
                self.assertIs(is_lan_ipv4(address.strip(), allow_loopback=True), loopback)
                if typed:
                    self.assertEqual(lan_ipv4(address), address.strip())
                else:
                    with self.assertRaises(ValueError):
                        lan_ipv4(address)
                if loopback:
                    self.assertEqual(lan_ipv4(address, allow_loopback=True), address.strip())
                else:
                    with self.assertRaises(ValueError):
                        lan_ipv4(address, allow_loopback=True)

    def test_non_string_values(self):
        for value in (None, True, 3.0, [], {}, b'\xc0\xa8'):
            with self.subTest(value=value):
                self.assertFalse(is_lan_ipv4(value))
                with self.assertRaises(ValueError):
                    lan_ipv4(value)
        self.assertTrue(is_lan_ipv4(ipaddress.IPv4Address('10.1.2.3')))
        self.assertTrue(is_lan_ipv4(bytes([192, 168, 1, 2])))   # packed, as in an ESPTouch reply
        self.assertFalse(is_lan_ipv4(ipaddress.IPv6Address('::1'), allow_loopback=True))

    def test_callers_share_the_rule(self):
        for address, typed, loopback in TABLE:
            address = address.strip()
            with self.subTest(address=address):
                # Typed by the user (network check): no loopback.
                if typed:
                    self.assertEqual(lan_ipv4(address), address)
                else:
                    with self.assertRaises(ValueError):
                        check_ports(address)
                # Protocol layer: loopback allowed for local tests.
                if loopback:
                    self.assertEqual(native_config.api_url(address), 'https://' + address)
                    self.assertEqual(LocalServices(address, dns=False, clock=False).host, address)
                    self.assertTrue(_client_ok(address, frozenset()))
                else:
                    with self.assertRaises(ValueError):
                        native_config.api_url(address)
                    with self.assertRaises(ValueError):
                        LocalServices(address, dns=False, clock=False)
                    self.assertFalse(_client_ok(address, frozenset()))

    def test_esptouch_reply_address(self):
        def reply(ip):
            return bytes([2 + 2 + 9]) + bytes(range(1, 7)) + ipaddress.IPv4Address(ip).packed
        self.assertIsNotNone(esptouch.parse_reply(reply('192.168.0.50'), b'ab', b'cd'))
        for ip in ('198.18.0.5', '100.64.0.5', '192.0.2.5', '169.254.0.5', '0.0.0.0', '255.255.255.255'):
            with self.subTest(ip=ip):
                self.assertIsNone(esptouch.parse_reply(reply(ip), b'ab', b'cd'))

    def test_stored_profile_host(self):
        from custom_components.cosa_local.device_store import StoreError, validate_profile
        from custom_components.cosa_local.protocol_core.bootstrap import import_bootstrap
        from tests.test_local_auto import bootstrap
        template = import_bootstrap(bootstrap())
        def profile(host):
            return {'format': 3, 'host': host, 'port': 8883, 'peer': None, 'template': template,
                    'services': {'dns': False, 'clock': False, 'clients': []}}
        for host in ('192.168.0.10', '127.0.0.1'):
            self.assertEqual(validate_profile(profile(host))['host'], host)
        for host in ('198.18.0.1', '100.64.0.1', '0.0.0.0', '8.8.8.8'):
            with self.subTest(host=host), self.assertRaises(StoreError):
                validate_profile(profile(host))


if __name__ == '__main__':
    unittest.main()
