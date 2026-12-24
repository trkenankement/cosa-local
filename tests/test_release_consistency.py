"""Translations and release metadata stay consistent (no Home Assistant needed)."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'custom_components' / 'cosa_local'
PLACEHOLDER = re.compile(r'\{([A-Za-z0-9_]+)\}')


def flatten(obj, prefix=''):
    out = {}
    for key, value in obj.items():
        path = f'{prefix}.{key}' if prefix else key
        if isinstance(value, dict):
            out.update(flatten(value, path))
        else:
            out[path] = value
    return out


def load(path):
    return flatten(json.loads(path.read_text('utf-8')))


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.strings = load(COMPONENT / 'strings.json')
        self.en = load(COMPONENT / 'translations' / 'en.json')
        self.tr = load(COMPONENT / 'translations' / 'tr.json')

    def test_strings_json_is_english(self):
        self.assertEqual(self.strings, self.en)

    def test_same_keys(self):
        self.assertEqual(sorted(self.en.keys() - self.tr.keys()), [], 'missing in tr.json')
        self.assertEqual(sorted(self.tr.keys() - self.en.keys()), [], 'only in tr.json')

    def test_same_placeholders(self):
        for key, text in self.en.items():
            with self.subTest(key=key):
                self.assertIsInstance(text, str)
                self.assertIsInstance(self.tr.get(key), str)
                self.assertEqual(sorted(PLACEHOLDER.findall(text)), sorted(PLACEHOLDER.findall(self.tr[key])))

    def test_no_empty_text(self):
        for name, table in (('en', self.en), ('tr', self.tr)):
            for key, text in table.items():
                with self.subTest(language=name, key=key):
                    self.assertTrue(text.strip())


class ReleaseTests(unittest.TestCase):
    def test_manifest_version_is_top_changelog_entry(self):
        version = json.loads((COMPONENT / 'manifest.json').read_text('utf-8'))['version']
        headings = re.findall(r'^## +(\S+)', (ROOT / 'CHANGELOG.md').read_text('utf-8'), re.M)
        # A section for changes not yet released may sit above the latest version.
        headings = [h for h in headings if h not in ('Yayımlanmamış', 'Unreleased')]
        self.assertTrue(headings, 'CHANGELOG.md has no "## <version>" entry')
        self.assertEqual(headings[0], version)

    def test_marketplace_and_manifest_basics(self):
        manifest = json.loads((COMPONENT / 'manifest.json').read_text('utf-8'))
        self.assertEqual(manifest['domain'], 'cosa_local')
        self.assertRegex(manifest['version'], r'^\d+\.\d+\.\d+(b\d+)?$')
        marketplace = json.loads((ROOT / 'hacs.json').read_text('utf-8'))
        self.assertRegex(marketplace['homeassistant'], r'^\d{4}\.\d+\.\d+$')

    def test_readme_minimum_matches_marketplace(self):
        # The stated minimum is the oldest Home Assistant the HA test suite was run on.
        minimum = json.loads((ROOT / 'hacs.json').read_text('utf-8'))['homeassistant']
        major_minor = '.'.join(minimum.split('.')[:2])
        readme = (ROOT / 'README.md').read_text('utf-8')
        self.assertIn(f'Home Assistant ({major_minor} veya üstü)', readme)
        self.assertEqual(re.findall(r'Home Assistant \((\d{4}\.\d+) veya üstü\)', readme), [major_minor])


if __name__ == '__main__':
    unittest.main()
