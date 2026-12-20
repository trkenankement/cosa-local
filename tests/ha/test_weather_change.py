import time
from types import SimpleNamespace as NS
from custom_components.cosa_local import flow_ha
from test_statistics_storage import review_runtime


async def test_sources(hass):
    t = time.time() + 1
    hass.states.async_set("sensor.old", "-20", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.new", "20", {"unit_of_measurement": "°C"})
    hass.states.async_set(
        "number.test_output", "35", {"unit_of_measurement": "°C", "min": 30, "max": 85}
    )
    writes = []

    async def record(call):
        writes.append(call.data["value"])

    hass.services.async_register("number", "set_value", record)
    old = NS(entry_id="x", options={"outdoor_entity": "sensor.old"})
    runtime = review_runtime()
    adv = await flow_ha.attach(hass, old, runtime)
    adv.written_at -= 601
    await adv.tick(t)
    old.options = {
        "outdoor_entity": "sensor.new",
        "flow_output_entity": "number.test_output",
    }
    await adv.tick(t + 60)
    runtime = review_runtime()
    fresh = NS(entry_id="y", options={"outdoor_entity": "sensor.new"})
    adv = await flow_ha.attach(hass, fresh, runtime)
    fresh.options.update(flow_output_entity="number.test_output")
    adv.written_at -= 601
    await adv.tick(t + 60)
    assert writes[0] == writes[1]
