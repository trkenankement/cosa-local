"""Links in the documents resolve, and the menu names they use exist in the dialogs."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = sorted([*ROOT.glob('*.md'), *(ROOT / 'docs').glob('*.md'), ROOT / 'tests' / 'e2e' / 'README.md'])
# These two describe the past as well: old names are right there.
HISTORY = {'CHANGELOG.md', 'is-listesi.md'}
LINK = re.compile(r'\]\(([^)\s]+)\)')
MENU = {'README.en.md': ('en', re.compile(r'Configure → ([^*→]+)')),
        None: ('tr', re.compile(r'Yapılandır → ([^*→]+)'))}


def anchors(path):
    """The heading anchors as GitHub makes them."""
    text = re.sub(r'```.*?```', '', path.read_text('utf-8'), flags=re.S)
    found = set()
    for heading in re.findall(r'^#+ +(.+?)\s*$', text, re.M):
        plain = re.sub(r'\[([^]]*)\]\([^)]*\)', r'\1', heading).replace('İ', 'i̇').lower()
        found.add(re.sub(r'[^\w\- \u0307]', '', plain).replace(' ', '-'))
    return found


def menu_names(language):
    path = ROOT / 'custom_components' / 'cosa_local' / 'translations' / f'{language}.json'
    steps = json.loads(path.read_text('utf-8'))['options']['step']
    return {name for step in steps.values() for name in step.get('menu_options', {}).values()}


class DocumentTests(unittest.TestCase):
    def test_links_lead_somewhere(self):
        for document in DOCUMENTS:
            for link in LINK.findall(document.read_text('utf-8')):
                if link.startswith(('http:', 'https:', 'mailto:')):
                    continue
                with self.subTest(document=document.name, link=link):
                    name, _, anchor = link.partition('#')
                    target = (document.parent / name).resolve() if name else document
                    self.assertTrue(target.exists())
                    if anchor:
                        self.assertIn(anchor, anchors(target))

    def test_menu_names_are_the_ones_on_the_screen(self):
        for document in DOCUMENTS:
            if document.name in HISTORY:
                continue
            language, pattern = MENU.get(document.name, MENU[None])
            for name in pattern.findall(document.read_text('utf-8')):
                with self.subTest(document=document.name, name=name):
                    self.assertIn(name.strip(), menu_names(language))


if __name__ == '__main__':
    unittest.main()
