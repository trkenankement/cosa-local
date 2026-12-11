"""Changing the HA listen address in the private device store (no HA needed)."""
import ipaddress
import os
import tempfile
import unittest

from custom_components.cosa_local.device_store import DeviceStore, StoreError
from custom_components.cosa_local.protocol_core.bootstrap import import_bootstrap
from tests.test_local_auto import bootstrap


def san_addresses(pem):
    from cryptography import x509
    cert = x509.load_pem_x509_certificate(pem)
    return cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)


class ChangeHostTests(unittest.TestCase):
    def setUp(self):
        try:
            import cryptography  # noqa: F401  (ships with HA Core)
        except ImportError as exc:  # pragma: no cover
            self.skipTest(str(exc))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.chmod(tmp.name, 0o700)
        self.dir = tmp.name
        self.store = DeviceStore(tmp.name)
        self.store.create(import_bootstrap(bootstrap()), '192.168.0.10', dns=True, clients=['192.168.0.50'])
        profile = self.store.load()
        profile['peer'] = {'client_id': 'cosa-client', 'credential_digest_sha256': 'ab' * 32, 'credential_salt': 'cd' * 32}
        self.store.save(profile)

    def read(self, name):
        with open(os.path.join(self.dir, name), 'rb') as file:
            return file.read()

    def test_new_certificate_and_host(self):
        old_cert, old_key = self.read('server.pem'), self.read('server.key')
        self.assertEqual(san_addresses(old_cert), [ipaddress.IPv4Address('192.168.0.10')])
        profile = self.store.change_host('10.1.2.3')
        self.assertEqual(profile['host'], '10.1.2.3')
        loaded = self.store.load()
        self.assertEqual(loaded['host'], '10.1.2.3')
        # Pairing, services and template are kept.
        self.assertEqual(loaded['peer']['client_id'], 'cosa-client')
        self.assertEqual(loaded['services'], {'dns': True, 'clock': False, 'clients': ['192.168.0.50']})
        self.assertEqual(loaded['template'], import_bootstrap(bootstrap()))
        self.assertEqual(san_addresses(self.read('server.pem')), [ipaddress.IPv4Address('10.1.2.3')])
        self.assertNotEqual(self.read('server.key'), old_key)
        self.store.tls_context()  # still loads and matches
        for name in ('server.pem', 'server.key', 'device.json'):
            self.assertEqual(os.stat(os.path.join(self.dir, name)).st_mode & 0o777, 0o600)

    def test_invalid_host_writes_nothing(self):
        before = {name: self.read(name) for name in ('server.pem', 'server.key', 'device.json')}
        for host in ('198.18.0.1', '8.8.8.8', 'not-an-ip', ''):
            with self.subTest(host=host), self.assertRaises(StoreError):
                self.store.change_host(host)
        self.assertEqual({name: self.read(name) for name in before}, before)


if __name__ == '__main__':
    unittest.main()
