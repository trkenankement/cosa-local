"""Make this repository's custom_components win over the plugin's testing_config.

The test modules here skip (pytest.importorskip) when homeassistant is missing.
"""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import custom_components  # noqa: E402,F401  (cached before the hass fixture adds testing_config)


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    """A fresh HA config folder per test.

    The plugin's default is its own package folder, shared by every test and
    every run: a startup file or .storage/cosa_local left there by one test
    (for instance one that failed before its cleanup) changed the result of
    the next.
    """
    return hass_tmp_config_dir


_STORE = ('_async_load', '_async_write_data', 'async_remove')
_REAL = {}
try:
    from homeassistant.helpers.storage import Store

    _REAL = {name: getattr(Store, name) for name in _STORE}
except ImportError:
    pass


@pytest.fixture
def real_storage(hass):
    """Files on the disk; the plugin's hass keeps what a Store writes in memory."""
    with patch.multiple(Store, **_REAL):
        yield


# ---- every dialog shown by any test has its texts (D09) --------------------

TRANSLATIONS = {
    language: json.loads(Path(ROOT, 'custom_components/cosa_local/translations', f'{language}.json').read_text('utf-8'))
    for language in ('en', 'tr')
}


def _placeholders(text):
    return set(re.findall(r'\{(\w+)\}', text))


def _texts(flow, language):
    """The part of the translation file that this dialog uses."""
    from homeassistant.config_entries import ConfigFlow, OptionsFlow

    texts = TRANSLATIONS[language]
    if isinstance(flow, ConfigFlow):
        return texts['config']
    if isinstance(flow, OptionsFlow):
        return texts['options']
    issue = {
        'BootstrapFileFlow': 'bootstrap_file_left',
        'StatisticsClockFlow': 'statistics_clock',
        'StorePermissionsFlow': 'store_permissions',
    }[type(flow).__name__]
    return texts['issues'][issue]['fix_flow']


def missing_texts(texts, result):
    """What the user would see as an empty label, a raw key or a raw {placeholder}."""
    given = set(result.get('description_placeholders') or {})
    kind, missing = result['type'].value, []

    def need(path, *keys):
        node = texts
        for key in (path, *keys):
            node = node.get(key, {}) if isinstance(node, dict) else {}
        if not node or not isinstance(node, str):
            missing.append('.'.join((path, *keys)))
        elif not _placeholders(node) <= given:
            missing.append('.'.join((path, *keys)) + ' placeholders')

    if kind == 'abort':
        need('abort', result['reason'])
    if kind == 'progress':
        need('progress', result['progress_action'])
    if kind in ('form', 'menu'):
        need('step', result['step_id'], 'title')
        need('step', result['step_id'], 'description')
    if kind == 'menu':
        for option in result['menu_options']:
            need('step', result['step_id'], 'menu_options', option)
    if kind == 'form':
        for field, value in (result['data_schema'].schema if result['data_schema'] else {}).items():
            inner = getattr(getattr(value, 'schema', None), 'schema', None)
            if inner is None:
                need('step', result['step_id'], 'data', str(field))
                continue
            need('step', result['step_id'], 'sections', str(field), 'name')
            for name in inner:
                need('step', result['step_id'], 'sections', str(field), 'data', str(name))
        for error in (result['errors'] or {}).values():
            need('error', error)
    return missing


@pytest.fixture(autouse=True)
def dialogs_have_texts(monkeypatch):
    from homeassistant.data_entry_flow import FlowHandler

    problems = []

    def checked(show):
        def wrapper(self, *args, **kwargs):
            result = show(self, *args, **kwargs)
            if type(self).__module__.startswith('custom_components.cosa_local'):
                for language in TRANSLATIONS:
                    problems.extend((language, text) for text in missing_texts(_texts(self, language), result))
            return result

        return wrapper

    for name in ('async_show_form', 'async_show_menu', 'async_show_progress', 'async_abort'):
        monkeypatch.setattr(FlowHandler, name, checked(getattr(FlowHandler, name)))
    yield
    assert not problems, f'dialog texts missing: {sorted(set(problems))}'
