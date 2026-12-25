"""What Home Assistant does with Cosa Local when something around it fails: starting, stopping, removing, repairing."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.const import EVENT_HOMEASSISTANT_STOP  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from homeassistant.helpers.storage import Store  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402
from pytest_homeassistant_custom_component.common import (  # noqa: E402
    MockConfigEntry,
    async_fire_time_changed,
)

import custom_components.cosa_local as integration  # noqa: E402
from custom_components.cosa_local import flow_options, home_report, panel, repairs, statistics_ha  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402
from tests.ha import test_ha_errors  # noqa: E402
from tests.ha.test_ha_errors import entity_id  # noqa: E402

DOMAIN = 'cosa_local'
LOADED = config_entries.ConfigEntryState.LOADED

simulation = test_ha_errors.simulation


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


# ---- starting -------------------------------------------------------------


async def test_failed_start_leaves_nothing_running(hass, simulation, monkeypatch):
    """The listeners are open already when the entities are added: the next try needs them free."""
    first = simulation.runtime_data
    created = []
    attach = integration._attach_helpers

    async def remember(hass, entry, runtime):
        created.append(runtime)
        await attach(hass, entry, runtime)

    monkeypatch.setattr(integration, '_attach_helpers', remember)
    monkeypatch.setattr(integration, '_close_at_shutdown', lambda *_: 1 / 0)
    assert not await hass.config_entries.async_reload(simulation.entry_id)
    (runtime,) = created
    assert first.closed and runtime.closed and runtime.remove_tick is None
    assert simulation.entry_id not in hass.data[DOMAIN]['entries']
    assert hass.states.get(entity_id(hass, 'climate', simulation, 'climate')).state == 'unavailable'
    monkeypatch.undo()
    assert await hass.config_entries.async_reload(simulation.entry_id) and simulation.state is LOADED


async def test_entities_that_do_not_unload_keep_the_entry_running(hass, simulation, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(hass.config_entries, 'async_unload_platforms', AsyncMock(return_value=False))
        assert not await integration.async_unload_entry(hass, simulation)
    assert not simulation.runtime_data.closed


async def test_boiler_value_is_there_after_a_restart(hass, simulation):
    boiler = entity_id(hass, 'number', simulation, 'boiler_flow_setpoint')
    await hass.services.async_call('number', 'set_value', {'entity_id': boiler, 'value': 58}, blocking=True)
    first = simulation.runtime_data
    assert await hass.config_entries.async_reload(simulation.entry_id)
    await hass.async_block_till_done()
    assert simulation.runtime_data is not first and simulation.runtime_data.boiler_set == 58.0
    assert hass.states.get(boiler).state == '58.0'


# ---- running --------------------------------------------------------------


async def test_timers_reach_the_program_control_and_the_flow_advice(hass, simulation, monkeypatch):
    runtime = simulation.runtime_data
    ticks = []
    control = SimpleNamespace(tick=AsyncMock(side_effect=lambda now: ticks.append(now.tzinfo is not None)))
    advisor = SimpleNamespace(tick=AsyncMock(side_effect=lambda: ticks.append('advice')))
    for name in ('remove_tick', 'remove_flow_tick'):
        getattr(runtime, name)()
    monkeypatch.setattr(runtime, 'flow_advisor', advisor)
    integration._start_timers(hass, runtime, control, lambda: None)
    try:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2))
        await hass.async_block_till_done()
    finally:
        monkeypatch.undo()
        runtime.remove_control_tick()
        runtime.remove_control_tick = None
    assert ticks.count('advice') == 1 and True in ticks


async def test_program_change_by_home_assistant_reaches_the_panel(hass, hass_ws_client, simulation):
    runtime = simulation.runtime_data
    action = {'at': 1.0, 'profile': 'home', 'previous': 'sleep', 'previous_mode': 'manual'}
    runtime.local_control = SimpleNamespace(last_action=action, close=AsyncMock(), running_profile=lambda: None)
    client = await hass_ws_client(hass)

    async def ask(number, **message):
        await client.send_json({'id': number, 'entry_id': simulation.entry_id, **message})
        return await client.receive_json()

    view = (await ask(1, type='cosa_local/program/get'))['result']
    assert view['last_action'] == action
    # A setting and a program that arrive are answered, not only the refused ones.
    answer = await ask(2, type='cosa_local/control', revision=view['revision'], operation='window_duration', minutes=30)
    assert answer['success'] and answer['result'] == {'result': 'confirmed'}
    rows = ['3' * 96] * 7
    answer = await ask(3, type='cosa_local/program/draft', revision=view['program_revision'], rows=rows)
    assert answer['result']['result'] == 'confirmed' and answer['result']['requested'] > 0
    runtime.local_control = None


async def test_home_report_says_what_it_cannot_do(hass, hass_ws_client, simulation, monkeypatch):
    client = await hass_ws_client(hass)
    runtime = simulation.runtime_data
    ids = iter(range(1, 9))

    async def ask(entry_id=simulation.entry_id):
        await client.send_json({'id': next(ids), 'type': 'cosa_local/home_report', 'entry_id': entry_id})
        return await client.receive_json()

    assert (await ask('missing'))['result'] == {'available': False}
    assert (await ask())['result']['forecast'] is not None
    # Nobody runs the weekly program: nothing to foretell.
    await runtime.execute('manual', profile='away')
    assert (await ask())['result']['forecast'] is None
    with monkeypatch.context() as patch:
        patch.setattr(runtime, 'snapshot', lambda: None)
        assert (await ask())['result']['forecast'] is None
    with monkeypatch.context() as patch:
        patch.setattr(home_report, 'report', lambda *_a, **_k: 1 / 0)
        assert (await ask())['result'] == {'available': False, 'reason': 'error'}

    async def cleared_meanwhile(*_args):
        runtime.statistics = statistics_ha.LocalStatistics()
        return {'status': 'none', 'factor': 10.0, 'periods': []}

    monkeypatch.setattr(panel, '_gas', cleared_meanwhile)
    assert (await ask())['error']['code'] == 'history_changed'


# ---- stopping -------------------------------------------------------------


async def test_home_assistant_stop_saves_and_closes(hass, simulation):
    """Entries are not unloaded when Home Assistant stops."""
    runtime = simulation.runtime_data
    order = []
    close = runtime.backend.close

    async def backend_close():
        order.append('listener')
        await close()

    runtime.backend.close = backend_close
    flush = statistics_ha._flush
    try:
        statistics_ha._flush = AsyncMock(side_effect=lambda _: order.append('statistics'))
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
        await hass.async_block_till_done()
    finally:
        statistics_ha._flush = flush
    assert order == ['statistics', 'listener'] and runtime.closed


@pytest.mark.parametrize('broken', ['statistics', 'flow'])
async def test_disk_failure_while_stopping_is_logged_and_the_rest_still_saved(hass, caplog, broken):
    entry = SimpleNamespace(entry_id='disk', options={})
    runtime = FakeRuntime(simulation=False, closed=False)
    await statistics_ha.attach(hass, entry, runtime)
    full = AsyncMock(side_effect=OSError('secret path'))
    stats_store = runtime.statistics_store
    flow_store = SimpleNamespace(async_save=AsyncMock())
    runtime.flow_advisor = SimpleNamespace(
        save_pending=True, mode_uncertain=False, _lock=asyncio.Lock(), store=flow_store, storage_data=dict
    )
    runtime.statistics.dirty = True
    if broken == 'statistics':
        stats_store.async_save = full
    else:
        flow_store.async_save = full
    await statistics_ha.close(runtime)
    full.assert_awaited_once()
    assert 'could not be saved (OSError)' in caplog.text and 'secret path' not in caplog.text
    if broken == 'statistics':
        flow_store.async_save.assert_awaited_once()
    else:
        assert await Store(hass, 1, 'cosa_local_stats.disk', private=True).async_load() is not None
    with pytest.raises(RuntimeError):
        await statistics_ha.clear(runtime)  # the panel's button, pressed while the entry stops


# ---- removing -------------------------------------------------------------


async def test_removal_goes_on_when_a_file_cannot_be_deleted(hass, monkeypatch, caplog):
    from custom_components.cosa_local import statistics_archive

    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': 'f' * 32, 'format': 3})

    def fail(*_args, **_kwargs):
        raise OSError('secret path')

    with monkeypatch.context() as patch:
        patch.setattr(Store, 'async_remove', fail)
        patch.setattr(statistics_archive, 'remove', fail)
        patch.setattr('custom_components.cosa_local.private.remove_entry_directory', fail)
        await integration.async_remove_entry(hass, entry)
    names = ('cosa_local_flow', 'cosa_local_stats', 'cosa_local_guard', 'cosa_local_templates')
    assert all(f'{name} storage not removed' in caplog.text for name in names)
    assert 'statistics of finished months not removed' in caplog.text
    assert 'delete it under .storage/cosa_local by hand' in caplog.text and 'secret path' not in caplog.text


# ---- repairing ------------------------------------------------------------


async def test_repairs_of_an_entry_that_is_gone(hass):
    for issue, reason in (
        ('bootstrap_file_gone', 'entry_missing'),
        ('store_permissions_gone', 'entry_missing'),
        ('statistics_clock_gone', 'changed'),
    ):
        flow = await repairs.async_create_fix_flow(hass, issue, None)
        flow.hass, flow.handler, flow.flow_id = hass, DOMAIN, issue
        assert (await flow.async_step_init())['reason'] == reason
    confirm = await repairs.async_create_fix_flow(hass, 'service_port_gone', None)
    assert type(confirm) is repairs.ConfirmRepairFlow


async def test_permissions_that_cannot_be_repaired_keep_the_question_open(hass, monkeypatch):
    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': 'f' * 32, 'format': 3})
    entry.add_to_hass(hass)
    reload = []
    monkeypatch.setattr(hass.config_entries, 'async_schedule_reload', reload.append)
    flow = await repairs.async_create_fix_flow(hass, 'store_permissions_' + entry.entry_id, None)
    flow.hass, flow.handler, flow.flow_id = hass, DOMAIN, 'permissions'
    assert (await flow.async_step_init())['type'] == 'form'
    result = await flow.async_step_confirm({})  # there is no such folder
    assert result['type'] == 'form' and result['errors'] == {'base': 'repair_failed'} and not reload


async def test_permission_check_never_hides_why_the_start_failed(hass, monkeypatch):
    entry = MockConfigEntry(domain=DOMAIN, data={'kind': 'device', 'storage': 'f' * 32, 'format': 3})

    def fail(*_args):
        raise RuntimeError('synthetic')

    monkeypatch.setattr('custom_components.cosa_local.private.entry_permissions', fail)
    assert not await integration.store_permissions_issue(hass, entry)
    assert not await integration.store_permissions_issue(hass, MockConfigEntry(domain=DOMAIN, data={}))


# ---- choices --------------------------------------------------------------


async def test_weekly_program_is_a_preset(hass, simulation):
    climate = entity_id(hass, 'climate', simulation, 'climate')
    for preset in ('home', 'schedule'):
        await hass.services.async_call(
            'climate', 'set_preset_mode', {'entity_id': climate, 'preset_mode': preset}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.get(climate).attributes['preset_mode'] == preset


@pytest.mark.parametrize(
    ('changes', 'error'),
    [
        ({'flow_min_flow': 50, 'flow_max_flow': 50}, {'flow_max_flow': 'flow_limits_swapped'}),
        ({'flow_design_flow': 55, 'flow_design_return': 55}, {'base': 'flow_return_too_high'}),
        ({'flow_design_outdoor': 8, 'flow_gains': 4}, {'base': 'flow_outdoor_too_high'}),
        ({'flow_output_entity': 'number.own'}, {'flow_output_entity': 'invalid_flow_output'}),
        ({'flow_output_entity': 'sensor.boiler'}, {'flow_output_entity': 'invalid_flow_output'}),
        ({'flow_output_entity': 'number.boiler'}, {}),
        ({}, {}),
    ],
)
async def test_flow_settings_that_do_not_fit_together(changes, error):
    from custom_components.cosa_local import flow

    values = {**{'flow_' + key: value for key, value in flow.settings({}).items()}, **changes}
    assert flow_options.check(values, None, ['number.own'])[0] == error


async def test_failed_save_of_the_boiler_choice_is_told(hass, simulation):
    """The entry closes while the choice is being saved."""
    select = entity_id(hass, 'select', simulation, 'boiler_mode')
    simulation.runtime_data.statistics_closing = True
    try:
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                'select', 'select_option', {'entity_id': select, 'option': 'fixed'}, blocking=True
            )
    finally:
        simulation.runtime_data.statistics_closing = False
