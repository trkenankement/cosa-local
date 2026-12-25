"""Setup, options and network check dialogs: checks on what the user typed.

The entries here have LAN addresses this machine does not have, so the entry
setup itself is replaced and nothing is opened on the network.
"""

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402

from tests.test_local_auto import bootstrap  # noqa: E402

DOMAIN = 'cosa_local'
HOST, OTHER_HOST, COSA = '192.168.1.10', '192.168.1.11', '192.168.1.50'
FREE = dict.fromkeys(('mqtt', 'dns_udp', 'dns_tcp', 'clock'), 'available')


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
def ports(monkeypatch):
    """Result of the port check; tests change it."""
    import custom_components.cosa_local as integration
    import custom_components.cosa_local.config_flow as cf

    status = dict(FREE)
    monkeypatch.setattr(cf, 'check_ports', lambda host, device=None: dict(status))
    monkeypatch.setattr(integration, 'async_setup_entry', AsyncMock(return_value=True))
    monkeypatch.setattr(integration, 'async_unload_entry', AsyncMock(return_value=True))
    return status


async def open_setup(hass, step):
    flows = hass.config_entries.flow
    menu = await flows.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    return await flows.async_configure(menu['flow_id'], {'next_step_id': step})


async def submit_setup(hass, step, **values):
    form = await open_setup(hass, step)
    return await hass.config_entries.flow.async_configure(form['flow_id'], values)


async def add_entry(hass, host=HOST, device_ip=COSA):
    result = await submit_setup(hass, 'fresh', host=host, device_ip=device_ip)
    assert result['type'] is FlowResultType.CREATE_ENTRY, result
    await hass.async_block_till_done()
    return result['result']


def write_startup_file(hass, content, name='cosa_bootstrap.json'):
    with open(hass.config.path(name), 'wb') as file:
        file.write(content)


async def open_options(hass, entry, step):
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    return await options.async_configure(menu['flow_id'], {'next_step_id': step})


async def running_entry(hass, **options):
    """An entry whose runtime is a stand-in with the real private files."""
    from custom_components.cosa_local.device_store import DeviceStore
    from custom_components.cosa_local.private import entry_directory

    entry = await add_entry(hass)
    path = await hass.async_add_executor_job(entry_directory, hass.config.config_dir, entry.data['storage'])
    status = {'connected': False, 'live_ready': False, 'pairing_open': False}
    entry.runtime_data = SimpleNamespace(
        auto=object(),
        simulation=False,
        closed=False,
        pairing_ip=COSA,
        services=None,
        device_store=DeviceStore(path),
        diagnostics=lambda: dict(status),
        status=status,
    )
    hass.config_entries.async_update_entry(entry, options=options)
    return entry


# ---- the Cosa address -----------------------------------------------------


@pytest.mark.parametrize('step', ['fresh', 'device'])
async def test_home_assistants_own_address_is_not_the_cosa(hass, ports, step):
    """A14: pairing would wait for a login from the wrong machine."""
    await hass.async_add_executor_job(write_startup_file, hass, bootstrap())
    values = {'host': HOST, 'device_ip': HOST, **({'bootstrap': 'cosa_bootstrap.json'} if step == 'device' else {})}
    result = await submit_setup(hass, step, **values)
    assert result['type'] is FlowResultType.FORM and result['errors'] == {'device_ip': 'own_address'}
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {**values, 'device_ip': COSA})
    assert result['type'] is FlowResultType.CREATE_ENTRY


async def test_home_assistants_own_address_is_refused_in_the_other_dialogs(hass, ports):
    result = await submit_setup(hass, 'network_check', host=HOST, device=HOST)
    assert result['errors'] == {'device': 'own_address'}
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'services')
    result = await hass.config_entries.options.async_configure(
        form['flow_id'], {'device_ip': HOST, 'dns': False, 'clock': False}
    )
    assert result['errors'] == {'device_ip': 'own_address'}


async def test_one_cosa_address_belongs_to_one_entry(hass, ports):
    """A55: two entries for the same Cosa."""
    await add_entry(hass)
    second = await submit_setup(hass, 'fresh', host=OTHER_HOST, device_ip=COSA)
    assert second['type'] is FlowResultType.FORM and second['errors'] == {'device_ip': 'address_in_other_entry'}
    second = await hass.config_entries.flow.async_configure(
        second['flow_id'], {'host': OTHER_HOST, 'device_ip': '192.168.1.51'}
    )
    assert second['type'] is FlowResultType.CREATE_ENTRY


async def test_services_refuse_the_address_of_another_entry_only_when_it_is_new(hass, ports):
    entry = await running_entry(hass)
    await add_entry(hass, OTHER_HOST, '192.168.1.51')
    options = hass.config_entries.options
    form = await open_options(hass, entry, 'services')
    result = await options.async_configure(form['flow_id'], {'device_ip': '192.168.1.51', 'dns': False, 'clock': False})
    assert result['errors'] == {'device_ip': 'address_in_other_entry'}
    # Two entries that already share an address (allowed up to 1.2.0b1) keep working.
    store = entry.runtime_data.device_store
    profile = await hass.async_add_executor_job(store.load)
    profile['services']['clients'] = ['192.168.1.51']
    await hass.async_add_executor_job(store.save, profile)
    form = await open_options(hass, entry, 'services')
    result = await options.async_configure(form['flow_id'], {'device_ip': '192.168.1.51', 'dns': True, 'clock': False})
    assert result['type'] is FlowResultType.CREATE_ENTRY


async def test_services_refuse_a_port_that_another_program_uses(hass, ports):
    entry = await running_entry(hass)
    ports.update(dns_tcp='in_use', clock='in_use')
    options = hass.config_entries.options
    form = await open_options(hass, entry, 'services')
    result = await options.async_configure(form['flow_id'], {'device_ip': COSA, 'dns': True, 'clock': True})
    assert result['errors'] == {'dns': 'port_busy', 'clock': 'port_busy'}
    result = await options.async_configure(form['flow_id'], {'device_ip': COSA, 'dns': False, 'clock': False})
    assert result['type'] is FlowResultType.CREATE_ENTRY


async def test_second_device_needs_its_own_home_assistant_address(hass, ports):
    await running_entry(hass)
    ports['mqtt'] = 'in_use'
    result = await submit_setup(hass, 'fresh', host=HOST, device_ip='192.168.1.51')
    assert result['errors'] == {'host': 'host_in_other_entry'}
    result = await submit_setup(hass, 'fresh', host=OTHER_HOST, device_ip='192.168.1.51')
    assert result['errors'] == {'host': 'mqtt_port_busy'}


async def test_two_devices_have_different_names(hass, ports):
    """H14"""
    titles = [(await add_entry(hass, f'192.168.1.1{n}', f'192.168.1.5{n}')).title for n in range(3)]
    assert titles == ['Cosa Local', 'Cosa Local 2', 'Cosa Local 3']


# ---- startup file ---------------------------------------------------------


@pytest.mark.parametrize(
    ('name', 'content', 'error'),
    [
        ('missing.json', None, 'bootstrap_missing'),
        ('folder.json', 'folder', 'bootstrap_unreadable'),
        ('link.json', 'link', 'bootstrap_unreadable'),
        ('sub/cosa_bootstrap.json', b'{}', 'bootstrap_location'),
        ('cosa_bootstrap.txt', b'{}', 'bootstrap_location'),
        ('broken.json', b'{', 'bootstrap_invalid'),
        ('other.json', b'{"format": "something else"}', 'bootstrap_invalid'),
        (
            'cooling.json',
            bootstrap().replace(b'"operationMode": "heating"', b'"operationMode": "cooling"'),
            'bootstrap_unsupported',
        ),
    ],
)
async def test_startup_file_error_says_what_is_wrong(hass, ports, name, content, error):
    """H09"""
    from pathlib import Path

    path = Path(hass.config.path(name))

    def prepare():
        path.parent.mkdir(exist_ok=True)
        if content == 'folder':
            path.mkdir()
        elif content == 'link':
            path.symlink_to(hass.config.path('elsewhere.json'))
        elif content is not None:
            path.write_bytes(content)

    await hass.async_add_executor_job(prepare)
    result = await submit_setup(hass, 'device', bootstrap=name, host=HOST, device_ip='')
    assert result['errors'] == {'bootstrap': error}
    assert result['description_placeholders']['file'] == name


# ---- network check --------------------------------------------------------


async def test_network_check_names_cosa_locals_own_port(hass, ports):
    """H05: a running Cosa Local is no reason to look for another program."""
    await running_entry(hass)
    ports['mqtt'] = 'in_use'
    result = await submit_setup(hass, 'network_check', host=HOST)
    assert result['step_id'] == 'network_own'
    ports['mqtt'] = 'available'
    result = await submit_setup(hass, 'network_check', host=HOST)
    assert result['step_id'] == 'network_ok'
    ports['mqtt'] = 'in_use'
    result = await submit_setup(hass, 'network_check', host=OTHER_HOST)  # no entry of ours there
    assert result['step_id'] == 'network_busy'
    ports['mqtt'] = 'denied'
    result = await submit_setup(hass, 'network_check', host=OTHER_HOST)
    assert result['step_id'] == 'network_failed'
    ports.update(dict.fromkeys(ports, 'address_unavailable'))
    result = await submit_setup(hass, 'network_check', host=OTHER_HOST)
    assert result['errors'] == {'host': 'address_not_on_host'}


async def test_network_check_result_has_no_words_of_another_language(hass, ports):
    """H13: placeholders are shown as they are, whatever language the user has."""
    ports.update(dns_udp='in_use', device_http='tcp_open')
    for language in ('tr', 'en'):
        hass.config.language = language
        result = await submit_setup(hass, 'network_check', host=HOST, device=COSA)
        assert result['description_placeholders'] == {'dns': '✗', 'clock': '✓', 'device': '✓'}
    del ports['device_http']
    result = await submit_setup(hass, 'network_check', host=HOST)
    assert result['description_placeholders']['device'] == '–'


async def test_network_check_again_keeps_the_addresses(hass, ports):
    """H13"""
    result = await submit_setup(hass, 'network_check', host=OTHER_HOST, device=COSA)
    form = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'network_check'})
    fields = {str(key): key for key in form['data_schema'].schema}
    assert fields['host'].default() == OTHER_HOST
    assert fields['device'].description == {'suggested_value': COSA}


# ---- simulation -----------------------------------------------------------


async def test_simulation_has_no_configure_button(hass):
    """H04: it opened the review form of manually approved entries."""
    form = await open_setup(hass, 'simulation')
    entry = form['result']
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert not entry.supports_options
    assert 'next_flow' not in form
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


# ---- flow temperature -----------------------------------------------------

STORED_1_1_0 = {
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
    'history_days': 90,
    'outdoor_entity': 'weather.home',
}


def shown(form):
    """What the user sees: every field with its value, sections opened."""
    values = {}
    for key, kind in form['data_schema'].schema.items():
        inner = getattr(kind, 'schema', None)
        if inner is not None and hasattr(inner, 'schema') and isinstance(inner.schema, dict):
            values[str(key)] = shown({'data_schema': inner})
        else:
            filled = (key.description or {}).get('suggested_value')
            values[str(key)] = key.default() if callable(key.default) else filled
    return values


async def test_flow_options_of_older_versions_stay_the_same(hass, ports):
    """H03: the form is divided now, the stored options are not."""
    entry = await running_entry(hass, **STORED_1_1_0)
    form = await open_options(hass, entry, 'flow')
    values = shown(form)
    values['flow_advanced'] = {key: value for key, value in values['flow_advanced'].items() if value is not None}
    values = {key: value for key, value in values.items() if value is not None}
    result = await hass.config_entries.options.async_configure(form['flow_id'], values)
    assert result['type'] is FlowResultType.CREATE_ENTRY, result
    assert entry.options == STORED_1_1_0


@pytest.mark.parametrize(
    ('field', 'value', 'low', 'high'),
    [
        ('flow_min_flow', 15, '20', '60'),
        ('flow_max_flow', 81, '30', '80'),
        ('flow_slope', 4, '0.1', '3.5'),
        ('flow_design_return', 71, '20', '70'),
    ],
)
async def test_flow_value_out_of_range_names_the_range(hass, ports, field, value, low, high):
    """H10: the raw English text of the form check was shown."""
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'flow')
    values = {key: value for key, value in shown(form).items() if value is not None}
    values['flow_advanced'] = {key: value for key, value in values['flow_advanced'].items() if value is not None}
    (values if field in values else values['flow_advanced'])[field] = value
    result = await hass.config_entries.options.async_configure(form['flow_id'], values)
    assert result['type'] is FlowResultType.FORM
    # The page shows no errors inside the folded part, only above the form: that text names the field.
    basic = field in ('flow_min_flow', 'flow_max_flow')
    assert result['errors'] == ({field: 'out_of_range'} if basic else {'base': f'{field}_range'})
    assert (result['description_placeholders']['low'], result['description_placeholders']['high']) == (low, high)
    assert entry.options == {}


# ---- Wi-Fi setup ----------------------------------------------------------

WIFI = {'ssid': 'Home', 'password': 'pw', 'bssid': '00:11:22:33:44:55', 'confirm': True}


async def test_second_wifi_dialog_joins_the_running_setup(hass, ports):
    """A53: the page was reloaded; sending goes on in the background."""
    entry = await running_entry(hass)
    release, started = asyncio.Event(), []

    async def native_setup(ssid, password, bssid, host):
        started.append(ssid)
        await release.wait()
        return {'result': 'esptouch_timeout'}

    entry.runtime_data.native_setup = native_setup
    options = hass.config_entries.options
    form = await open_options(hass, entry, 'native')
    first = await options.async_configure(form['flow_id'], WIFI)
    assert first['type'] is FlowResultType.SHOW_PROGRESS
    second = await open_options(hass, entry, 'native')
    assert second['type'] is FlowResultType.SHOW_PROGRESS  # no form that could only fail
    release.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert started == ['Home']
    done = await options.async_configure(second['flow_id'])
    assert done['errors'] == {'base': 'native_esptouch_timeout', 'password': 'retype_password'}
    # Over: the next try starts with a form again.
    again = await open_options(hass, entry, 'native')
    assert again['type'] is FlowResultType.FORM and not again['errors']


async def test_failed_wifi_setup_keeps_what_was_typed(hass, ports):
    """All reasons lead back to the form; only the password is asked again."""
    from custom_components.cosa_local.protocol_core.esptouch import MultipleAnswersError

    entry = await running_entry(hass)
    options = hass.config_entries.options
    form = await open_options(hass, entry, 'native')
    for outcome in (
        'esptouch_timeout',
        'configure_failed',
        'esptouch_ip_mismatch',
        'conflict',
        OSError(),
        MultipleAnswersError('two'),
    ):

        async def native_setup(*_args, outcome=outcome):
            await asyncio.sleep(0)
            if isinstance(outcome, Exception):
                raise outcome
            return {'result': outcome}

        entry.runtime_data.native_setup = native_setup
        progress = await options.async_configure(form['flow_id'], WIFI)
        await hass.async_block_till_done(wait_background_tasks=True)
        form = await options.async_configure(progress['flow_id'])
        name = {OSError: 'error', MultipleAnswersError: 'conflict'}.get(type(outcome), outcome)
        assert form['errors'] == {'base': f'native_{name}', 'password': 'retype_password'}
        assert shown(form) == {
            'ssid': 'Home',
            'password': '',
            'open_network': False,
            'bssid': '00:11:22:33:44:55',
            'confirm': False,
        }


@pytest.mark.parametrize(
    ('typed', 'error'),
    [
        ({'ssid': ''}, {'ssid': 'invalid_wifi'}),
        ({'ssid': 'ş' * 17}, {'ssid': 'invalid_wifi'}),
        ({'password': 'x' * 65}, {'password': 'invalid_wifi_password'}),
        ({'bssid': '00:11:22:33:44'}, {'bssid': 'invalid_bssid'}),
        ({'confirm': False}, {'base': 'wifi_mode_required'}),
    ],
)
async def test_wifi_form_names_the_wrong_field(hass, ports, typed, error):
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'native')
    result = await hass.config_entries.options.async_configure(form['flow_id'], {**WIFI, **typed})
    assert result['errors'] == {'password': 'retype_password', **error}


# ---- from the new entry to the connected device ---------------------------


@pytest.fixture
def quick_waiting(monkeypatch):
    import custom_components.cosa_local.config_flow as cf

    monkeypatch.setattr(cf, 'CONNECT_SECONDS', 0.3)
    monkeypatch.setattr(cf, 'PAIRING_WAIT_SECONDS', 0.3)
    pause = asyncio.sleep

    async def short(_seconds):
        await pause(0.02)

    monkeypatch.setattr(cf, 'asyncio', SimpleNamespace(sleep=short, Task=asyncio.Task))


async def finish_waiting(hass, progress):
    await asyncio.sleep(0.5)
    await hass.async_block_till_done()
    return await hass.config_entries.options.async_configure(progress['flow_id'])


async def test_setup_goes_on_with_connecting_the_device(hass, ports, monkeypatch):
    """F02: until now the user had to find this in another dialog."""
    import custom_components.cosa_local as integration

    async def setup(hass, entry):
        entry.runtime_data = SimpleNamespace(auto=object(), pairing_ip=None, diagnostics=dict)
        return True

    monkeypatch.setattr(integration, 'async_setup_entry', setup)
    result = await submit_setup(hass, 'fresh', host=HOST, device_ip='')
    kind, flow_id = result['next_flow']
    assert kind == 'options_flow'
    page = hass.config_entries.options.async_get(flow_id)
    assert page['step_id'] == 'connect'
    # The frontend opens a new dialog instead of the prepared one.
    entry_id = result['result'].entry_id
    page = await hass.config_entries.options.async_init(entry_id)
    assert page['step_id'] == 'connect'
    assert [flow['flow_id'] for flow in hass.config_entries.options.async_progress()] == [page['flow_id']]
    done = await hass.config_entries.options.async_configure(page['flow_id'], {'next_step_id': 'connect_later'})
    assert done['type'] is FlowResultType.ABORT and done['reason'] == 'connect_later'
    assert (await hass.config_entries.options.async_init(entry_id))['step_id'] == 'init_waiting'


async def test_connected_device_is_not_connected_again(hass, ports, monkeypatch):
    """Setup prepared "connect your Cosa", but the window was closed and the device connected by itself."""
    entry = await running_entry(hass)
    entry.runtime_data.status.update(connected=True, live_ready=True)
    options = hass.config_entries.options
    await options.async_init(entry.entry_id, context={'source': 'setup'})
    page = await options.async_init(entry.entry_id)
    assert page['step_id'] == 'init_ready'
    assert [flow['flow_id'] for flow in options.async_progress()] == [page['flow_id']]


async def test_entry_that_could_not_start_offers_no_connecting(hass, ports, monkeypatch):
    import custom_components.cosa_local as integration

    monkeypatch.setattr(integration, 'async_setup_entry', AsyncMock(return_value=False))
    result = await submit_setup(hass, 'fresh', host=HOST, device_ip='')
    assert result['type'] is FlowResultType.CREATE_ENTRY and 'next_flow' not in result


@pytest.mark.parametrize('connects', [True, False])
async def test_wifi_setup_ends_when_the_device_has_connected(hass, ports, quick_waiting, connects):
    """F02, H12"""
    entry = await running_entry(hass)
    options = hass.config_entries.options

    async def native_setup(*_args):
        await asyncio.sleep(0)
        entry.runtime_data.status['pairing_open'] = True
        return {'result': 'configured'}

    entry.runtime_data.native_setup = native_setup
    form = await open_options(hass, entry, 'native')
    progress = await options.async_configure(form['flow_id'], WIFI)
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()
    waiting = await options.async_configure(progress['flow_id'])
    assert waiting['progress_action'] == 'wait_device'
    if connects:
        entry.runtime_data.status.update(pairing_open=False, connected=True, live_ready=True)
    result = await finish_waiting(hass, waiting)
    if connects:
        assert result['type'] is FlowResultType.ABORT and result['reason'] == 'connected'
    else:
        assert result['type'] is FlowResultType.MENU and result['step_id'] == 'not_connected'


@pytest.mark.parametrize('connects', [True, False])
async def test_pairing_tells_when_the_device_has_connected(hass, ports, quick_waiting, connects):
    """H12: the dialog closed at once and nothing ever said whether it worked.

    The old connection may still be there while the window is open.
    """
    entry = await running_entry(hass)
    status = entry.runtime_data.status
    status.update(connected=True, live_ready=True)
    entry.runtime_data.open_pairing = lambda: status.update(pairing_open=True)
    form = await open_options(hass, entry, 'pair')
    waiting = await hass.config_entries.options.async_configure(form['flow_id'], {'confirm': True})
    assert waiting['progress_action'] == 'wait_pairing'
    if connects:
        status['pairing_open'] = False
    result = await finish_waiting(hass, waiting)
    assert result.get('reason') == ('connected' if connects else None)
    assert result.get('step_id') != ('not_connected' if connects else None)


@pytest.mark.parametrize(
    ('status', 'page', 'first'),
    [
        ({}, 'init_waiting', 'native'),
        ({'connected': True}, 'init_starting', 'outdoor'),
        ({'connected': True, 'live_ready': True}, 'init_ready', 'outdoor'),
    ],
)
async def test_first_page_of_configure_says_whether_the_device_is_connected(hass, ports, status, page, first):
    """H07"""
    entry = await running_entry(hass)
    entry.runtime_data.status.update(status)
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert (menu['step_id'], menu['menu_options'][0]) == (page, first)


# ---- BSSID ----------------------------------------------------------------


def test_usual_ways_to_write_a_bssid_are_accepted():
    """F03"""
    from custom_components.cosa_local.wifi_scan import clean_bssid

    for text in ('AA:BB:CC:DD:EE:0F', 'aa-bb-cc-dd-ee-0f', 'aabb.ccdd.ee0f', ' aabbccddee0f '):
        assert clean_bssid(text) == 'aa:bb:cc:dd:ee:0f'
    for text in ('', 'aa:bb:cc:dd:ee', 'aa:bb:cc:dd:ee:0g', 'aa:bb:cc:dd:ee:0f:11'):
        with pytest.raises(ValueError):
            clean_bssid(text)


def supervisor(monkeypatch, *points, error=None):
    """Home Assistant OS with a wired and a wireless adapter."""
    from aiohasupervisor.models import AccessPoint
    import homeassistant.components.hassio as hassio
    import homeassistant.helpers.hassio as helper

    async def info():
        return SimpleNamespace(
            interfaces=[
                SimpleNamespace(interface='end0', type='ethernet'),
                SimpleNamespace(interface='wlan0', type='wireless'),
            ]
        )

    async def access_points(interface):
        assert interface == 'wlan0'
        if error:
            raise error
        return [
            AccessPoint(mode='infrastructure', ssid=ssid, frequency=frequency, signal=signal, mac=mac)
            for ssid, frequency, signal, mac in points
        ]

    monkeypatch.setattr(helper, 'is_hassio', lambda hass: True)
    monkeypatch.setattr(
        hassio,
        'get_supervisor_client',
        lambda hass: SimpleNamespace(network=SimpleNamespace(info=info, access_points=access_points)),
    )


async def test_nearby_networks_are_offered_as_a_list(hass, ports, monkeypatch):
    """F03"""
    supervisor(
        monkeypatch,
        ('Neighbour', 2412, 30, '00:00:00:00:00:01'),
        ('Home', 2437, 80, 'AA:BB:CC:DD:EE:01'),
        ('Home', 5180, 90, 'AA:BB:CC:DD:EE:02'),
        ('', 2437, 99, '00:00:00:00:00:03'),
    )
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'native')
    choice = form['data_schema'].schema['bssid'].config
    assert choice['options'] == [
        {'value': 'aa:bb:cc:dd:ee:01', 'label': 'Home (aa:bb:cc:dd:ee:01)'},
        {'value': '00:00:00:00:00:01', 'label': 'Neighbour (00:00:00:00:00:01)'},
    ]
    assert choice['custom_value'] is True


async def test_failing_scan_leaves_the_text_field(hass, ports, monkeypatch):
    supervisor(monkeypatch, error=RuntimeError('no Wi-Fi'))
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'native')
    assert form['data_schema'].schema['bssid'] is str


# ---- other pages ----------------------------------------------------------


async def test_outdoor_page_shows_the_source_in_use(hass, ports):
    """H06: with one weather entity nothing has to be chosen."""
    entry = await running_entry(hass)
    form = await open_options(hass, entry, 'outdoor')
    assert form['description_placeholders'] == {'source': '–'}
    hass.states.async_set(
        'weather.home', 'sunny', {'friendly_name': 'Home', 'temperature': 4.25, 'temperature_unit': '°C'}
    )
    form = await open_options(hass, entry, 'outdoor')
    assert form['description_placeholders'] == {'source': 'Home (4 °C)'}
    hass.states.async_set('weather.second', 'sunny', {'temperature': 9})
    form = await open_options(hass, entry, 'outdoor')
    assert form['description_placeholders'] == {'source': '–'}


async def test_the_simulation_has_nothing_to_configure(hass):
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN, state=config_entries.ConfigEntryState.LOADED, data={'kind': 'simulation', 'storage': 'f' * 32}
    )
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(simulation=True, auto=None)
    assert (await hass.config_entries.options.async_init(entry.entry_id))['reason'] == 'simulation'


async def test_entry_of_a_version_before_1_0_says_what_to_do(hass, tmp_path):
    """Its start was approved by hand. It is not started, and it can still be deleted."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': 'f' * 32, 'profile': 'home'})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert entry.error_reason_translation_key == 'entry_too_old'
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.config_entries.async_entries(DOMAIN)


# ---- Repairs --------------------------------------------------------------


async def test_date_question_shows_a_readable_date(hass):
    """It showed "2026-12-24T19:05+03:00"."""
    from homeassistant.util import dt as dt_util
    from custom_components.cosa_local.repairs import async_create_fix_flow
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device'})
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(statistics_shadow=object(), shadow_offset=0)
    flow = await async_create_fix_flow(hass, 'statistics_clock_' + entry.entry_id, {'entry_id': entry.entry_id})
    flow.hass = hass
    shown_date = (await flow.async_step_init())['description_placeholders']['date']
    assert (
        abs((datetime.strptime(shown_date, '%Y-%m-%d %H:%M') - dt_util.now().replace(tzinfo=None)).total_seconds())
        < 120
    )


# ---- what rarely goes wrong -----------------------------------------------


def failing(error):
    def fail(*_args, **_kwargs):
        raise error

    return fail


async def test_address_check_that_does_not_work_is_named(hass, ports, monkeypatch):
    import custom_components.cosa_local.config_flow as cf

    entry = await running_entry(hass)
    monkeypatch.setattr(cf, 'check_ports', failing(OSError('no sockets')))
    for step, addresses in (('fresh', {'host': OTHER_HOST}), ('network_check', {'host': OTHER_HOST, 'device': COSA})):
        assert (await submit_setup(hass, step, **addresses))['errors'] == {'host': 'address_check_failed'}
    # A helper may still start: its own start tells when the port is taken.
    form = await open_options(hass, entry, 'services')
    result = await hass.config_entries.options.async_configure(
        form['flow_id'], {'device_ip': COSA, 'dns': True, 'clock': True}
    )
    assert result['type'] is FlowResultType.CREATE_ENTRY


async def test_every_dialog_names_the_wrong_address(hass, ports):
    wrong = 'cosa.home'
    result = await submit_setup(hass, 'network_check', host=wrong, device=wrong)
    assert result['errors'] == {'host': 'invalid_address', 'device': 'invalid_address'}
    result = await submit_setup(hass, 'fresh', host=wrong, device_ip=wrong)
    assert result['errors'] == {'host': 'invalid_address', 'device_ip': 'invalid_address'}
    form = await open_options(hass, await running_entry(hass), 'services')
    result = await hass.config_entries.options.async_configure(
        form['flow_id'], {'device_ip': wrong, 'dns': False, 'clock': False}
    )
    assert result['errors'] == {'device_ip': 'invalid_address'}


@pytest.mark.parametrize(
    ('mqtt', 'page'),
    [('available', 'network_ok'), ('own', 'network_own'), ('in_use', 'network_busy'), ('denied', 'network_failed')],
)
async def test_network_result_survives_a_reloaded_page(hass, ports, mqtt, page):
    ports['mqtt'] = mqtt
    result = await submit_setup(hass, 'network_check', host=OTHER_HOST)
    again = await hass.config_entries.flow.async_configure(result['flow_id'])
    assert again['step_id'] == result['step_id'] == page
    assert again['description_placeholders'] == result['description_placeholders']


async def test_address_field_is_empty_when_home_assistant_does_not_know_its_own(hass, ports, monkeypatch):
    from homeassistant.components import network

    monkeypatch.setattr(network, 'async_get_source_ip', AsyncMock(side_effect=OSError('no network')))
    form = await open_setup(hass, 'fresh')
    assert {str(key): key for key in form['data_schema'].schema}['host'].default() == ''


async def test_running_helpers_count_as_own_ports(hass, ports):
    entry = await running_entry(hass)
    entry.runtime_data.services = SimpleNamespace(status={'dns_running': True, 'clock_running': True})
    ports.update(dict.fromkeys(ports, 'in_use'))
    result = await submit_setup(hass, 'network_check', host=HOST)
    assert result['step_id'] == 'network_own'
    assert (result['description_placeholders']['dns'], result['description_placeholders']['clock']) == ('✓', '✓')


async def test_another_entry_with_damaged_files_does_not_stop_a_new_one(hass, ports):
    entry = await running_entry(hass)
    await hass.async_add_executor_job((entry.runtime_data.device_store.directory / 'device.json').unlink)
    await add_entry(hass, OTHER_HOST, '192.168.1.51')


async def test_new_address_of_home_assistant_cannot_be_saved(hass, ports, monkeypatch):
    from custom_components.cosa_local.device_store import DeviceStore, StoreError

    entry = await running_entry(hass)
    store = entry.runtime_data.device_store
    profile = await hass.async_add_executor_job(store.load)
    profile['services']['dns'] = True
    await hass.async_add_executor_job(store.save, profile)
    ports['dns_udp'] = 'in_use'
    flows = hass.config_entries.flow
    again = {'source': config_entries.SOURCE_RECONFIGURE, 'entry_id': entry.entry_id}
    form = await flows.async_init(DOMAIN, context=again)
    form = await flows.async_configure(form['flow_id'], {'host': OTHER_HOST})
    assert form['errors'] == {'host': 'port_busy'}  # the DNS helper would not start there
    ports['dns_udp'] = 'available'
    with monkeypatch.context() as patch:
        patch.setattr(DeviceStore, 'change_host', failing(StoreError('disk full')))
        result = await flows.async_configure(form['flow_id'], {'host': OTHER_HOST})
        assert result['type'] is FlowResultType.ABORT and result['reason'] == 'reconfigure_failed'
    assert (await hass.async_add_executor_job(store.load))['host'] == HOST
    with monkeypatch.context() as patch:
        patch.setattr(DeviceStore, 'load', failing(StoreError('device profile corrupt')))
        assert (await flows.async_init(DOMAIN, context=again))['reason'] == 'reconfigure_failed'


@pytest.mark.parametrize('step', ['pair', 'native', 'services'])
async def test_entry_that_stops_while_configure_is_open(hass, ports, step):
    entry = await running_entry(hass)
    options = hass.config_entries.options
    menu = await options.async_init(entry.entry_id)
    assert await hass.config_entries.async_unload(entry.entry_id)
    result = await options.async_configure(menu['flow_id'], {'next_step_id': step})
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'entry_unavailable'
    assert (await options.async_init(entry.entry_id))['reason'] == 'entry_unavailable'


async def test_entry_that_stops_while_the_wifi_is_sent(hass, ports):
    entry = await running_entry(hass)
    release = asyncio.Event()

    async def native_setup(*_args):
        await release.wait()
        return {'result': 'configured'}

    entry.runtime_data.native_setup = native_setup
    options = hass.config_entries.options
    form = await open_options(hass, entry, 'native')
    progress = await options.async_configure(form['flow_id'], WIFI)
    assert await hass.config_entries.async_unload(entry.entry_id)
    release.set()
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await options.async_configure(progress['flow_id'])
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'entry_unavailable'


@pytest.mark.parametrize(
    ('step', 'broken', 'values'),
    [
        ('native', 'load', WIFI),
        ('services', 'load', None),
        ('services', 'save', {'device_ip': COSA, 'dns': False, 'clock': False}),
    ],
)
async def test_damaged_files_end_the_dialog_with_the_reason(hass, ports, monkeypatch, step, broken, values):
    from custom_components.cosa_local.device_store import StoreError

    entry = await running_entry(hass)
    store = entry.runtime_data.device_store
    if values is not None:
        result = await open_options(hass, entry, step)
        monkeypatch.setattr(store, broken, failing(StoreError('damaged')))
        result = await hass.config_entries.options.async_configure(result['flow_id'], values)
    else:
        monkeypatch.setattr(store, broken, failing(StoreError('damaged')))
        result = await open_options(hass, entry, step)
    assert result['type'] is FlowResultType.ABORT and result['reason'] == 'storage_error'
