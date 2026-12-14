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
