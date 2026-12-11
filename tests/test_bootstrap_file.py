"""Reading the startup file from the HA config folder (no Home Assistant needed)."""
import os
from pathlib import Path
import tempfile
import unittest

from custom_components.cosa_local.bootstrap_file import delete_leftover_bootstrap, leftover_bootstrap, read_bootstrap
from custom_components.cosa_local.protocol_core.bootstrap import MAX_TEMPLATE, TemplateError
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
        for name in ('../outside.json', str(self.root / 'outside.json'), 'sub/inner.json',
                     str(sub / 'inner.json'), '/etc/passwd.json', 'sub/../../outside.json'):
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


class LeftoverBootstrapTests(unittest.TestCase):
    def test_found_until_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp)
            names = ('my_cosa.json', 'cosa_bootstrap.json')
            self.assertIsNone(leftover_bootstrap(tmp, names))
            (config / 'cosa_bootstrap.json').write_bytes(b'{}')
            self.assertEqual(leftover_bootstrap(tmp, names), 'cosa_bootstrap.json')
            (config / 'my_cosa.json').write_bytes(b'{}')
            self.assertEqual(leftover_bootstrap(tmp, names), 'my_cosa.json')
            (config / 'my_cosa.json').unlink()
            (config / 'cosa_bootstrap.json').unlink()
            os.symlink('/nonexistent', config / 'cosa_bootstrap.json')  # a dangling link still counts
            self.assertEqual(leftover_bootstrap(tmp, names), 'cosa_bootstrap.json')

    def test_ignores_names_outside_the_config_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'sub').mkdir()
            (Path(tmp) / 'sub' / 'x.json').write_bytes(b'{}')
            self.assertIsNone(leftover_bootstrap(tmp, ('sub/x.json', '../x.json', '', None, 5, 'secrets.yaml')))
            self.assertEqual(leftover_bootstrap(tmp, (str(Path(tmp) / 'sub' / 'x.json'),)), None)


class DeleteLeftoverTests(unittest.TestCase):
    def test_deletes_files_and_links_but_not_their_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / 'config'
            config.mkdir()
            names = ('my_cosa.json', 'cosa_bootstrap.json')
            self.assertEqual(delete_leftover_bootstrap(str(config), names), [])
            (config / 'my_cosa.json').write_bytes(b'{}')
            target = Path(tmp) / 'kept.json'
            target.write_bytes(b'{}')
            os.symlink(target, config / 'cosa_bootstrap.json')
            (config / 'other.json').write_bytes(b'{}')
            self.assertEqual(delete_leftover_bootstrap(str(config), names), ['my_cosa.json', 'cosa_bootstrap.json'])
            self.assertIsNone(leftover_bootstrap(str(config), names))
            self.assertTrue(target.exists())  # the link was removed, not what it pointed to
            self.assertTrue((config / 'other.json').exists())

    def test_leaves_folders_and_outside_names_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / 'config'
            (config / 'cosa_bootstrap.json').mkdir(parents=True)
            (Path(tmp) / 'outside.json').write_bytes(b'{}')
            names = ('cosa_bootstrap.json', '../outside.json', str(Path(tmp) / 'outside.json'), None)
            self.assertEqual(delete_leftover_bootstrap(str(config), names), [])
            self.assertTrue((config / 'cosa_bootstrap.json').is_dir())
            self.assertTrue((Path(tmp) / 'outside.json').exists())


if __name__ == '__main__':
    unittest.main()
