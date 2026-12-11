"""Reading the startup file from the HA config folder (no Home Assistant needed)."""
import os
from pathlib import Path
import tempfile
import unittest

from custom_components.cosa_local.bootstrap_file import read_bootstrap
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


if __name__ == '__main__':
    unittest.main()
