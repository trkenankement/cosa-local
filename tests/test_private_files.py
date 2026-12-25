"""Shared private-file helpers and credential-key denylist."""

import os
from pathlib import Path
import tempfile
import unittest

from custom_components.cosa_local.device_store import DeviceStore, StoreError, read_private, write_private
from custom_components.cosa_local.protocol_core.credential_keys import has_credential_key, is_credential_key
from custom_components.cosa_local.protocol_core.private_files import open_private_dir, read_private_file, write_atomic


class PrivateFilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        os.chmod(self.dir, 0o700)

    def dfd(self):
        fd = open_private_dir(self.dir)
        self.addCleanup(os.close, fd)
        return fd

    def test_atomic_write_and_read(self):
        dfd = self.dfd()
        write_atomic(dfd, 'a.json', b'{"x":1}\n')
        self.assertEqual(read_private_file(dfd, 'a.json'), b'{"x":1}\n')
        self.assertEqual((self.dir / 'a.json').stat().st_mode & 0o777, 0o600)
        write_atomic(dfd, 'a.json', b'{"x":2}\n')
        self.assertEqual(read_private_file(dfd, 'a.json'), b'{"x":2}\n')
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ['a.json'])  # no temporary left

    def test_exclusive_never_replaces(self):
        dfd = self.dfd()
        write_atomic(dfd, 'm.json', b'one', exclusive=True)
        with self.assertRaises(FileExistsError):
            write_atomic(dfd, 'm.json', b'two', exclusive=True)
        self.assertEqual(read_private_file(dfd, 'm.json'), b'one')
        self.assertEqual(os.stat('m.json', dir_fd=dfd).st_nlink, 1)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ['m.json'])

    def test_refusals(self):
        dfd = self.dfd()
        write_atomic(dfd, 'f.json', b'x' * 10)
        with self.assertRaises(PermissionError):  # size bound
            read_private_file(dfd, 'f.json', limit=9)
        with self.assertRaises(ValueError):  # caller's size error type
            read_private_file(dfd, 'f.json', limit=9, size_error=ValueError)
        os.link(self.dir / 'f.json', self.dir / 'g.json')
        with self.assertRaises(PermissionError):  # hard link (st_nlink 2)
            read_private_file(dfd, 'f.json')
        os.unlink(self.dir / 'g.json')
        os.chmod(self.dir / 'f.json', 0o640)
        with self.assertRaises(PermissionError):  # group-readable
            read_private_file(dfd, 'f.json')
        os.chmod(self.dir / 'f.json', 0o600)
        os.symlink('f.json', self.dir / 'link.json')
        with self.assertRaises(OSError):  # symlink not followed
            read_private_file(dfd, 'link.json')
        os.mkfifo(self.dir / 'pipe.json', 0o600)
        with self.assertRaises(PermissionError):  # FIFO is not a regular file
            read_private_file(dfd, 'pipe.json')

    def test_directory_checks(self):
        os.chmod(self.dir, 0o750)
        with self.assertRaises(StoreError):
            write_private(self.dir, 'device.json', b'{}')
        os.chmod(self.dir, 0o700)
        os.symlink(self.dir, self.dir.parent / (self.dir.name + '-link'))
        self.addCleanup(os.unlink, self.dir.parent / (self.dir.name + '-link'))
        with self.assertRaises(OSError):
            open_private_dir(self.dir.parent / (self.dir.name + '-link'))

    def test_device_store_uses_strict_checks(self):
        write_private(self.dir, 'state.json', b'{}')
        self.assertEqual(read_private(self.dir, 'state.json'), b'{}')
        self.assertIsNone(read_private(self.dir, 'missing.json'))
        os.link(self.dir / 'state.json', self.dir / 'copy.json')
        with self.assertRaises(StoreError):
            read_private(self.dir, 'state.json')

    def test_tls_files_need_single_link(self):
        try:
            from custom_components.cosa_local.certs import generate
        except ImportError as exc:  # pragma: no cover
            self.skipTest(str(exc))
        cert, key = generate('192.168.0.10')
        write_private(self.dir, 'server.pem', cert)
        write_private(self.dir, 'server.key', key)
        DeviceStore(self.dir).tls_context()
        os.link(self.dir / 'server.key', self.dir / 'other.key')
        with self.assertRaises(StoreError):
            DeviceStore(self.dir).tls_context()


class CredentialKeyTests(unittest.TestCase):
    def test_denylist(self):
        for key in (
            'password',
            'Wifi_Password',
            'auth_token',
            'private-key',
            'apiKey',
            'token',
            'PIN',
            'psk',
            'refresh_token',
            'clientSecret',
            'wifiPassphrase',
            'Authorization',
        ):
            with self.subTest(key=key):
                self.assertTrue(is_credential_key(key))
        for key in ('endpoint', 'homeTemperature', 'pinned_note', 'timeZone', 'mode', 'tokens'):
            with self.subTest(key=key):
                self.assertFalse(is_credential_key(key))

    def test_nested(self):
        self.assertFalse(has_credential_key({'a': [{'b': 1}], 'c': {'d': 'password'}}))  # values are not keys
        self.assertTrue(has_credential_key({'a': [{'b': {'api_key': 1}}]}))
        self.assertTrue(has_credential_key([{'x': 1}, {'Secret': 2}]))


if __name__ == '__main__':
    unittest.main()
