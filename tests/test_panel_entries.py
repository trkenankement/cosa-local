"""Panel entry selector labels (pure JS function, run with Node; no browser)."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'custom_components/cosa_local/frontend/entries.js'
SCRIPT = """
const mod = await import(process.argv[1]);
const t = {localDevice: 'Yerel cihaz', simulation: 'Simülasyon'};
const cases = JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(entries => mod.entryLabels(entries, t))));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js needed')
class EntryLabelTests(unittest.TestCase):
    def labels(self, *cases):
        out = subprocess.run(
            ['node', '--input-type=module', '-e', SCRIPT, MODULE.as_uri(), json.dumps(cases)],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return json.loads(out.stdout)

    def test_generated_numbers_skip_existing_titles(self):
        entries = [{'title': name} for name in ('Salon', 'Salon', 'Salon (1)', 'Salon (3)')]
        self.assertEqual(
            self.labels(entries),
            [
                ['Salon (2)', 'Salon (4)', 'Salon (1)', 'Salon (3)'],
            ],
        )

    def test_titles_tell_devices_apart(self):
        two = [
            {'entry_id': 'a', 'simulation': False, 'title': 'Salon'},
            {'entry_id': 'b', 'simulation': False, 'title': 'Yatak odası'},
        ]
        same = [
            {'entry_id': 'a', 'simulation': False, 'title': 'Cosa Local'},
            {'entry_id': 'b', 'simulation': False, 'title': 'Cosa Local'},
            {'entry_id': 'c', 'simulation': True, 'title': 'Cosa Local (Simülasyon)'},
        ]
        untitled = [
            {'entry_id': 'a', 'simulation': False},
            {'entry_id': 'b', 'simulation': True, 'title': '  '},
            {'entry_id': 'c', 'simulation': False, 'title': 7},
        ]
        self.assertEqual(
            self.labels(two, same, untitled),
            [
                ['Salon', 'Yatak odası'],
                ['Cosa Local (1)', 'Cosa Local (2)', 'Cosa Local (Simülasyon)'],
                ['Yerel cihaz (1)', 'Simülasyon', 'Yerel cihaz (2)'],
            ],
        )


if __name__ == '__main__':
    unittest.main()
