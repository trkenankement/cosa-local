"""The automations in docs/ornekler.md work as they are printed: they load, run and name real entities."""

import asyncio
from datetime import timedelta
from pathlib import Path
import re

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from homeassistant.setup import async_setup_component  # noqa: E402
from homeassistant.util import dt as dt_util  # noqa: E402
from homeassistant.util.yaml import parse_yaml  # noqa: E402
from pytest_homeassistant_custom_component.common import async_fire_time_changed  # noqa: E402

DOMAIN = 'cosa_local'
PAGE = Path(__file__).resolve().parents[2] / 'docs' / 'ornekler.md'
CLIMATE = 'climate.cosa_local'
BLOCKS = [parse_yaml(block) for block in re.findall(r'```yaml\n(.*?)```', PAGE.read_text('utf-8'), re.S)]
EXAMPLES = {block['alias'].removeprefix('Cosa - '): block for block in BLOCKS}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def thermostat(hass):
    """A simulation under the name that a real thermostat gets, in a Turkish Home Assistant."""
    hass.config.language = 'tr'
    result = await hass.config_entries.flow.async_init(DOMAIN, context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    await hass.async_block_till_done()
    entry = result['result']
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        assert '_simulasyon' in entity.entity_id
        registry.async_update_entity(entity.entity_id, new_entity_id=entity.entity_id.replace('_simulasyon', '', 1))
    await hass.async_block_till_done()
    yield
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()


async def pass_time(hass, **delta):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(**delta))
    await hass.async_block_till_done()


def preset(hass):
    return hass.states.get(CLIMATE).attributes['preset_mode']


async def test_every_entity_named_exists(hass, thermostat):
    assert len(EXAMPLES) == 4
    named = set(re.findall(r'\b(?:climate|binary_sensor)\.cosa_local\w*', PAGE.read_text('utf-8')))
    assert len(named) == 3
    for entity_id in named:
        assert hass.states.get(entity_id) is not None, entity_id


async def test_nobody_home(hass, thermostat):
    hass.states.async_set('zone.home', 1)
    assert await async_setup_component(hass, 'automation', {'automation': EXAMPLES['Evde kimse yokken']})
    await hass.async_block_till_done()
    before = preset(hass)
    hass.states.async_set('zone.home', 0)
    await hass.async_block_till_done()
    assert preset(hass) == before != 'away'
    await pass_time(hass, minutes=16)
    assert preset(hass) == 'away'
    hass.states.async_set('zone.home', 1)
    await hass.async_block_till_done()
    assert preset(hass) == 'schedule'


async def test_two_more_hours(hass, thermostat):
    assert await async_setup_component(hass, 'script', {'script': {'evde': EXAMPLES['İki saat daha Evde']}})
    running = hass.async_create_task(hass.services.async_call('script', 'evde', blocking=True))
    async with asyncio.timeout(5):
        while preset(hass) != 'home':
            await asyncio.sleep(0.01)
    assert not running.done()
    await pass_time(hass, hours=2, seconds=1)
    assert preset(hass) == 'schedule'


@pytest.mark.parametrize(
    ('name', 'entity_id', 'normal', 'reported'),
    [
        ('Pencere açık kaldı', 'binary_sensor.cosa_local_acik_pencere_algilandi', 'off', 'on'),
        ('Bağlantı koptu', 'binary_sensor.cosa_local_baglanti', 'on', 'off'),
    ],
)
async def test_notices(hass, name, entity_id, normal, reported):
    shown = []
    hass.services.async_register('persistent_notification', 'create', lambda call: shown.append(call.data['message']))
    hass.states.async_set(entity_id, normal)
    assert await async_setup_component(hass, 'automation', {'automation': EXAMPLES[name]})
    await hass.async_block_till_done()
    hass.states.async_set(entity_id, reported)
    await hass.async_block_till_done()
    assert shown == []
    await pass_time(hass, minutes=16)
    assert len(shown) == 1 and '15 dakikadır' in shown[0]
