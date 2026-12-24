"""Recovery paths: private files with a wrong mode, and a listener that stopped.

Simulation entry only (no sockets). Runs in CI ("ha" job); skips without
homeassistant.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import issue_registry as ir  # noqa: E402

DOMAIN = 'cosa_local'


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def simulation(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    assert result['type'] is FlowResultType.CREATE_ENTRY, result
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    yield entry
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def test_open_permissions_are_offered_as_a_repair(hass, simulation):
    from custom_components.cosa_local.repairs import async_create_fix_flow

    entry = simulation
    directory = Path(hass.config.config_dir) / '.storage' / 'cosa_local' / entry.data['storage']
    await hass.config_entries.async_unload(entry.entry_id)
    os.chmod(directory, 0o755)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    issue_id = 'store_permissions_' + entry.entry_id
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.is_fixable

    flow = await async_create_fix_flow(hass, issue_id, issue.data)
    flow.hass = hass
    form = await flow.async_step_init()
    assert form['type'] is FlowResultType.FORM
    done = await flow.async_step_confirm({})
    assert done['type'] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert os.stat(directory).st_mode & 0o077 == 0
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_store_that_needs_more_than_a_mode_fix_is_not_offered(hass, simulation):
    entry = simulation
    directory = Path(hass.config.config_dir) / '.storage' / 'cosa_local' / entry.data['storage']
    await hass.config_entries.async_unload(entry.entry_id)
    link = Path(hass.config.config_dir) / 'copy.json'
    os.link(directory / 'pending.json', link)  # a hard link is not a permission slip
    os.chmod(directory, 0o755)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert ir.async_get(hass).async_get_issue(DOMAIN, 'store_permissions_' + entry.entry_id) is None
    os.unlink(link)
    os.chmod(directory, 0o700)


async def test_stopped_listener_reloads_once_then_keeps_the_notice(hass, simulation):
    entry = simulation
    issue_id = 'listener_stopped_' + entry.entry_id
    entry.runtime_data.listener_failed()
    await hass.async_block_till_done()
    # Reloaded: the entry listens again and the notice is gone.
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    first = entry.runtime_data
    # Failing again soon after: no reload loop, the notice stays.
    first.listener_failed()
    await hass.async_block_till_done()
    assert entry.runtime_data is first
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
