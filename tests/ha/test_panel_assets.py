"""The panel's modules are served by Home Assistant below one address that changes with their content."""

from pathlib import Path
import re
import shutil

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant.setup import async_setup_component  # noqa: E402

from custom_components.cosa_local import panel  # noqa: E402

MODULES = sorted(path.name for path in panel.FRONTEND.glob('*.js'))
IMPORT = re.compile(r"^(?:import|export)\b[^;]*? from '([^']+)';", re.M | re.S)


def imports(name):
    return IMPORT.findall((panel.FRONTEND / name).read_text('utf-8'))


async def test_all_modules_are_served_as_javascript(hass, hass_client_no_auth, monkeypatch):
    everywhere = []
    monkeypatch.setattr(panel.frontend, 'add_extra_js_url', lambda _hass, url: everywhere.append(url))
    assert await async_setup_component(hass, 'http', {})
    await panel.setup(hass)
    assert everywhere == [f'{panel.ASSETS_URL}/dashboard-card.js']  # the card has to be known on every dashboard
    client = await hass_client_no_auth()
    for name in MODULES:
        answer = await client.get(f'{panel.ASSETS_URL}/{name}')
        assert answer.status == 200, name
        assert answer.content_type in ('text/javascript', 'application/javascript')
        assert await answer.text() == (panel.FRONTEND / name).read_text('utf-8')
    for address in ('/', '/../manifest.json', '/%2e%2e/manifest.json', '/missing.js'):
        assert (await client.get(panel.ASSETS_URL + address)).status in (403, 404), address


def test_modules_import_each_other_by_relative_address():
    """An absolute address would leave the versioned folder."""
    reached, waiting = set(), {'panel.js', 'dashboard-card.js'}
    while waiting:
        name = waiting.pop()
        reached.add(name)
        for target in imports(name):
            assert target.startswith('./'), f'{name} imports {target}'
            waiting |= {target.removeprefix('./')} - reached
    assert sorted(reached) == MODULES  # nothing missing, nothing unused


def test_only_modules_are_in_the_served_folder():
    assert sorted(path.name for path in panel.FRONTEND.iterdir()) == MODULES


def test_address_changes_with_any_module(tmp_path):
    folder = Path(shutil.copytree(panel.FRONTEND, tmp_path / 'frontend'))
    before = panel._fingerprint(folder)
    assert panel.ASSETS_URL.endswith('-' + before)
    texts = folder / 'texts.js'
    texts.write_text(texts.read_text('utf-8') + '\n', 'utf-8')
    assert panel._fingerprint(folder) != before
