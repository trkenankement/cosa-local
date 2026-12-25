"""Check the HA Store lifecycle with a delayed disk write in flight."""

import asyncio
import time
from types import SimpleNamespace

import pytest

pytest.importorskip('homeassistant')
from homeassistant.helpers.storage import Store  # noqa: E402
from custom_components.cosa_local import async_remove_entry, statistics_ha, flow_ha  # noqa: E402
from tests.fakes import FakeRuntime  # noqa: E402


async def test_shutdown_flushes_last_valid_tick_without_counting_downtime(hass, monkeypatch):
    entry = SimpleNamespace(entry_id='partial', options={})
    snap = SimpleNamespace(target=22, mode='manual', option='home', open_window_state=False)
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 21)
    runtime.controller = SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'}))
    await statistics_ha.attach(hass, entry, runtime)
    start = int(time.time())
    monkeypatch.setattr(statistics_ha, 'time', lambda: start + second)
    for second in range(48):
        statistics_ha.tick(runtime)
    second = 99
    await statistics_ha.close(runtime)
    saved = await Store(hass, 1, 'cosa_local_stats.partial', private=True).async_load()
    assert saved['through'] == start + 47
    assert sum(row[1] for row in saved['hours'].values()) == 47


async def test_remove_does_not_resurrect_data(hass):
    entry = SimpleNamespace(entry_id='review', data={}, options={})
    runtime = FakeRuntime(simulation=False, closed=False)
    await statistics_ha.attach(hass, entry, runtime)
    runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    runtime.flow_advisor._save()
    t = int(time.time()) - 120
    for stamp in (t, t + 60):
        runtime.statistics.observe(stamp, (21.0, 22.0, True, 'manual', 'home', False), 7)
    runtime.statistics_saved_at -= 901
    runtime.snapshot = lambda: None
    runtime.controller = SimpleNamespace(live=SimpleNamespace(health={}))
    statistics_ha.tick(runtime)
    assert runtime.statistics_pending
    await statistics_ha.close(runtime)
    await async_remove_entry(hass, entry)
    await asyncio.sleep(1.4)
    await hass.async_block_till_done()
    for key in ('cosa_local_stats', 'cosa_local_flow'):
        assert await Store(hass, 1, f'{key}.review', private=True).async_load() is None


async def test_clear_preserves_control_and_removes_history(hass):
    entry = SimpleNamespace(entry_id='review', options={'history_outdoor': False})
    runtime = FakeRuntime(simulation=False, closed=False)
    await statistics_ha.attach(hass, entry, runtime)
    advisor = await flow_ha.attach(hass, entry, runtime)
    advisor.cold.append((3600, 10, 20))
    assert advisor.storage_data()['cold'] == []
    await runtime.statistics_store.async_save({'hours': {'1': []}})
    await statistics_ha.clear(runtime)
    assert not runtime.closed and not runtime.statistics.hours
    assert await runtime.statistics_store.async_load() is None


async def test_storage_options_apply_while_running(hass, monkeypatch):
    entry = SimpleNamespace(entry_id='history', options={'history_minutes': 60, 'history_days': 30})
    snap = SimpleNamespace(target=22, mode='manual', option='home', open_window_state=False)
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 21)
    runtime.controller = SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'}))
    await statistics_ha.attach(hass, entry, runtime)
    runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    now = int(time.time())
    monkeypatch.setattr(statistics_ha, 'time', lambda: now)
    runtime.statistics_saved_at -= 1000
    statistics_ha.tick(runtime)
    now += 60
    statistics_ha.tick(runtime)
    assert runtime.statistics.dirty and not getattr(runtime, 'statistics_pending', False)
    entry.options.update(history_enabled=False, history_outdoor=False, history_days=7)
    now += 60
    statistics_ha.tick(runtime)
    assert runtime.statistics.retention == 7 * 86400
    assert runtime.statistics.last is None
    assert runtime.flow_advisor.storage_data()['cold'] == []
    await statistics_ha.close(runtime)


async def test_outdoor_toggle_keeps_disabled_samples_out_of_both_stores(hass, monkeypatch):
    entry = SimpleNamespace(entry_id='toggle', options={'history_outdoor': False})
    snap = SimpleNamespace(
        operation_mode='heating',
        rollback=None,
        rollback_at=None,
        open_window_state=False,
        mode='manual',
        option='home',
        target=21.0,
    )
    runtime = FakeRuntime(
        simulation=False,
        closed=False,
        snapshot=lambda: snap,
        sensor=lambda _: 20.0,
        controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
    )
    await statistics_ha.attach(hass, entry, runtime)
    advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    now = 3600
    monkeypatch.setattr(statistics_ha, 'time', lambda: now)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: -10.0 if now < 7200 else 12.0)
    for now in (3600, 7140):
        await advisor.tick(now)
        statistics_ha.tick(runtime)
    assert not advisor.storage_data()['cold']
    entry.options['history_outdoor'] = True
    now = 7170
    statistics_ha.tick(runtime)
    assert statistics_ha._outdoor(runtime, now) is None
    for now in (7200, 7260):
        await advisor.tick(now)
        statistics_ha.tick(runtime)
    assert runtime.flow_report['cold_outdoor'] == -10.0  # live advice still uses memory
    await statistics_ha.close(runtime)
    saved = await Store(hass, 1, 'cosa_local_flow.toggle', private=True).async_load()
    assert saved['cold'] == [[7200, 12.0, 21.0]]
    assert [row[2] for row in runtime.statistics.hourly(1, 'UTC', now)] == [12.0]


async def test_expired_history_removed_even_without_samples(hass, monkeypatch):
    t = (int(time.time()) // 3600 - 370 * 24) * 3600
    stats = statistics_ha.LocalStatistics(now=t)
    for stamp in (t, t + 60):
        stats.observe(stamp, (21.0, 22.0, True, 'manual', 'home', False), 7)
    key = 'cosa_local_stats.exp'
    await Store(hass, 1, key, private=True).async_save(stats.data())
    runtime = FakeRuntime(
        simulation=False,
        closed=False,
        snapshot=lambda: None,
        controller=SimpleNamespace(live=SimpleNamespace(health={})),
    )
    entry = SimpleNamespace(entry_id='exp', options={'history_enabled': False, 'history_days': 7})
    await statistics_ha.attach(hass, entry, runtime)
    statistics_ha.tick(runtime)
    assert runtime.statistics_boot is not None
    wall, elapsed = time.time(), time.monotonic()
    monkeypatch.setattr(statistics_ha, 'monotonic', lambda: elapsed + 301)
    monkeypatch.setattr(statistics_ha, 'time', lambda: wall + 301)
    statistics_ha.tick(runtime)
    assert statistics_ha.confirm_clock(runtime, runtime.shadow_offset)
    await statistics_ha.close(runtime)
    assert not (await Store(hass, 1, key, private=True).async_load())['hours']


async def test_fixed_mode_saved_without_weather(hass, monkeypatch):
    from custom_components.cosa_local.select import BoilerModeSelect

    entry = SimpleNamespace(entry_id='outage', options={'history_outdoor': False})
    snap = SimpleNamespace(
        operation_mode='heating', rollback=None, rollback_at=None, open_window_state=False, mode='manual', target=21.0
    )
    runtime = FakeRuntime(
        simulation=False,
        closed=False,
        snapshot=lambda: snap,
        sensor=lambda _: 20.0,
        controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
        refresh=lambda: None,
    )
    key = 'cosa_local_flow.outage'
    await Store(hass, 1, key, private=True).async_save({'mode': 'follow'})
    advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: 4.0)
    await advisor.tick(write=False)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: None)
    select = SimpleNamespace(runtime=runtime, async_write_ha_state=lambda: None)
    await BoilerModeSelect.async_select_option(select, 'fixed')
    await statistics_ha.close(runtime)
    stored = await Store(hass, 1, key, private=True).async_load()
    assert stored['mode'] == runtime.flow_report['boiler_mode'] == 'fixed'
    assert runtime.flow_report['stale']


async def test_forward_jump_cannot_prune_or_freeze(hass, monkeypatch):
    entry = SimpleNamespace(entry_id='jumps', options={})
    snap = SimpleNamespace(target=22, mode='manual', option='home', open_window_state=False)
    runtime = FakeRuntime(
        simulation=False,
        closed=False,
        snapshot=lambda: snap,
        sensor=lambda _: 21,
        controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
    )
    await statistics_ha.attach(hass, entry, runtime)
    base = int(time.time())
    monkeypatch.setattr(statistics_ha, 'time', lambda: base + delta)
    for delta in (0, 60, 2 * 86400, 2 * 86400 + 60, 400 * 86400, 120, 180):
        statistics_ha.tick(runtime)
    assert runtime.statistics.through == base + 180
    assert sum(row[1] for row in runtime.statistics.hours.values()) == 120
    await statistics_ha.close(runtime)


async def test_own_number_cannot_be_an_actuator(hass):
    from homeassistant.helpers import entity_registry as er

    entity = er.async_get(hass).async_get_or_create('number', 'cosa_local', 'self_boiler')
    hass.states.async_set(entity.entity_id, '35', {'unit_of_measurement': '°C', 'min': 30, 'max': 80})
    entry = SimpleNamespace(entry_id='self', options={'flow_output_entity': entity.entity_id})
    advisor = await flow_ha.attach(hass, entry, FakeRuntime(simulation=False))
    assert advisor._output() is None


def review_runtime():
    snap = SimpleNamespace(
        operation_mode='heating',
        rollback=None,
        rollback_at=None,
        open_window_state=False,
        mode='manual',
        option='home',
        target=21.0,
    )
    return FakeRuntime(
        simulation=False,
        closed=False,
        snapshot=lambda: snap,
        sensor=lambda _: 20.0,
        controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
        boiler_mode='follow',
        refresh=lambda: None,
    )


@pytest.mark.parametrize('days', [8, 400])
async def test_suspicious_start_preserves_file_and_recovers(hass, monkeypatch, days):
    base = int(time.time()) // 3600 * 3600
    store = Store(hass, 1, 'cosa_local_stats.boot', private=True)
    stats = statistics_ha.LocalStatistics(now=base)
    for t in (base, base + 60):
        stats.observe(t, (20.0, 22.0, True, 'manual', 'home', False))
    await store.async_save(stats.data())
    entry = SimpleNamespace(entry_id='boot', options={'history_days': 7})
    monkeypatch.setattr(statistics_ha, 'time', lambda: now)
    for restart in range(3):
        now = base + days * 86400
        runtime = review_runtime()
        await statistics_ha.attach(hass, entry, runtime)
        statistics_ha.tick(runtime)
        if restart == 2:
            for now in (base + 120, base + 180):
                statistics_ha.tick(runtime)
        await statistics_ha.close(runtime)
        saved = await Store(hass, 1, 'cosa_local_stats.boot', private=True).async_load()
        assert saved['hours'][str(base)][1] == (120 if restart == 2 else 60)


async def test_full_window_recovers_after_forward_sync(hass, monkeypatch):
    base = int(time.time()) // 3600 * 3600
    entry = SimpleNamespace(entry_id='recover', options={'history_days': 7})
    runtime = review_runtime()
    await statistics_ha.attach(hass, entry, runtime)
    for t in (base - 7 * 86400, base - 7 * 86400 + 60, base, base + 60):
        runtime.statistics.observe(t, (20.0, 22.0, True, 'manual', 'home', False))
    monkeypatch.setattr(statistics_ha, 'time', lambda: wall)
    monkeypatch.setattr(statistics_ha, 'monotonic', lambda: elapsed)
    for elapsed in (0, 1, 301, 361, 721, 3601, 7201, 86401):
        wall = base - 2 * 86400 if elapsed == 0 else base + 3600 + elapsed
        statistics_ha.tick(runtime)
    assert runtime.statistics.through == base + 3961
    assert base in runtime.statistics.hours
    await statistics_ha.close(runtime)


@pytest.mark.parametrize('invalid', ['exception', 'mode', 'missing'])
async def test_storage_failure_blocks_until_explicit_selection(hass, monkeypatch, invalid):
    from unittest.mock import patch
    from custom_components.cosa_local.select import BoilerModeSelect
    from homeassistant.helpers import issue_registry as ir

    entry = SimpleNamespace(entry_id='x', options={'flow_output_entity': 'number.test_output'})
    hass.states.async_set('number.test_output', '40', {'unit_of_measurement': '°C', 'min': 30, 'max': 80})
    writes = []

    async def record(call):
        writes.append(call.data['value'])

    hass.services.async_register('number', 'set_value', record)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: 4.0)
    runtime = review_runtime()
    with patch.object(
        Store,
        'async_load',
        return_value={'mode': 'broken'} if invalid == 'mode' else None,
        side_effect=OSError() if invalid == 'exception' else None,
    ):
        advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    advisor.written_at -= 601
    await advisor.tick()
    assert not writes and runtime.boiler_mode == 'fixed'
    assert ir.async_get(hass).async_get_issue('cosa_local', 'flow_storage_x')
    select = SimpleNamespace(runtime=runtime, async_write_ha_state=lambda: None)
    await BoilerModeSelect.async_select_option(select, 'follow')
    await advisor.tick()
    assert len(writes) == 1
    assert not ir.async_get(hass).async_get_issue('cosa_local', 'flow_storage_x')
    await statistics_ha.close(runtime)
    for _ in range(3):
        runtime = review_runtime()
        advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
        await advisor.tick()
        assert len(writes) == 1
        await statistics_ha.close(runtime)


async def test_unreadable_history_is_reported_and_loads_on_retry(hass, hass_ws_client, monkeypatch):
    """A38: one failed read at start used to switch statistics off in silence."""
    from homeassistant.helpers import issue_registry as ir
    from homeassistant.setup import async_setup_component
    from custom_components.cosa_local import panel
    from custom_components.cosa_local.const import DOMAIN

    assert await async_setup_component(hass, 'websocket_api', {})
    panel.websocket_api.async_register_command(hass, panel.ws_statistics)
    entry = SimpleNamespace(entry_id='review', options={})
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: None)
    hour = int(time.time() // 3600 * 3600)
    saved = {'version': 2, 'through': time.time(), 'hours': {str(hour): [60.0] * 23}}
    await Store(hass, 1, 'cosa_local_stats.review', private=True).async_save(saved)
    load, broken = Store.async_load, True

    async def flaky(store):
        if broken:
            raise OSError('synthetic disk error')
        return await load(store)

    monkeypatch.setattr(Store, 'async_load', flaky)
    await statistics_ha.attach(hass, entry, runtime)
    issue = 'statistics_storage_review'
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is not None

    hass.data[DOMAIN] = {'entries': {'review': runtime}}
    client = await hass_ws_client(hass)

    async def read(number):
        await client.send_json(
            {'id': number, 'type': 'cosa_local/statistics', 'entry_id': 'review', 'days': 7, 'tolerance': 0.5}
        )
        return (await client.receive_json())['result']

    assert (await read(1))['available'] is False
    assert (await read(2))['reason'] == 'storage'
    broken = False
    assert (await read(3))['hours_stored'] == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is None
    await statistics_ha.close(runtime)


async def test_unreadable_history_is_not_loaded_into_a_closing_entry(hass, monkeypatch):
    from homeassistant.helpers import issue_registry as ir
    from custom_components.cosa_local.const import DOMAIN

    async def broken(store):
        raise OSError('synthetic disk error')

    monkeypatch.setattr(Store, 'async_load', broken)
    runtime = FakeRuntime(simulation=False, closed=False, snapshot=lambda: None)
    await statistics_ha.attach(hass, SimpleNamespace(entry_id='review', options={}), runtime)
    await statistics_ha.close(runtime)
    assert ir.async_get(hass).async_get_issue(DOMAIN, 'statistics_storage_review') is None
    monkeypatch.undo()
    await statistics_ha.load_again(runtime)
    assert getattr(runtime, 'statistics', None) is None
