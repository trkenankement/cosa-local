"""The panel stays while a Cosa Local entry exists, loaded or not.

If it vanished while its only entry is reloaded, disabled or waiting for a new
attempt, the browser would leave for the start page and an unsaved program
would be lost.
"""

import errno

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant.components.frontend import async_panel_exists  # noqa: E402
from homeassistant.config_entries import ConfigEntryDisabler  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events  # noqa: E402

from custom_components.cosa_local.private import create_entry_directory, entry_directory  # noqa: E402
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore  # noqa: E402

DOMAIN, PANEL = 'cosa_local', 'cosa-local'


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def add(hass, kind='simulation', title='Salon'):
    config = hass.config.config_dir
    token = await hass.async_add_executor_job(create_entry_directory, config)
    path = await hass.async_add_executor_job(entry_directory, config, token)
    await FilePendingStore(path).provision_new()
    entry = MockConfigEntry(domain=DOMAIN, title=title, data={'kind': kind, 'storage': token, 'format': 3})
    entry.add_to_hass(hass)
    # The first setup of the integration also sets up its entries.
    if DOMAIN in hass.config.components:
        await hass.config_entries.async_setup(entry.entry_id)
    else:
        await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    return entry


async def listed(hass, hass_ws_client):
    client = await hass_ws_client(hass)
    await client.send_json({'id': 1, 'type': 'cosa_local/entries'})
    return (await client.receive_json())['result']


@pytest.fixture
def port_in_use(monkeypatch):
    import custom_components.cosa_local.ha_runtime as ha_runtime

    async def fail(*args):
        raise OSError(errno.EADDRINUSE, 'synthetic')

    monkeypatch.setattr(ha_runtime, 'create_runtime', fail)


async def test_panel_stays_during_a_reload(hass):
    entry = await add(hass)
    changes = async_capture_events(hass, 'panels_updated')
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert async_panel_exists(hass, PANEL) and changes == []
    await hass.config_entries.async_remove(entry.entry_id)


async def test_panel_stays_while_the_only_entry_is_disabled(hass, hass_ws_client):
    entry = await add(hass)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert async_panel_exists(hass, PANEL)
    (shown,) = await listed(hass, hass_ws_client)
    assert (shown['state'], shown['disabled'], shown['reason']) == ('not_loaded', True, None)
    assert (shown['entry_id'], shown['simulation'], shown['title']) == (entry.entry_id, True, 'Salon')
    await hass.config_entries.async_remove(entry.entry_id)


async def test_entry_that_never_loaded_is_listed_with_its_reason(hass, hass_ws_client, port_in_use):
    entry = await add(hass, kind='device')
    assert async_panel_exists(hass, PANEL)
    (shown,) = await listed(hass, hass_ws_client)
    assert (shown['state'], shown['disabled'], shown['simulation']) == ('setup_retry', False, False)
    assert (shown['reason'], shown['reason_key']) == (entry.reason, 'port_in_use')
    assert entry.reason
    await hass.config_entries.async_remove(entry.entry_id)


async def test_loaded_entries_come_first(hass, hass_ws_client):
    first, second = await add(hass, title='A'), await add(hass, title='B')
    await hass.config_entries.async_unload(first.entry_id)
    shown = await listed(hass, hass_ws_client)
    assert [(entry['title'], entry['state']) for entry in shown] == [('B', 'loaded'), ('A', 'not_loaded')]
    for entry in (first, second):
        await hass.config_entries.async_remove(entry.entry_id)


async def test_panel_goes_with_the_last_entry_and_comes_back(hass):
    first, second = await add(hass), await add(hass)
    await hass.config_entries.async_remove(first.entry_id)
    assert async_panel_exists(hass, PANEL)
    await hass.config_entries.async_unload(second.entry_id)
    await hass.config_entries.async_remove(second.entry_id)
    assert not async_panel_exists(hass, PANEL)
    third = await add(hass)
    assert async_panel_exists(hass, PANEL)
    await hass.config_entries.async_remove(third.entry_id)
