"""icons.json and quality_scale.yaml stay in step with the entities and translations."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).parents[1] / 'custom_components' / 'cosa_local'
# Home Assistant picks a fitting icon for these from the device class.
BY_DEVICE_CLASS = {
    ('sensor', 'temperature'),
    ('sensor', 'humidity'),
    ('sensor', 'rssi'),
    ('binary_sensor', 'connected'),
    ('binary_sensor', 'pending'),
}


class EntityFilesTests(unittest.TestCase):
    def setUp(self):
        self.icons = json.loads((ROOT / 'icons.json').read_text('utf-8'))['entity']
        self.names = json.loads((ROOT / 'strings.json').read_text('utf-8'))['entity']

    def test_every_entity_without_a_device_class_icon_has_its_own(self):
        named = {(platform, key) for platform, keys in self.names.items() for key in keys}
        drawn = {(platform, key) for platform, keys in self.icons.items() for key in keys}
        self.assertEqual(drawn, named - BY_DEVICE_CLASS)

    def test_icons_are_material_design_names(self):
        def names(value):
            for item in value.values():
                yield from names(item) if isinstance(item, dict) else [item]

        for icon in names(self.icons):
            self.assertRegex(icon, r'^mdi:[a-z0-9-]+$')

    def test_quality_scale_gives_a_reason_for_every_exemption(self):
        text = (ROOT / 'quality_scale.yaml').read_text('utf-8')
        rules = re.findall(r'^  ([a-z-]+):(.*)\n((?:    .*\n)*)', text, re.M)
        self.assertGreater(len(rules), 50)
        self.assertEqual(len({name for name, _, _ in rules}), len(rules))
        for name, value, more in rules:
            if value.strip() not in ('done', 'todo'):
                self.assertRegex(more, r'status: (exempt|todo|done)\n    comment: \S', name)


if __name__ == '__main__':
    unittest.main()
