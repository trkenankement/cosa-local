"""A private store with only a wrong owner or mode can be repaired; anything else cannot."""
import os
from pathlib import Path
import stat
import tempfile
import unittest

from custom_components.cosa_local.private import (create_entry_directory, entry_directory,
                                                   entry_permissions, repair_entry_permissions)


class StorePermissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = self.tmp.name
        self.token = create_entry_directory(self.config)
        self.entry = Path(self.config) / '.storage' / 'cosa_local' / self.token
        for name in ('device.json', 'server.key'):
            fd = os.open(self.entry / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.write(fd, b'{}')
            os.close(fd)

    def test_healthy_store_is_ok(self):
        self.assertEqual(entry_permissions(self.config, self.token), 'ok')

    def test_open_modes_are_tightened(self):
        os.chmod(self.entry, 0o755)
        os.chmod(self.entry / 'server.key', 0o644)
        self.assertEqual(entry_permissions(self.config, self.token), 'fixable')
        repair_entry_permissions(self.config, self.token)
        self.assertEqual(entry_permissions(self.config, self.token), 'ok')
        self.assertEqual(stat.S_IMODE(os.stat(self.entry).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(self.entry / 'server.key').st_mode), 0o600)
        self.assertEqual((self.entry / 'server.key').read_bytes(), b'{}')  # contents untouched
        entry_directory(self.config, self.token)  # opens again

    @unittest.skipUnless(os.getuid() == 0, 'changing the owner needs root, as on Home Assistant OS')
    def test_foreign_owner_is_taken_over_by_root(self):
        os.chown(self.entry / 'device.json', 1000, 1000)
        os.chown(self.entry, 1000, 1000)
        self.assertEqual(entry_permissions(self.config, self.token), 'fixable')
        repair_entry_permissions(self.config, self.token)
        self.assertEqual(entry_permissions(self.config, self.token), 'ok')
        self.assertEqual(os.stat(self.entry / 'device.json').st_uid, 0)

    def test_symlink_is_not_repaired(self):
        target = Path(self.config) / 'outside.json'
        target.write_text('{}')
        os.symlink(target, self.entry / 'state.json')
        os.chmod(self.entry, 0o755)
        self.assertEqual(entry_permissions(self.config, self.token), 'unfixable')
        with self.assertRaises(PermissionError):
            repair_entry_permissions(self.config, self.token)
        self.assertEqual(stat.S_IMODE(os.stat(self.entry).st_mode), 0o755)

    def test_hard_link_is_not_repaired(self):
        os.link(self.entry / 'device.json', Path(self.config) / 'copy.json')
        self.assertEqual(entry_permissions(self.config, self.token), 'unfixable')

    def test_missing_store_and_bad_token(self):
        self.assertEqual(entry_permissions(self.config, 'f' * 32), 'unfixable')
        self.assertEqual(entry_permissions(self.config, '../x'), 'unfixable')


if __name__ == '__main__':
    unittest.main()
