"""Reading the startup file from the HA config folder (no Home Assistant needed)."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from custom_components.cosa_local import bootstrap_file
from custom_components.cosa_local.bootstrap_file import (
    delete_leftover_bootstrap,
    imported_template,
    leftover_bootstrap,
    read_bootstrap,
)
from custom_components.cosa_local.device_store import DeviceStore
from custom_components.cosa_local.private import create_entry_directory, entry_directory
from custom_components.cosa_local.protocol_core.bootstrap import MAX_TEMPLATE, TemplateError, import_bootstrap
from tests.test_local_auto import E, bootstrap


class ReadBootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / 'config'
        self.config.mkdir()
        (self.config / 'cosa_bootstrap.json').write_bytes(bootstrap())

    def read(self, name):
        return read_bootstrap(str(self.config), name)

    def test_name_and_absolute_path_in_config_folder(self):
        self.assertEqual(self.read('cosa_bootstrap.json')['identity']['endpoint'], E)
        self.assertEqual(self.read(str(self.config / 'cosa_bootstrap.json'))['identity']['endpoint'], E)

    def test_parent_traversal_and_other_folders(self):
        (self.root / 'outside.json').write_bytes(bootstrap())
        sub = self.config / 'sub'
        sub.mkdir()
        (sub / 'inner.json').write_bytes(bootstrap())
        for name in (
            '../outside.json',
            str(self.root / 'outside.json'),
            'sub/inner.json',
            str(sub / 'inner.json'),
            '/etc/passwd.json',
            'sub/../../outside.json',
        ):
            with self.subTest(name=name), self.assertRaises(TemplateError):
                self.read(name)

    def test_symlinks_are_refused(self):
        (self.root / 'outside.json').write_bytes(bootstrap())
        os.symlink(self.root / 'outside.json', self.config / 'link.json')
        with self.assertRaises(OSError):  # final component is never followed
            self.read('link.json')
        # A sub-folder link that resolves back to the config folder is still
        # opened by name inside the config folder, never walked.
        os.symlink(self.config, self.config / 'loop')
        self.assertEqual(self.read('loop/cosa_bootstrap.json')['identity']['endpoint'], E)
        os.symlink(self.root, self.config / 'up')
        with self.assertRaises(TemplateError):
            self.read('up/outside.json')

    def test_fifo_and_directory_are_refused(self):
        os.mkfifo(self.config / 'pipe.json')
        with self.assertRaises(TemplateError):
            self.read('pipe.json')
        (self.config / 'dir.json').mkdir()
        with self.assertRaises(TemplateError):
            self.read('dir.json')

    def test_non_json_name_and_missing_file(self):
        (self.config / 'cosa_bootstrap.txt').write_bytes(bootstrap())
        for name in ('cosa_bootstrap.txt', 'cosa_bootstrap', 'secrets.yaml', ''):
            with self.subTest(name=name), self.assertRaises(TemplateError):
                self.read(name)
        with self.assertRaises(FileNotFoundError):
            self.read('missing.json')

    def test_oversize_and_invalid_content(self):
        (self.config / 'big.json').write_bytes(b' ' * (MAX_TEMPLATE + 1))
        with self.assertRaises(TemplateError):
            self.read('big.json')
        (self.config / 'empty.json').write_bytes(b'')
        (self.config / 'bad.json').write_bytes(b'{"format": "other"}')
        for name in ('empty.json', 'bad.json'):
            with self.subTest(name=name), self.assertRaises(TemplateError):
                self.read(name)


def another_device():
    """A valid startup file of a different device."""
    return bootstrap().replace(E.encode(), b'9' * 24)


class LeftoverBootstrapTests(unittest.TestCase):
    NAMES = ('my_cosa.json', 'cosa_bootstrap.json')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / 'config'
        self.config.mkdir()
        self.template = import_bootstrap(bootstrap())

    def found(self, names=NAMES, template=...):
        return leftover_bootstrap(str(self.config), names, self.template if template is ... else template)

    def delete(self, names=NAMES):
        return delete_leftover_bootstrap(str(self.config), names, self.template)

    def assert_kept(self, path):
        self.assertIsNone(self.found())
        self.assertEqual(self.delete(), [])
        self.assertTrue(os.path.lexists(path))

    def test_found_until_deleted(self):
        self.assertIsNone(self.found())
        (self.config / 'cosa_bootstrap.json').write_bytes(bootstrap())
        self.assertEqual(self.found(), 'cosa_bootstrap.json')
        (self.config / 'my_cosa.json').write_bytes(bootstrap())
        self.assertEqual(self.found(), 'my_cosa.json')
        self.assertEqual(self.delete(), ['my_cosa.json', 'cosa_bootstrap.json'])
        self.assertIsNone(self.found())
        self.assertEqual(self.delete(), [])

    def test_ignores_names_outside_the_config_folder(self):
        (self.config / 'sub').mkdir()
        outside = [self.config / 'sub' / 'x.json', self.config.parent / 'x.json']
        for path in outside:
            path.write_bytes(bootstrap())
        names = ('sub/x.json', '../x.json', '', None, 5, 'secrets.yaml', *map(str, outside))
        self.assertIsNone(self.found(names))
        self.assertEqual(self.delete(names), [])
        self.assertTrue(all(path.exists() for path in outside))

    def test_other_files_are_neither_offered_nor_deleted(self):
        contents = {
            'another device': another_device(),
            'other settings': bootstrap(homeTemperature=20.5),
            'not a startup file': b'{}',
            'not JSON': b'\xff',
            'empty': b'',
        }
        path = self.config / 'cosa_bootstrap.json'
        for what, content in contents.items():
            with self.subTest(what):
                path.write_bytes(content)
                self.assert_kept(path)

    def test_links_and_folders_are_neither_offered_nor_deleted(self):
        # The import refuses both, so neither can be the imported file.
        path = self.config / 'cosa_bootstrap.json'
        path.mkdir()
        self.assert_kept(path)
        path.rmdir()
        target = self.config.parent / 'kept.json'
        target.write_bytes(bootstrap())
        path.symlink_to(target)
        self.assert_kept(path)
        self.assertTrue(target.exists())

    def test_nothing_is_offered_without_a_private_copy(self):
        (self.config / 'cosa_bootstrap.json').write_bytes(bootstrap())
        self.assertIsNone(self.found(template=None))

    def test_file_replaced_while_it_is_compared_is_kept(self):
        path = self.config / 'cosa_bootstrap.json'
        path.write_bytes(bootstrap())

        def read_then_replace(config_dir, name):
            template = read_bootstrap(config_dir, name)
            new = self.config / 'new'
            new.write_bytes(another_device())
            new.replace(path)
            return template

        with mock.patch.object(bootstrap_file, 'read_bootstrap', read_then_replace):
            self.assertEqual(self.delete(), [])
        self.assertEqual(path.read_bytes(), another_device())

    def test_imported_template_is_the_private_copy(self):
        token = create_entry_directory(str(self.config))
        self.assertIsNone(imported_template(str(self.config), token))  # nothing stored yet
        DeviceStore(entry_directory(str(self.config), token)).create(self.template, '192.168.1.5')
        self.assertEqual(imported_template(str(self.config), token), self.template)


if __name__ == '__main__':
    unittest.main()
