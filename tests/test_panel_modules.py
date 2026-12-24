"""Modules of the panel that need no browser: texts and the weekly program (run with Node)."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

FRONTEND = Path(__file__).resolve().parents[1] / 'custom_components/cosa_local/frontend'
TURKISH_LETTER = re.compile(r'[çğıöşüÇĞİÖŞÜ]')


def run(script, *arguments):
    """The value that the script passes to show(); ``load(name)`` imports a module of the panel."""
    start = "const load = name => import(process.argv[1] + '/' + name); const show = value => console.log(JSON.stringify(value));\n"
    out = subprocess.run(
        [
            'node',
            '--input-type=module',
            '-e',
            start + script,
            FRONTEND.as_uri(),
            *(json.dumps(argument) for argument in arguments),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which('node'), 'Node.js needed')
class TextTests(unittest.TestCase):
    def test_every_text_exists_in_both_languages(self):
        turkish, english = run("""
            const { textsFor } = await load('texts.js');
            const flat = (node, path, out) => {
              if (node === null || typeof node !== 'object') out[path] = typeof node === 'function' ? `function/${node.length}` : node;
              else for (const [key, value] of Object.entries(node)) flat(value, path ? `${path}.${key}` : key, out);
              return out;
            };
            show([flat(textsFor('tr-TR'), '', {}), flat(textsFor('en-GB'), '', {})]);
        """)
        self.assertEqual(turkish.keys(), english.keys())
        for key, text in turkish.items():
            with self.subTest(key=key):
                self.assertTrue(text and english[key])
                self.assertEqual(text.startswith('function/'), english[key].startswith('function/'))
                self.assertIsNone(TURKISH_LETTER.search(english[key]))
                if text.startswith('function/'):
                    self.assertEqual(text, english[key])

    def test_texts_are_only_in_the_text_table(self):
        for path in FRONTEND.glob('*.js'):
            if path.name == 'texts.js':
                continue
            code = re.sub(r'/\*.*?\*/|//[^\n]*', '', path.read_text('utf-8'), flags=re.S)
            with self.subTest(module=path.name):
                self.assertIsNone(TURKISH_LETTER.search(code))


@unittest.skipUnless(shutil.which('node'), 'Node.js needed')
class ProgramTests(unittest.TestCase):
    def test_next_change_uses_the_time_zone_of_home_assistant(self):
        rows = ['3' * 24 + '2' * 72] * 6 + ['3' * 96]
        found = run(
            """
            const { nextTransition } = await load('program-model.js');
            const rows = JSON.parse(process.argv[2]);
            const at = (time, zone) => nextTransition(rows, zone, new Date(time));
            show([at('2026-12-21T02:00:00Z', 'Europe/Istanbul'), at('2026-12-21T02:00:00Z', 'America/New_York'),
              at('2026-12-21T04:00:00Z', 'Europe/Istanbul'), at('2026-12-21T04:00:00Z', 'No/Zone'),
              nextTransition(rows.map(() => '2'.repeat(96)), 'Europe/Istanbul')]);
        """,
            rows,
        )
        self.assertEqual(
            found,
            [
                {'day': 0, 'slot': 24, 'profile': 'home'},  # Monday 05:00 in Istanbul
                {'day': 0, 'slot': 24, 'profile': 'home'},  # still Sunday evening in New York
                {'day': 1, 'slot': 0, 'profile': 'sleep'},  # Monday 07:00 in Istanbul
                None,
                None,
            ],
        )

    def test_edits_are_put_on_top_of_a_changed_program(self):
        base = ['2' * 96] * 7
        mine = ['3' + '2' * 95] + base[1:]
        theirs = base[:6] + ['4' * 96]
        merged, no_conflict, conflict, kept, given_up = run(
            """
            const { conflicts, joinSlots, rebase } = await load('program-model.js');
            const [base, mine, theirs, same] = JSON.parse(process.argv[2]);
            show([rebase(base, mine, theirs), conflicts(base, mine, theirs), joinSlots(conflicts(base, mine, same)),
              rebase(base, mine, same), rebase(base, mine, same, true)]);
        """,
            [base, mine, theirs, ['4' + '2' * 94 + '5'] + base[1:]],
        )
        self.assertEqual(merged, [mine[0], *base[1:6], theirs[6]])
        self.assertEqual(no_conflict, [])
        self.assertEqual(conflict, [{'day': 0, 'start': 0, 'end': 1}])
        self.assertEqual(kept[0], '3' + '2' * 94 + '5')
        self.assertEqual(given_up[0], '4' + '2' * 94 + '5')

    def test_templates_are_complete_programs(self):
        self.assertEqual(
            run("""
            const { TEMPLATE_NAMES, isProgram, templateRows } = await load('program-model.js');
            show(TEMPLATE_NAMES.map(name => [name, isProgram(templateRows(name))]));
        """),
            [['office', True], ['remote', True], ['early', True], ['evening', True]],
        )


if __name__ == '__main__':
    unittest.main()
