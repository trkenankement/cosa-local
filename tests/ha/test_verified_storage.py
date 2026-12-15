import asyncio
from pathlib import Path
from homeassistant.util.file import WriteError
from homeassistant.exceptions import HomeAssistantError
from tests.test_local_control import fake, snap, AT_HOME
from types import SimpleNamespace as NS
import pytest
from homeassistant.helpers.storage import Store
from homeassistant.helpers import issue_registry as ir
from custom_components.cosa_local import statistics_ha as st, flow_ha as fh
from custom_components.cosa_local.select import BoilerModeSelect
from test_statistics_storage import review_runtime


@pytest.mark.parametrize("saved_mode", ["follow", None])
async def test_readonly(hass, monkeypatch, saved_mode):
    entry = NS(entry_id="ro", options={"flow_output_entity": "number.test_output"})
    key = "cosa_local_flow.ro"
    if saved_mode:
        await Store(hass, 1, key, private=True).async_save({"mode": saved_mode})
    hass.states.async_set(
        "number.test_output", "40", {"unit_of_measurement": "°C", "min": 30, "max": 80}
    )
    writes = []

    async def record(call):
        writes.append(call.data["value"])

    hass.services.async_register("number", "set_value", record)
    monkeypatch.setattr(fh, "outdoor_observation", lambda *_: 4.0)
    r = review_runtime()
    a = r.flow_advisor = await fh.attach(hass, entry, r)
    a.store.make_read_only()
    a.written_at -= 601
    selected = "fixed" if saved_mode else "follow"
    with pytest.raises(HomeAssistantError):
        await BoilerModeSelect.async_select_option(
            NS(runtime=r, async_write_ha_state=lambda: None), selected
        )
    await a.tick()
    await st.close(r)
    disk = await Store(hass, 1, key, private=True).async_load()
    repair = bool(ir.async_get(hass).async_get_issue("cosa_local", "flow_storage_ro"))
    r2 = review_runtime()
    a2 = r2.flow_advisor = await fh.attach(hass, entry, r2)
    a2.written_at -= 601
    await a2.tick()
    assert not writes and repair and r2.boiler_mode == "fixed"
    assert not disk or disk["mode"] != selected


@pytest.mark.parametrize("failure", ["none", "readonly", "write_error"])
async def test_guard(hass, monkeypatch, failure):
    key = "cosa_local_guard.guard"
    store = Store(hass, 1, key, private=True)
    await store.async_save({"profile": "away"})
    state = [snap("schedule")]
    ctl, _ = fake({"manual_guard": True}, state, [0.0])
    await ctl.attach(store)
    if failure == "readonly":
        store.make_read_only()
    elif failure == "write_error":

        async def failed(*a):
            raise WriteError("No space left")

        monkeypatch.setattr(store, "_async_write_data", failed)
    await ctl.tick(AT_HOME)
    state[0] = snap("station")
    fresh, calls = fake({"manual_guard": True}, state, [0.0])
    await fresh.attach(Store(hass, 1, key, private=True))
    await fresh.tick(AT_HOME)
    assert not calls


async def test_corrupt(hass):
    entry = NS(entry_id="bad", options={"flow_output_entity": "number.test_output"})
    store = Store(hass, 1, "cosa_local_flow.bad", private=True)
    await store.async_save({"mode": "follow"})
    await hass.async_add_executor_job(Path(store.path).write_text, "{xxx")
    r = review_runtime()
    a = await fh.attach(hass, entry, r)
    assert r.boiler_mode == "fixed" and a.mode_uncertain


@pytest.fixture
def hass_storage():
    return {}


async def test_power_loss_window(hass, monkeypatch):
    key = "cosa_local_flow.quick"
    await Store(hass, 1, key, private=True).async_save({"mode": "follow"})
    r = review_runtime()
    r.flow_advisor = await fh.attach(
        hass,
        NS(entry_id="quick", options={"flow_output_entity": "number.test_output"}),
        r,
    )
    monkeypatch.setattr(fh, "outdoor_observation", lambda *_: None)
    await BoilerModeSelect.async_select_option(
        NS(runtime=r, async_write_ha_state=lambda: None), "fixed"
    )
    immediate = await Store(hass, 1, key, private=True).async_load()
    await asyncio.sleep(1.2)
    after = await Store(hass, 1, key, private=True).async_load()
    assert immediate["mode"] == after["mode"] == "fixed"


async def test_close_before_next_tick(hass):
    store = Store(hass, 1, "cosa_local_guard.shutdown", private=True)
    state = [snap("manual", "away")]
    control, calls = fake({"manual_guard": True}, state, [0.0])
    await control.attach(store)
    await control.tick(AT_HOME)
    assert (await store.async_load())["profile"] == "away"
    state[0] = snap("schedule")
    await control.close()
    assert (await store.async_load())["profile"] is None
    assert not calls
