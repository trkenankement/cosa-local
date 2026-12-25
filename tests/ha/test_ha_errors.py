"""Error mapping of the climate entity, sensors and panel WebSocket commands.

Simulation entry only (no sockets). Runs in CI ("ha" job); skips without
homeassistant.
"""

from dataclasses import replace
from types import SimpleNamespace

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from homeassistant.helpers.translation import async_get_translations  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402

DOMAIN = 'cosa_local'
REVISION = '0' * 64


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def simulation(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    assert result['type'] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    assert result['type'] is FlowResultType.CREATE_ENTRY, result
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is config_entries.ConfigEntryState.LOADED
    yield entry
    # Removal unloads the entry and deletes its private storage directory.
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


def entity_id(hass, domain, entry, key):
    found = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f'{entry.entry_id}_{key}')
    assert found is not None, key
    return found


async def test_simulation_is_named_in_the_language_of_home_assistant(hass):
    from homeassistant.helpers import device_registry as dr

    hass.config.language = 'tr'
    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    await hass.async_block_till_done()
    entry = result['result']
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.name == 'Cosa Local (Simülasyon)'
    assert not any('Simulation' in text or 'Synthetic' in text for text in (device.manufacturer, device.model))
    assert entity_id(hass, 'climate', entry, 'climate') == 'climate.cosa_local_simulasyon'
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def test_heating_sensor_reads_on_and_off(hass, simulation):
    """The "heat" device class made the frontend say "Hot" and "Normal"."""
    heating = hass.states.get(entity_id(hass, 'binary_sensor', simulation, 'heating'))
    assert heating.state in ('on', 'off')
    assert 'device_class' not in heating.attributes


async def test_ventilation_is_a_visible_preset_only_while_it_runs(hass, simulation):
    climate = entity_id(hass, 'climate', simulation, 'climate')
    normal = ['home', 'sleep', 'away', 'custom', 'schedule']
    assert hass.states.get(climate).attributes['preset_modes'] == normal
    for key, preset, modes in (
        ('ventilation_start', 'ventilation', [*normal, 'ventilation']),
        ('ventilation_stop', 'schedule', normal),
    ):
        await hass.services.async_call(
            'button', 'press', {'entity_id': entity_id(hass, 'button', simulation, key)}, blocking=True
        )
        await hass.async_block_till_done()
        attributes = hass.states.get(climate).attributes
        assert (attributes['preset_mode'], attributes['preset_modes']) == (preset, modes)


async def test_whole_panel_can_be_tried_without_a_device(hass, hass_ws_client, simulation):
    """F01: statistics, boiler card and program had nothing to show in a simulation."""
    client = await hass_ws_client(hass)

    async def ask(number, kind, **fields):
        await client.send_json({'id': number, 'type': f'cosa_local/{kind}', 'entry_id': simulation.entry_id, **fields})
        answer = await client.receive_json()
        assert answer['success'], answer
        return answer['result']

    view = await ask(1, 'program/get')
    assert view['control']['temperature'] and len({code for row in view['rows'] for code in row}) == 3
    assert view['flow']['manual'] and view['boiler_entity'] and view['mode_entity']
    advice = hass.states.get(entity_id(hass, 'sensor', simulation, 'flow_temperature'))
    assert float(advice.state) == view['flow']['recommended']
    assert advice.attributes['calculated'] == view['flow']['flow']
    assert (view['flow']['boiler_now'], view['flow']['next_write_at']) == (None, None)
    month = await ask(2, 'statistics', days=30, tolerance=0.5)
    assert month['simulation'] and month['heat'] > 0
    assert month['efficiency']['available'] and month['hours_stored'] > 1400

    await hass.services.async_call(
        'number', 'set_value', {'entity_id': view['boiler_entity'], 'value': 65}, blocking=True
    )
    await hass.services.async_call(
        'select', 'select_option', {'entity_id': view['mode_entity'], 'option': 'fixed'}, blocking=True
    )
    flow = (await ask(3, 'program/get'))['flow']
    assert (flow['boiler_set'], flow['boiler_mode']) == (65, 'fixed')
    assert (await ask(4, 'statistics', days=30, tolerance=0.5))['efficiency']['flow']['saving'] > 0
    # Whichever hour it is, the day before is complete; today's part of it may still be too short.
    assert (await ask(5, 'statistics', days=1, tolerance=0.5))['comparison']['heat'] > 0
    assert (await ask(6, 'statistics/clear', confirm=True))['cleared']
    assert (await ask(7, 'statistics', days=7, tolerance=0.5))['hours_stored'] == 0


async def test_climate_errors_use_translated_messages(hass, simulation, monkeypatch):
    runtime = simulation.runtime_data
    climate = entity_id(hass, 'climate', simulation, 'climate')
    assert hass.states.get(climate).state == 'heat'

    async def refused(*args, **kwargs):
        raise ValueError('synthetic refusal')

    monkeypatch.setattr(runtime, 'execute', refused)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            'climate', 'set_preset_mode', {'entity_id': climate, 'preset_mode': 'sleep'}, blocking=True
        )
    assert err.value.translation_domain == DOMAIN
    assert err.value.translation_key == 'not_confirmed'
    assert 'synthetic' not in str(err.value)

    # An unconfirmed write blocks every native control with the review message.
    monkeypatch.setattr(runtime.controller, 'pending', True)
    assert not runtime.controller.writable
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            'climate', 'set_preset_mode', {'entity_id': climate, 'preset_mode': 'away'}, blocking=True
        )
    assert err.value.translation_key == 'review_required'


async def test_each_reason_has_its_own_message_and_log_line(hass, simulation, monkeypatch, caplog):
    from custom_components.cosa_local.protocol_core.runtime import StaleState, UncertainWrite, Unavailable

    caplog.set_level('DEBUG', logger='custom_components.cosa_local')
    climate = entity_id(hass, 'climate', simulation, 'climate')
    for error, key in (
        (StaleState('fixed text'), 'state_changed'),
        (Unavailable('fixed text'), 'device_unavailable'),
        (UncertainWrite('fixed text'), 'write_unconfirmed'),
        (OSError('/config/private'), 'not_confirmed'),
    ):
        caplog.clear()

        async def refused(*args, **kwargs):
            raise error

        monkeypatch.setattr(simulation.runtime_data, 'execute', refused)
        with pytest.raises(HomeAssistantError) as err:
            await hass.services.async_call(
                'climate', 'set_preset_mode', {'entity_id': climate, 'preset_mode': 'sleep'}, blocking=True
            )
        assert err.value.translation_key == key
        assert type(error).__name__ in caplog.text
        assert ('fixed text' in caplog.text) == (key != 'not_confirmed')
        assert '/config/private' not in caplog.text


async def test_requests_that_cannot_be_meant_are_explained(hass, simulation, monkeypatch):
    """E12: these were fixed English sentences in every language."""
    from custom_components.cosa_local.climate import CosaClimate
    from custom_components.cosa_local.select import DurationSelect

    climate, duration = CosaClimate(simulation), DurationSelect(simulation)
    english = await async_get_translations(hass, 'en', 'exceptions', [DOMAIN])
    turkish = await async_get_translations(hass, 'tr', 'exceptions', [DOMAIN])
    for request, key in (
        (climate.async_set_hvac_mode('off'), 'heating_only'),
        (climate.async_set_temperature(hvac_mode='cool'), 'target_needed'),
        (climate.async_set_preset_mode('party'), 'unknown_choice'),
        (duration.async_select_option('7'), 'unknown_choice'),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await request
        assert err.value.translation_key == key
        name = f'component.{DOMAIN}.exceptions.{key}.message'
        assert english[name] != turkish[name]


async def test_sensor_rejects_values_outside_its_options(hass, simulation):
    runtime = simulation.runtime_data
    temperature = entity_id(hass, 'sensor', simulation, 'temperature')
    power = entity_id(hass, 'sensor', simulation, 'powerSource')
    assert 15 < float(hass.states.get(temperature).state) < 24
    assert hass.states.get(power).state == 'battery'
    runtime.controller.live.sensors['powerSource'] = 'synthetic-unknown'
    runtime.refresh()
    await hass.async_block_till_done()
    assert hass.states.get(power).state == 'unavailable'


async def test_panel_websocket_error_codes(hass, hass_ws_client, simulation, monkeypatch):
    import custom_components.cosa_local.panel as panel

    client = await hass_ws_client(hass)
    entry_id = simulation.entry_id

    async def call(msg_id, **payload):
        await client.send_json({'id': msg_id, **payload})
        return await client.receive_json()

    msg = await call(1, type='cosa_local/program/get', entry_id='missing')
    assert not msg['success'] and msg['error']['code'] == 'not_found'

    msg = await call(2, type='cosa_local/program/get', entry_id=entry_id)
    assert msg['success'] and msg['result']['available'] and msg['result']['simulation']

    draft = {'type': 'cosa_local/program/draft', 'entry_id': entry_id, 'revision': REVISION, 'rows': ['3' * 96] * 7}
    msg = await call(3, **draft)
    assert not msg['success'] and msg['error']['code'] == 'stale'

    async def type_error(*args, **kwargs):
        raise TypeError('synthetic')

    monkeypatch.setattr(panel, 'apply_draft', type_error)
    msg = await call(4, **draft)
    assert not msg['success'] and msg['error']['code'] == 'cosa_unavailable'
    assert 'synthetic' not in msg['error']['message']

    msg = await call(
        5, type='cosa_local/control', entry_id=entry_id, revision=REVISION, operation='manual', profile='sleep'
    )
    assert not msg['success'] and msg['error']['code'] == 'stale'

    msg = await call(6, type='cosa_local/control', entry_id=entry_id, revision=REVISION, operation='bogus')
    assert not msg['success'] and msg['error']['code'] == 'invalid_format'

    msg = await call(7, type='cosa_local/statistics', entry_id=entry_id, days=7, tolerance=0.5)
    assert msg['success'] and msg['result']['available'] and msg['result']['simulation']

    revision = (await call(8, type='cosa_local/program/get', entry_id=entry_id))['result']['revision']

    async def lost(session, topic, payload):
        simulation.runtime_data.controller.prepare_wire_send(session, topic, payload)

    monkeypatch.setattr(simulation.runtime_data.controller, 'timeout', 0.05)
    monkeypatch.setattr(simulation.runtime_data.backend, 'publish', lost)
    control = {'type': 'cosa_local/control', 'entry_id': entry_id, 'revision': revision}
    msg = await call(9, **control, operation='manual', profile='sleep')
    assert not msg['success'] and msg['error']['code'] == 'unconfirmed'
    msg = await call(10, **control, operation='manual', profile='away')  # still locked
    assert not msg['success'] and msg['error']['code'] == 'cosa_unavailable'


async def test_resync_only_while_a_write_is_unconfirmed(hass, hass_ws_client, hass_admin_user, simulation):
    client = await hass_ws_client(hass)
    controller = simulation.runtime_data.controller

    async def resync(msg_id, entry_id):
        await client.send_json({'id': msg_id, 'type': 'cosa_local/resync', 'entry_id': entry_id})
        return await client.receive_json()

    assert (await resync(1, 'missing'))['error']['code'] == 'not_found'
    assert (await resync(2, simulation.entry_id))['error']['code'] == 'not_needed'
    controller.pending = True
    session = controller.session
    msg = await resync(3, simulation.entry_id)
    assert msg['success'] and msg['result'] == {'result': 'reconnecting'}
    assert controller.session != session and controller.writable
    controller.pending = True
    hass_admin_user.groups = []
    assert (await resync(4, simulation.entry_id))['error']['code'] == 'unauthorized'
    assert controller.pending
    controller.pending = False


async def test_every_panel_command_is_for_administrators(hass, hass_ws_client, hass_admin_user, simulation):
    client = await hass_ws_client(hass)
    entry = {'entry_id': simulation.entry_id}
    commands = {
        'cosa_local/entries': {},
        'cosa_local/program/get': entry,
        'cosa_local/control': {**entry, 'revision': REVISION, 'operation': 'manual', 'profile': 'sleep'},
        'cosa_local/program/draft': {**entry, 'revision': REVISION, 'rows': ['3' * 96] * 7},
        'cosa_local/resync': entry,
        'cosa_local/templates/list': entry,
        'cosa_local/templates/save': {**entry, 'name': 'x', 'rows': ['3' * 96] * 7},
        'cosa_local/templates/delete': {**entry, 'template_id': 'x'},
        'cosa_local/statistics': {**entry, 'days': 7, 'tolerance': 0.5},
        'cosa_local/statistics/clear': {**entry, 'confirm': True},
        'cosa_local/home_report': entry,
        'cosa_local/card': {'entity_id': 'climate.any'},
    }
    registered = {name for name in hass.data['websocket_api'] if name.startswith('cosa_local/')}
    assert registered == commands.keys()  # a new command must be added here
    hass_admin_user.groups = []
    for number, (command, fields) in enumerate(commands.items(), 1):
        await client.send_json({'id': number, 'type': command, **fields})
        msg = await client.receive_json()
        assert not msg['success'] and msg['error']['code'] == 'unauthorized', command


async def test_panel_entries_carry_the_entry_title(hass, hass_ws_client, simulation):
    client = await hass_ws_client(hass)
    hass.config_entries.async_update_entry(simulation, title='Salon')
    await client.send_json({'id': 1, 'type': 'cosa_local/entries'})
    msg = await client.receive_json()
    assert msg['success']
    (entry,) = msg['result']
    assert (entry['entry_id'], entry['simulation'], entry['title']) == (simulation.entry_id, True, 'Salon')
    assert (entry['state'], entry['disabled'], entry['reason']) == ('loaded', False, None)


async def test_history_ranges_and_explicit_clear(hass, hass_ws_client, simulation):
    from custom_components.cosa_local import statistics_ha

    client = await hass_ws_client(hass)
    key = simulation.entry_id
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: None)
    await statistics_ha.attach(hass, simulation, runtime)
    runtime.statistics.hours[0] = [0.0] * 23
    entries = hass.data[DOMAIN]['entries']
    original = entries[key]
    entries[key] = runtime
    try:

        async def request(idx, kind='statistics', **data):
            await client.send_json({'id': idx, 'entry_id': key, 'type': f'cosa_local/{kind}', **data})
            return await client.receive_json()

        year = await request(1, days='year', tolerance=0.5)
        assert year['success'] and year['result']['comparison']['heat'] is None
        assert year['result']['comparison']['same_part'] is None
        invalid = await request(2, days='custom', tolerance=0.5, start='2026-01-02', end='2026-01-01')
        assert not invalid['success']
        refused = await request(3, 'statistics/clear', confirm=False)
        assert not refused['success'] and runtime.statistics.hours
        cleared = await request(4, 'statistics/clear', confirm=True)
        assert cleared['success'] and not runtime.statistics.hours
        for number, removed in enumerate(('month', 'previous'), 5):  # the panel does not offer them
            assert (await request(number, days=removed, tolerance=0.5))['error']['code'] == 'invalid_format'
    finally:
        entries[key] = original


async def test_cleared_history_is_not_returned_by_inflight_read(hass, hass_ws_client, simulation, monkeypatch):
    import asyncio
    import threading
    from custom_components.cosa_local import panel, statistics_ha

    client = await hass_ws_client(hass)
    key = simulation.entry_id
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: None)
    await statistics_ha.attach(hass, simulation, runtime)
    entries = hass.data[DOMAIN]['entries']
    original = entries[key]
    started, release = asyncio.Event(), threading.Event()

    def pending_size(*_):
        hass.loop.call_soon_threadsafe(started.set)
        release.wait(5)
        return 32

    monkeypatch.setattr(panel.statistics_archive, 'size', pending_size)
    entries[key] = runtime
    try:
        await client.send_json({'id': 1, 'entry_id': key, 'type': 'cosa_local/statistics', 'days': 7, 'tolerance': 0.5})
        await asyncio.wait_for(started.wait(), 3)
        await statistics_ha.clear(runtime)
        release.set()
        result = await client.receive_json()
        assert not result['success'] and result['error']['code'] == 'history_changed'
    finally:
        release.set()
        entries[key] = original


async def test_unknown_entry_is_answered_by_every_command(hass, hass_ws_client, simulation):
    client = await hass_ws_client(hass)
    commands = {
        'program/get': {},
        'control': {'revision': REVISION, 'operation': 'manual', 'profile': 'sleep'},
        'program/draft': {'revision': REVISION, 'rows': ['3' * 96] * 7},
        'resync': {},
        'templates/list': {},
        'templates/save': {'name': 'x', 'rows': ['3' * 96] * 7},
        'templates/delete': {'template_id': 'x'},
        'statistics/clear': {'confirm': True},
    }
    for number, (command, fields) in enumerate(commands.items(), 1):
        await client.send_json({'id': number, 'type': f'cosa_local/{command}', 'entry_id': 'missing', **fields})
        msg = await client.receive_json()
        assert not msg['success'] and msg['error']['code'] == 'not_found', command
    await client.send_json(
        {'id': 9, 'type': 'cosa_local/statistics', 'entry_id': 'missing', 'days': 7, 'tolerance': 0.5}
    )
    assert (await client.receive_json())['result'] == {'available': False, 'simulation': False}


async def test_failures_behind_a_command_have_their_own_codes(hass, hass_ws_client, simulation, monkeypatch, caplog):
    from custom_components.cosa_local import efficiency, statistics_ha
    from custom_components.cosa_local.protocol_core.runtime import Unavailable

    client = await hass_ws_client(hass)

    def failing(error):
        async def fail(*args, **kwargs):
            raise error

        return fail

    async def call(number, command, **fields):
        await client.send_json(
            {'id': number, 'type': f'cosa_local/{command}', 'entry_id': simulation.entry_id, **fields}
        )
        return await client.receive_json()

    def broken(*args, **kwargs):
        raise ZeroDivisionError

    monkeypatch.setattr(efficiency, 'for_boiler', broken)
    shown = await call(1, 'statistics', days=7, tolerance=0.5)
    assert shown['success'] and shown['result']['heat'] is not None  # the rest is still shown
    assert shown['result']['efficiency'] == {'available': False, 'reason': 'error'}
    assert 'savings estimate failed (ZeroDivisionError)' in caplog.text

    monkeypatch.setattr(statistics_ha, 'clear', failing(OSError('disk full')))
    assert (await call(2, 'statistics/clear', confirm=True))['error']['code'] == 'clear_failed'

    runtime = hass.data[DOMAIN]['entries'][simulation.entry_id]
    monkeypatch.setattr(runtime, 'resync', failing(Unavailable('synthetic')))
    assert (await call(3, 'resync'))['error']['code'] == 'cosa_unavailable'


async def test_settings_entities_reach_the_device(hass, simulation):
    async def call(domain, service, key, **data):
        target = entity_id(hass, domain, simulation, key)
        await hass.services.async_call(domain, service, {'entity_id': target, **data}, blocking=True)
        await hass.async_block_till_done()
        return hass.states.get(target).state

    assert await call('switch', 'turn_off', 'window_detection') == 'off'
    assert await call('switch', 'turn_on', 'window_detection') == 'on'
    assert float(await call('number', 'set_value', 'profile_sleep', value=17.5)) == 17.5
    assert float(await call('number', 'set_value', 'boiler_flow_setpoint', value=60)) == 60
    assert await call('select', 'select_option', 'boiler_mode', option='fixed') == 'fixed'


async def test_choosing_ventilation_again_while_it_runs_does_nothing(hass, simulation):
    climate = entity_id(hass, 'climate', simulation, 'climate')
    await hass.services.async_call(
        'button', 'press', {'entity_id': entity_id(hass, 'button', simulation, 'ventilation_start')}, blocking=True
    )
    await hass.async_block_till_done()
    before = hass.states.get(climate)
    await hass.services.async_call(
        'climate', 'set_preset_mode', {'entity_id': climate, 'preset_mode': 'ventilation'}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(climate).attributes == before.attributes


@pytest.fixture
def like_a_device(simulation, monkeypatch):
    """The simulation treated as a real entry that a person approves at each start."""
    runtime = simulation.runtime_data
    with monkeypatch.context() as patch:
        patch.setattr(runtime, 'kind', 'device')
        patch.setattr(runtime, 'diagnostics', lambda: {})
        patch.setattr(runtime, 'diagnostic_details', lambda: {})
        yield runtime


async def flow_status(client, number, entry):
    await client.send_json({'id': number, 'type': 'cosa_local/program/get', 'entry_id': entry.entry_id})
    view = (await client.receive_json())['result']
    assert ('flow' in view) is (view['flow_status'] == 'ready')
    return view['flow_status']


async def test_boiler_advice_of_the_simulation_needs_no_weather_entity(hass, hass_ws_client, simulation):
    client = await hass_ws_client(hass)
    assert await flow_status(client, 1, simulation) == 'ready'
    simulation.runtime_data.flow_report = None
    assert await flow_status(client, 2, simulation) == 'waiting'


async def test_the_panel_is_told_why_there_is_no_boiler_advice(
    hass, hass_ws_client, simulation, like_a_device, monkeypatch
):
    from homeassistant.core import CoreState

    client = await hass_ws_client(hass)
    like_a_device.flow_report = None
    assert await flow_status(client, 1, simulation) == 'no_outdoor'
    with monkeypatch.context() as starting:
        starting.setattr(hass, 'state', CoreState.starting)  # the weather may still be loading
        assert await flow_status(client, 2, simulation) == 'waiting'
    hass.states.async_set('weather.home', 'cloudy', {'temperature': 4, 'temperature_unit': '°C'})
    assert await flow_status(client, 3, simulation) == 'waiting'  # used by the next calculation
    hass.states.async_set('weather.home', 'unavailable')
    assert await flow_status(client, 4, simulation) == 'no_outdoor'
    like_a_device.flow_report = {'flow': 50, 'stale': True}  # the last advice, shown during a short gap
    assert await flow_status(client, 5, simulation) == 'ready'


async def test_history_of_the_simulation_can_be_cleared(hass, hass_ws_client, simulation):
    from custom_components.cosa_local import statistics_ha

    client = await hass_ws_client(hass)
    runtime = simulation.runtime_data

    async def clear(number):
        await client.send_json(
            {'id': number, 'type': 'cosa_local/statistics/clear', 'entry_id': simulation.entry_id, 'confirm': True}
        )
        return await client.receive_json()

    assert runtime.statistics.hours
    for number in (1, 2):
        assert (await clear(number))['success'] and not runtime.statistics.hours
    statistics_ha.tick(runtime)  # and it goes on recording
    assert runtime.statistics.last is not None
    # No history at all, for instance because it could not be read: refused, not a fault.
    runtime.statistics = runtime.statistics_store = None
    msg = await clear(3)
    assert not msg['success'] and msg['error']['code'] == 'not_found'


async def test_a_clock_change_does_not_stop_the_simulation(hass, simulation, monkeypatch, caplog):
    """The made-up history has no saved file to protect, so there is nothing to ask about the clock."""
    from time import monotonic, time
    from homeassistant.helpers import issue_registry as ir
    from custom_components.cosa_local import statistics_ha

    runtime = simulation.runtime_data
    statistics_ha.tick(runtime)
    for days in (3, -3):  # the computer slept, or its clock was corrected
        monkeypatch.setattr(statistics_ha, 'time', lambda moved=days * 86400: time() + moved)
        monkeypatch.setattr(statistics_ha, 'monotonic', monotonic)
        for _ in range(3):
            statistics_ha.tick(runtime)
    assert 'observation skipped' not in caplog.text
    assert not [issue for _, issue in ir.async_get(hass).issues if issue.startswith('statistics_clock')]


# ---- a refused call says why ------------------------------------------------

VENTILATION = {'mode': 'ventilation', 'rollback': {'mode': 'manual', 'option': 'home'}}
CALLS = [
    ('climate', 'climate', 'set_preset_mode', {'preset_mode': 'sleep'}),
    ('climate', 'climate', 'set_temperature', {'temperature': 20.5}),
    ('number', 'profile_away', 'set_value', {'value': 15.5}),
    ('select', 'duration', 'select_option', {'option': '60'}),
    ('switch', 'window_detection', 'turn_off', {}),
]


@pytest.fixture
def state(simulation, monkeypatch):
    """Makes the thermostat report this state."""
    controller = simulation.runtime_data.controller

    def change(**fields):
        snap = replace(controller.live.snapshot(), **fields)
        monkeypatch.setattr(controller, 'snapshot', lambda: snap)
        simulation.runtime_data.refresh()

    return change


async def refusals(hass, simulation, calls=CALLS):
    for domain, key, service, data in calls:
        entity = {'entity_id': entity_id(hass, domain, simulation, key)}
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(domain, service, {**entity, **data}, blocking=True)
        yield err.value.translation_key


@pytest.mark.parametrize(
    'fields, reason',
    [
        (VENTILATION, 'ventilation_running'),
        ({'open_window_state': True}, 'window_open'),
        ({**VENTILATION, 'open_window_state': True}, 'window_open'),  # opened by hand: it is the cause
    ],
)
async def test_the_reason_is_ventilation_or_an_open_window(hass, simulation, state, fields, reason):
    state(**fields)
    assert [key async for key in refusals(hass, simulation)] == [reason] * len(CALLS)
    texts = [await async_get_translations(hass, language, 'exceptions', [DOMAIN]) for language in ('en', 'tr')]
    english, turkish = (text[f'component.{DOMAIN}.exceptions.{reason}.message'] for text in texts)
    assert english != turkish


async def test_a_thermostat_without_a_profile_needs_a_preset_first(hass, simulation, state):
    state(mode='station')
    assert [key async for key in refusals(hass, simulation, CALLS[1:])] == ['preset_needed'] * 4


async def test_nothing_sent_is_a_refusal_and_not_a_fault(hass, simulation, monkeypatch):
    """Home Assistant treats a ServiceValidationError as an answer to the caller."""
    from custom_components.cosa_local.protocol_core.runtime import StaleState, UncertainWrite, Unavailable

    for error, refusal in ((StaleState('x'), True), (Unavailable('x'), True), (UncertainWrite('x'), False)):

        async def fails(*args, error=error, **kwargs):
            raise error

        monkeypatch.setattr(simulation.runtime_data, 'execute', fails)
        with pytest.raises(Exception) as err:
            await hass.services.async_call(
                'climate',
                'set_preset_mode',
                {'entity_id': entity_id(hass, 'climate', simulation, 'climate'), 'preset_mode': 'sleep'},
                blocking=True,
            )
        assert isinstance(err.value, ServiceValidationError) is refusal


async def test_panel_knows_that_repairs_waits_for_an_answer(hass, hass_ws_client, simulation):
    """Recording stood still and the panel did not say that a question was open."""
    client = await hass_ws_client(hass)
    for number, asked in enumerate((False, True), 1):
        simulation.runtime_data.statistics_clock_issue = asked
        request = {'id': number, 'type': 'cosa_local/statistics', 'entry_id': simulation.entry_id}
        await client.send_json({**request, 'days': 7, 'tolerance': 0.5})
        assert (await client.receive_json())['result']['clock_question'] is asked
    simulation.runtime_data.statistics_clock_issue = False


async def test_a_lost_answer_does_not_change_what_the_thermostat_can_do(hass, simulation, state, monkeypatch):
    """Each unconfirmed setting or open window changed the features of the entity in the
    registry; Home Assistant warned that it "is updating its capabilities too often"."""
    registry = er.async_get(hass)
    climate = entity_id(hass, 'climate', simulation, 'climate')
    before = registry.async_get(climate)
    runtime = simulation.runtime_data
    monkeypatch.setattr(runtime.controller, 'pending', True)
    assert not runtime.controller.writable
    runtime.refresh()
    state(open_window_state=True)
    await hass.async_block_till_done()
    after = registry.async_get(climate)
    assert (after.supported_features, after.capabilities) == (before.supported_features, before.capabilities)


async def test_diagnostic_words_are_plain(hass):
    """The entity said "boot"; the raw value stays the state, for automations."""
    for language, own_clock, name in (
        ('tr', 'Kendi saati', 'Son ayar doğrulanmadı'),
        ('en', 'Its own clock', 'Last setting not confirmed'),
    ):
        texts = await async_get_translations(hass, language, 'entity', [DOMAIN])
        prefix = f'component.{DOMAIN}.entity'
        assert texts[f'{prefix}.sensor.time_source.state.boot'] == own_clock
        assert texts[f'{prefix}.binary_sensor.pending.name'] == name


async def test_card_without_a_device_or_statistics(hass, simulation):
    from custom_components.cosa_local import card

    runtime = simulation.runtime_data
    zone = dt_util.get_default_time_zone()
    assert card.view(runtime, zone)['heat_today'] is not None
    statistics, runtime.statistics = runtime.statistics, None
    try:
        assert card.view(runtime, zone)['heat_today'] is None
    finally:
        runtime.statistics = statistics
    assert card.view(SimpleNamespace(snapshot=lambda: None), zone) == {'available': False}


async def test_boiler_choice_keeps_working_after_a_rename(hass, simulation):
    """Its id is changed in Home Assistant while it runs; an unknown choice is refused."""
    old = entity_id(hass, 'select', simulation, 'boiler_mode')
    er.async_get(hass).async_update_entity(old, new_entity_id='select.kombi')
    await hass.async_block_till_done()
    options = hass.states.get('select.kombi').attributes['options']
    for option in options:
        await hass.services.async_call(
            'select', 'select_option', {'entity_id': 'select.kombi', 'option': option}, blocking=True
        )
        assert hass.states.get('select.kombi').state == option
    with pytest.raises(ServiceValidationError):
        await hass.data['select'].get_entity('select.kombi').async_select_option('later')
