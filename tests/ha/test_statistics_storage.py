"""Check the HA Store lifecycle with a delayed disk write in flight."""
import asyncio
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")
from homeassistant.helpers.storage import Store  # noqa: E402
from custom_components.cosa_local import async_remove_entry, statistics_ha, flow_ha  # noqa: E402


async def test_remove_does_not_resurrect_data(hass):
    entry = SimpleNamespace(entry_id='review', data={}, options={})
    runtime = SimpleNamespace(simulation=False, closed=False)
    await statistics_ha.attach(hass, entry, runtime)
    runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    runtime.flow_advisor._save()
    t = int(time.time()) - 120
    for stamp in (t, t+60):
        runtime.statistics.observe(stamp, (21., 22., True, 'manual', 'home', False), 7)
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
    runtime = SimpleNamespace(simulation=False, closed=False)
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
    runtime = SimpleNamespace(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 21)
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
    assert runtime.statistics.retention == 7*86400
    assert runtime.statistics.last is None
    assert runtime.flow_advisor.storage_data()['cold'] == []
    await statistics_ha.close(runtime)


async def test_outdoor_toggle_keeps_disabled_samples_out_of_both_stores(hass, monkeypatch):
    entry = SimpleNamespace(entry_id='toggle', options={'history_outdoor': False})
    snap = SimpleNamespace(operation_mode='heating', open_window_state=False, mode='manual',
                           option='home', target=21.)
    runtime = SimpleNamespace(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 20.,
                              controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})))
    await statistics_ha.attach(hass, entry, runtime)
    advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    now = 3600
    monkeypatch.setattr(statistics_ha, 'time', lambda: now)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: -10. if now < 7200 else 12.)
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
    assert runtime.flow_report['cold_outdoor'] == -10.  # live advice still uses memory
    await statistics_ha.close(runtime)
    saved = await Store(hass, 1, 'cosa_local_flow.toggle', private=True).async_load()
    assert saved['cold'] == [[7200, 12., 21.]]
    assert [row[2] for row in runtime.statistics.hourly(1, 'UTC', now)] == [12.]


async def test_expired_history_removed_even_without_samples(hass):
    t = (int(time.time()) // 3600 - 370 * 24) * 3600
    stats = statistics_ha.LocalStatistics(now=t)
    for stamp in (t, t+60):
        stats.observe(stamp, (21., 22., True, 'manual', 'home', False), 7)
    key = 'cosa_local_stats.exp'
    await Store(hass, 1, key, private=True).async_save(stats.data())
    runtime = SimpleNamespace(simulation=False, closed=False, snapshot=lambda: None,
                              controller=SimpleNamespace(live=SimpleNamespace(health={})))
    entry = SimpleNamespace(entry_id='exp', options={'history_enabled': False, 'history_days': 7})
    await statistics_ha.attach(hass, entry, runtime)
    statistics_ha.tick(runtime)
    await statistics_ha.close(runtime)
    assert not (await Store(hass, 1, key, private=True).async_load())['hours']


async def test_fixed_mode_saved_without_weather(hass, monkeypatch):
    from custom_components.cosa_local.select import BoilerModeSelect
    entry = SimpleNamespace(entry_id='outage', options={'history_outdoor': False})
    snap = SimpleNamespace(operation_mode='heating', open_window_state=False, mode='manual', target=21.)
    runtime = SimpleNamespace(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 20.,
                              controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})),
                              refresh=lambda: None)
    key = 'cosa_local_flow.outage'
    await Store(hass, 1, key, private=True).async_save({'mode': 'follow'})
    advisor = runtime.flow_advisor = await flow_ha.attach(hass, entry, runtime)
    monkeypatch.setattr(flow_ha, 'outdoor_observation', lambda *_: 4.)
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
    runtime = SimpleNamespace(simulation=False, closed=False, snapshot=lambda: snap, sensor=lambda _: 21,
                              controller=SimpleNamespace(live=SimpleNamespace(health={'combiState': 'on'})))
    await statistics_ha.attach(hass, entry, runtime)
    base = int(time.time())
    monkeypatch.setattr(statistics_ha, 'time', lambda: base + delta)
    for delta in (0, 60, 2*86400, 2*86400+60, 400*86400, 120, 180):
        statistics_ha.tick(runtime)
    assert runtime.statistics.through == base + 180
    assert sum(row[1] for row in runtime.statistics.hours.values()) == 120
    await statistics_ha.close(runtime)


async def test_own_number_cannot_be_an_actuator(hass):
    from homeassistant.helpers import entity_registry as er
    entity = er.async_get(hass).async_get_or_create('number', 'cosa_local', 'self_boiler')
    hass.states.async_set(entity.entity_id, '35', {'unit_of_measurement': '°C', 'min': 30, 'max': 80})
    entry = SimpleNamespace(entry_id='self', options={'flow_output_entity': entity.entity_id})
    advisor = await flow_ha.attach(hass, entry, SimpleNamespace(simulation=False))
    assert advisor._output() is None
