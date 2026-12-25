"""Entries of older versions keep their options; a cancelled dialog leaves nothing behind.

Real entries here: private files, listener and pairing window are the real ones,
only on free loopback ports.
"""

import asyncio
import json
import os
import socket
from pathlib import Path

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402

from tests.ha.test_ha_integration import free_port  # noqa: E402

DOMAIN = 'cosa_local'
WIFI = {'ssid': 'Home', 'password': 'pw', 'bssid': '00:11:22:33:44:55', 'confirm': True}

# Everything the options dialogs of 1.1.0 could store, in the types they stored.
OPTIONS_1_1_0 = {
    'flow_method': 'viessmann',
    'flow_emitter': 'radiator',
    'flow_design_outdoor': -6.0,
    'flow_design_flow': 65.0,
    'flow_design_return': 50.0,
    'flow_slope': 1.2,
    'flow_level': 2.0,
    'flow_min_flow': 40.0,
    'flow_max_flow': 70.0,
    'flow_room_gain': 1.5,
    'flow_gains': 1.0,
    'flow_learn': False,
    'flow_modulation_entity': 'sensor.modulation',
    'flow_output_entity': 'number.boiler',
    'outdoor_entity': 'weather.home',
    'manual_guard': True,
    'ha_schedule': False,
    'history_enabled': True,
    'history_outdoor': False,
    'history_minutes': 30,
    'history_days': 90,
}
# 1.1.0 asked for nothing: an entry nobody ever configured.
OPTION_SETS = {
    'all': OPTIONS_1_1_0,
    'none': {},
    'some': {'flow_min_flow': 30.0, 'flow_max_flow': 65.0, 'history_days': 30},
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def loopback(monkeypatch, socket_enabled):
    """Entries listen on 127.0.0.1 and free ports instead of the LAN address and 8883."""
    import custom_components.cosa_local.config_flow as cf
    import custom_components.cosa_local.device_store as ds

    port, original = free_port(), ds.validate_profile

    def other_port(profile):
        profile['port'] = port if profile.get('port') == 8883 else profile['port']
        return original(profile)

    monkeypatch.setattr(ds, 'validate_profile', other_port)
    monkeypatch.setattr(cf, '_private_ipv4', lambda value: value)
    monkeypatch.setattr(
        cf, 'check_ports', lambda host, device=None: dict.fromkeys(('mqtt', 'dns_udp', 'dns_tcp', 'clock'), 'available')
    )
    return port


async def add_entry(hass, device_ip=''):
    flows = hass.config_entries.flow
    menu = await flows.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    form = await flows.async_configure(menu['flow_id'], {'next_step_id': 'fresh'})
    result = await flows.async_configure(form['flow_id'], {'host': '127.0.0.1', 'device_ip': device_ip})
    await hass.async_block_till_done()
    entry = result['result']
    assert entry.state is config_entries.ConfigEntryState.LOADED
    for flow in hass.config_entries.options.async_progress():
        hass.config_entries.options.async_abort(flow['flow_id'])
    return entry


async def open_step(hass, entry, step):
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(menu['flow_id'], {'next_step_id': step})


def unchanged_input(schema):
    """What the page sends when nothing was touched; empty fields are left out."""
    values = {}
    for key, kind in schema.schema.items():
        inner = getattr(getattr(kind, 'schema', None), 'schema', None)
        if isinstance(inner, dict):
            values[str(key)] = unchanged_input(kind.schema)
            continue
        value = key.default() if callable(key.default) else (key.description or {}).get('suggested_value')
        if value is not None:
            values[str(key)] = value
    return values


def files(hass, entry):
    """The private files that hold what the dialogs of 1.1.0 stored outside the options."""
    path = Path(hass.config.path('.storage/cosa_local', entry.data['storage'], 'device.json'))
    return json.loads(path.read_text('utf-8'))


def exact(options):
    return json.dumps(dict(options), sort_keys=True)  # 40 and 40.0 are not the same here


# ---- upgrade --------------------------------------------------------------


@pytest.mark.parametrize('stored', OPTION_SETS.values(), ids=OPTION_SETS)
async def test_options_of_1_1_0_survive_opening_saving_and_reloading(hass, loopback, stored):
    entry = await add_entry(hass, '127.0.0.2')
    hass.config_entries.async_update_entry(entry, options=stored, title='Kendi adım')
    profile = await hass.async_add_executor_job(files, hass, entry)

    async def reload():
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is config_entries.ConfigEntryState.LOADED
        assert await hass.async_add_executor_job(files, hass, entry) == profile
        assert entry.title == 'Kendi adım'

    await reload()
    assert exact(entry.options) == exact(stored)  # loading alone writes nothing

    # Opening every page and closing it again.
    for step in ('native', 'pair', 'services', 'outdoor', 'gas', 'flow', 'control', 'history'):
        form = await open_step(hass, entry, step)
        assert form['type'] is FlowResultType.FORM, form
        hass.config_entries.options.async_abort(form['flow_id'])
    assert exact(entry.options) == exact(stored)

    # Saving every page untouched: stored values stay, only defaults that were never stored are added.
    for step in ('services', 'outdoor', 'gas', 'flow', 'control', 'history'):
        form = await open_step(hass, entry, step)
        result = await hass.config_entries.options.async_configure(
            form['flow_id'], unchanged_input(form['data_schema'])
        )
        assert result['type'] is FlowResultType.CREATE_ENTRY, result
        await hass.async_block_till_done()
        assert exact({key: entry.options[key] for key in stored}) == exact(stored), step
    if stored is OPTIONS_1_1_0:
        assert exact(entry.options) == exact(stored)
    saved = exact(entry.options)
    await reload()
    assert exact(entry.options) == saved


@pytest.mark.parametrize('stored', OPTION_SETS.values(), ids=OPTION_SETS)
async def test_defaults_added_by_saving_mean_the_same_as_before(hass, loopback, stored):
    from custom_components.cosa_local import flow

    entry = await add_entry(hass)
    hass.config_entries.async_update_entry(entry, options=stored)
    before = flow.settings(entry.options)
    form = await open_step(hass, entry, 'flow')
    await hass.config_entries.options.async_configure(form['flow_id'], unchanged_input(form['data_schema']))
    assert flow.settings(entry.options) == before


# ---- cancel and failure ---------------------------------------------------


def running(hass):
    """Background work of the dialogs, and dialogs that are still open."""
    tasks = [
        task.get_name()
        for task in asyncio.all_tasks()
        if task.get_name().startswith('cosa_local_wi') or task.get_name() == 'cosa_local_wait_for_device'
    ]
    return (
        tasks,
        hass.data.get(DOMAIN, {}).get('wifi_setup', {}),
        hass.config_entries.options.async_progress(),
        hass.config_entries.flow.async_progress(),
    )


def sockets():
    """Open UDP sockets of this process: Wi-Fi setup uses two."""
    udp = {line.split()[9] for line in Path('/proc/self/net/udp').read_text().splitlines()[1:]}
    found = 0
    for name in os.listdir('/proc/self/fd'):
        try:
            target = os.readlink(f'/proc/self/fd/{name}')
        except OSError:
            continue  # the handle of this very listing
        found += target.startswith('socket:[') and target[8:-1] in udp
    return found


async def settle(hass):
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()


@pytest.mark.parametrize('device_ip', ['', '127.0.0.2'], ids=['unknown address', 'known address'])
async def test_closing_the_dialog_stops_the_wifi_setup(hass, loopback, device_ip):
    entry = await add_entry(hass, device_ip)
    backend, before = entry.runtime_data.backend, sockets()
    backend.close_pairing()
    form = await open_step(hass, entry, 'native')
    progress = await hass.config_entries.options.async_configure(form['flow_id'], WIFI)
    assert progress['type'] is FlowResultType.SHOW_PROGRESS
    await asyncio.sleep(0.3)
    assert sockets() > before and backend.pairing
    hass.config_entries.options.async_abort(progress['flow_id'])
    await settle(hass)
    assert running(hass) == ([], {}, [], [])
    assert sockets() == before
    assert not backend.pairing


@pytest.mark.parametrize('device_ip', ['', '127.0.0.2'], ids=['unknown address', 'known address'])
async def test_closing_the_dialog_after_a_failed_wifi_setup(hass, loopback, monkeypatch, device_ip):
    from custom_components.cosa_local.protocol_core import esptouch

    entry = await add_entry(hass, device_ip)
    entry.runtime_data.backend.close_pairing()

    async def nobody(*_args, **_kwargs):
        return None

    monkeypatch.setattr(esptouch, 'provision', nobody)
    form = await open_step(hass, entry, 'native')
    progress = await hass.config_entries.options.async_configure(form['flow_id'], WIFI)
    await settle(hass)
    form = await hass.config_entries.options.async_configure(progress['flow_id'])
    assert form['errors'] == {'base': 'native_esptouch_timeout', 'password': 'retype_password'}
    hass.config_entries.options.async_abort(form['flow_id'])
    await settle(hass)
    assert running(hass) == ([], {}, [], [])
    assert not entry.runtime_data.backend.pairing


async def test_closing_the_dialog_ends_the_permission_to_connect(hass, loopback):
    entry = await add_entry(hass)
    form = await open_step(hass, entry, 'pair')
    waiting = await hass.config_entries.options.async_configure(form['flow_id'], {'confirm': True})
    assert waiting['type'] is FlowResultType.SHOW_PROGRESS and entry.runtime_data.backend.pairing
    hass.config_entries.options.async_abort(waiting['flow_id'])
    await settle(hass)
    assert running(hass) == ([], {}, [], [])
    assert not entry.runtime_data.backend.pairing


async def test_device_that_was_told_the_address_may_still_connect(hass, loopback, monkeypatch):
    """The Wi-Fi details arrived; closing the dialog now must not shut the device out."""
    from types import SimpleNamespace
    from custom_components.cosa_local.protocol_core import esptouch, native_config

    entry = await add_entry(hass)

    async def found(*_args, **_kwargs):
        return SimpleNamespace(ip='127.0.0.2')

    async def accepted(*_args, **_kwargs):
        return True

    monkeypatch.setattr(esptouch, 'provision', found)
    monkeypatch.setattr(native_config, 'configure', accepted)
    form = await open_step(hass, entry, 'native')
    progress = await hass.config_entries.options.async_configure(form['flow_id'], WIFI)
    await settle(hass)
    waiting = await hass.config_entries.options.async_configure(progress['flow_id'])
    assert waiting['progress_action'] == 'wait_device'
    hass.config_entries.options.async_abort(waiting['flow_id'])
    await settle(hass)
    assert running(hass) == ([], {}, [], [])
    assert entry.runtime_data.backend.pairing  # only for the address that answered, and for 10 minutes


@pytest.mark.parametrize('action', ['async_unload', 'async_remove'])
async def test_entry_going_away_stops_its_wifi_setup(hass, loopback, action):
    entry = await add_entry(hass)
    before = sockets()
    form = await open_step(hass, entry, 'native')
    progress = await hass.config_entries.options.async_configure(form['flow_id'], WIFI)
    await asyncio.sleep(0.3)
    await getattr(hass.config_entries, action)(entry.entry_id)
    await settle(hass)
    tasks, registered, *_dialogs = running(hass)
    assert (tasks, registered) == ([], {})
    assert sockets() <= before
    if hass.config_entries.options.async_progress():
        hass.config_entries.options.async_abort(progress['flow_id'])


@pytest.mark.parametrize('step', ['fresh', 'simulation'])
@pytest.mark.parametrize('broken', ['provision_new', 'save_pending'])
async def test_failed_setup_leaves_no_files_and_no_entry(hass, loopback, monkeypatch, step, broken):
    from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore

    async def disk_full(*_args):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(FilePendingStore, broken, disk_full)
    flows = hass.config_entries.flow
    menu = await flows.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await flows.async_configure(menu['flow_id'], {'next_step_id': step})
    if step == 'fresh':
        result = await flows.async_configure(result['flow_id'], {'host': '127.0.0.1'})
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'storage_error'
    root = Path(hass.config.path('.storage/cosa_local'))
    assert await hass.async_add_executor_job(lambda: list(root.iterdir())) == []
    assert not hass.config_entries.async_entries(DOMAIN) and running(hass) == ([], {}, [], [])
    with socket.socket() as free:
        free.bind(('127.0.0.1', loopback))  # nothing listens


@pytest.mark.parametrize('step', ['fresh', 'device', 'network_check'])
async def test_closing_a_setup_form_leaves_nothing(hass, loopback, step):
    flows = hass.config_entries.flow
    menu = await flows.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    form = await flows.async_configure(menu['flow_id'], {'next_step_id': step})
    flows.async_abort(form['flow_id'])
    await settle(hass)
    assert running(hass) == ([], {}, [], [])
    assert not await hass.async_add_executor_job(os.path.exists, hass.config.path('.storage/cosa_local'))
