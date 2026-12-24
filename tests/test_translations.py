"""The texts of dialogs, notices and errors (D09).

Same keys and placeholders in both languages: test_release_consistency.py.
Whether every dialog a test opens has its texts: tests/ha/conftest.py.
"""

import ast
import json
from pathlib import Path
import re
import unittest

COMPONENT = Path(__file__).resolve().parents[1] / 'custom_components' / 'cosa_local'
SOURCES = sorted(COMPONENT.glob('*.py'))
ERROR_CLASSES = (
    'HomeAssistantError',
    'ServiceValidationError',
    'ConfigEntryError',
    'ConfigEntryNotReady',
    'ConfigEntryAuthFailed',
)
# English texts still written in the code (E12). Do not add any.
# Words that mean nothing to someone who only wants to heat their home.
TECHNICAL = {
    'tr': r'\b(HA|TLS|MQTT|DHCP|bootstrap|router|endpoint|token|broker|servis\w*|provizyon\w*|pencere açık|entity|entegrasyon girdisi)\b',
    'en': r'\b(HA|TLS|MQTT|DHCP|bootstrap|endpoint|token|broker|provisioning|setpoint)\b',
}


def texts(language):
    return json.loads((COMPONENT / 'translations' / f'{language}.json').read_text('utf-8'))


def leaves(node, path=()):
    if isinstance(node, str):
        yield '.'.join(path), node
        return
    for key, value in node.items():
        yield from leaves(value, (*path, key))


def constants(tree):
    return {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def module(name):
    return ast.parse((COMPONENT / name).read_text('utf-8'))


def flow_ranges():
    """RANGES of flow_options.py, read without Home Assistant."""
    for node in module('flow_options.py').body:
        if isinstance(node, ast.Assign) and node.targets[0].id == 'RANGES':
            return ast.literal_eval(node.value)
    raise AssertionError('RANGES not found')


class TranslationTests(unittest.TestCase):
    def test_no_dialog_text_is_left_over(self):
        """A text nothing refers to is one that was forgotten when a dialog changed."""
        used = (
            constants(module('config_flow.py'))
            | constants(module('flow_options.py'))
            | constants(module('network_preflight.py'))
            | constants(module('outdoor_choice.py'))
        )
        steps = {
            node.name.removeprefix('async_step_')
            for node in ast.walk(module('config_flow.py'))
            if isinstance(node, ast.AsyncFunctionDef) and node.name.startswith('async_step_')
        }
        composed = re.compile(r'native_\w+|bootstrap_\w+|flow_\w+_range')  # f'native_{result}' and so on
        from_home_assistant = {'already_configured', 'already_in_progress'}
        for part in ('config', 'options'):
            data = texts('en')[part]
            self.assertLessEqual(set(data['step']), steps)
            keys = {*data['error'], *data['abort'], *data.get('progress', {})}
            left = {key for key in keys - used - from_home_assistant if not composed.fullmatch(key)}
            self.assertEqual(left, set(), part)

    def test_notices_and_errors_exist(self):
        known = {*texts('en')['issues'], *texts('en')['exceptions'], *texts('en')['selector']}
        entities = {key for platform in texts('en')['entity'].values() for key in platform}
        for path in SOURCES:
            for node in ast.walk(ast.parse(path.read_text('utf-8'))):
                if (
                    isinstance(node, ast.keyword)
                    and node.arg == 'translation_key'
                    and isinstance(node.value, ast.Constant)
                ):
                    self.assertIn(node.value.value, known | entities, path.name)

    def test_no_english_errors_in_the_code(self):
        found = set()
        for path in SOURCES:
            for node in ast.walk(ast.parse(path.read_text('utf-8'))):
                if (
                    isinstance(node, ast.Call)
                    and getattr(node.func, 'id', getattr(node.func, 'attr', '')) in ERROR_CLASSES
                ):
                    found |= {arg.value if isinstance(arg, ast.Constant) else ast.unparse(arg) for arg in node.args}
        self.assertEqual(found, set())

    def test_number_fields_name_their_range(self):
        """H10: the range is in the help text, and it is the one that is checked."""
        for language in ('en', 'tr'):
            step = texts(language)['options']['step']['flow']
            helps = {**step['data_description'], **step['sections']['flow_advanced']['data_description']}
            errors = texts(language)['options']['error']
            for field, (low, high, _step, _unit) in flow_ranges().items():
                numbers = [str(number).replace('.', ',') if language == 'tr' else str(number) for number in (low, high)]
                found = re.findall(r'-?\d+(?:[.,]\d+)?', helps[field])[:2]
                self.assertEqual(found, numbers, (language, field))
                error = errors.get(f'{field}_range', '')
                if '{' not in error and error:
                    self.assertEqual(re.findall(r'-?\d+(?:[.,]\d+)?', error), numbers, (language, field))

    def test_plain_words(self):
        for language, pattern in TECHNICAL.items():
            data = texts(language)
            for part in ('config', 'options', 'issues', 'exceptions'):
                for path, text in leaves(data[part], (part,)):
                    text = re.sub(r'\S*\.json|\S*\.storage\S*', '', text)
                    self.assertNotRegex(text, pattern, f'{language}: {path}')

    def test_turkish_speaks_politely(self):
        """Always "siz": no singular imperative at the end of a sentence."""
        informal = re.compile(
            r'\b(senin|sana|seni|yapabilirsin|istersen|emin misin|kontrol et|tekrar dene|seç|gir|bekle|yaz|kapat)\s*[.!?]',
            re.I,
        )
        data = texts('tr')
        for part in ('config', 'options', 'issues', 'exceptions'):
            for path, text in leaves(data[part], (part,)):
                self.assertNotRegex(text, informal, path)


if __name__ == '__main__':
    unittest.main()
