"""The user's own program templates: kept by Home Assistant, never sent to the thermostat."""

import asyncio
import json
from pathlib import Path

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant import config_entries  # noqa: E402
from homeassistant.helpers.storage import Store  # noqa: E402
from tests.ha.test_ha_errors import auto_enable_custom_integrations, simulation  # noqa: E402, F401

# Taken before the test harness replaces Home Assistant's storage with a dictionary.
REAL = {name: getattr(Store, name) for name in ('_async_load', '_async_write_data', 'async_remove')}
HOME, SLEEP = ['2' * 96] * 7, ['3' * 96] * 7


def storage_file(hass, entry_id):
    return Path(hass.config.path('.storage', f'cosa_local_templates.{entry_id}'))


@pytest.fixture(autouse=True)
def real_template_files(hass):
    """The templates go to a real file; everything else stays with the harness."""

    def choose(name, harness):
        async def call(store, *args):
            is_ours = store.key.startswith('cosa_local_templates.')
            return await (REAL[name] if is_ours else harness)(store, *args)

        return call

    with pytest.MonkeyPatch.context() as patch:  # undone before the harness takes its own away
        for name in REAL:
            patch.setattr(Store, name, choose(name, getattr(Store, name)))
        yield


@pytest.fixture
async def ask(hass, hass_ws_client, simulation):  # noqa: F811
    client = await hass_ws_client(hass)
    numbers = iter(range(1, 1000))

    async def call(command, **fields):
        await client.send_json(
            {'id': next(numbers), 'type': f'cosa_local/templates/{command}', 'entry_id': simulation.entry_id, **fields}
        )
        answer = await client.receive_json()
        return answer['result']['templates'] if answer['success'] else answer['error']['code']

    return call


async def test_save_change_and_delete(hass, ask, simulation):  # noqa: F811
    sent = simulation.runtime_data.controller.sequence
    assert await ask('list') == []
    (first,) = await ask('save', name='  Tatil 🏖  ', rows=HOME)
    assert (first['name'], first['rows']) == ('Tatil 🏖', HOME) and set(first) == {'id', 'name', 'rows'}
    both = await ask('save', name='Tatil 🏖', rows=SLEEP)  # the same name is allowed, the id tells them apart
    assert [item['rows'] for item in both] == [HOME, SLEEP] and both[1]['id'] != first['id']
    changed = await ask('save', template_id=first['id'], name='Kış', rows=SLEEP)
    assert changed == [{'id': first['id'], 'name': 'Kış', 'rows': SLEEP}, both[1]]
    assert await ask('list') == changed
    assert await ask('delete', template_id=first['id']) == [both[1]]
    assert await ask('delete', template_id=first['id']) == 'not_found'
    assert await ask('save', template_id=first['id'], name='Kış', rows=SLEEP) == 'not_found'
    assert simulation.runtime_data.controller.sequence == sent


async def test_saved_templates_outlive_a_reload(hass, ask, simulation):  # noqa: F811
    saved = await ask('save', name='Kış', rows=SLEEP)
    await hass.config_entries.async_reload(simulation.entry_id)
    await hass.async_block_till_done()
    assert await ask('list') == saved


async def test_templates_are_removed_with_the_entry(hass):
    result = await hass.config_entries.flow.async_init('cosa_local', context={'source': config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result['flow_id'], {'next_step_id': 'simulation'})
    await hass.async_block_till_done()
    entry = result['result']
    await entry.runtime_data.templates.save('Kış', HOME)
    exists = storage_file(hass, entry.entry_id).exists
    assert await hass.async_add_executor_job(exists)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not await hass.async_add_executor_job(exists)


async def test_invalid_requests_change_nothing(ask):
    saved = await ask('save', name='a' * 40, rows=HOME)
    good = {'name': 'Kış', 'rows': HOME}
    for wrong in (
        {'name': ''},
        {'name': '   '},
        {'name': 'a' * 41},
        {'name': 5},
        {'name': 'a\nb'},
        {'name': None},
        {'rows': HOME[:6]},
        {'rows': [*HOME[:6], '2' * 95]},
        {'rows': [*HOME[:6], '2' * 95 + '6']},
        {'rows': [*HOME[:6], '2' * 96 + '\n']},
        {'rows': [*HOME[:6], 2]},
        {'rows': 'x'},
        {'template_id': 5},
    ):
        assert await ask('save', **{**good, **wrong}) == 'invalid', wrong
    assert await ask('save', name='Kış') == 'invalid'
    assert await ask('delete') == 'invalid'
    assert await ask('list') == saved


async def test_twenty_is_the_limit(ask):
    for number in range(20):
        saved = await ask('save', name=f'{number}', rows=HOME)
    assert len(saved) == 20
    assert await ask('save', name='one more', rows=HOME) == 'limit'
    changed = await ask('save', template_id=saved[3]['id'], name='changed', rows=HOME)  # changing one is still possible
    assert len(changed) == 20 and changed[3]['name'] == 'changed'


async def test_simultaneous_saves_are_all_kept(hass, simulation):  # noqa: F811
    templates = simulation.runtime_data.templates
    await asyncio.gather(*(templates.save(f'{number}', HOME) for number in range(10)))
    stored = await Store(hass, 1, templates.key, private=True).async_load()
    assert [item['name'] for item in stored['templates']] == [str(number) for number in range(10)]


async def test_a_save_that_failed_is_reported_and_not_shown(hass, ask, simulation, monkeypatch):  # noqa: F811
    saved = await ask('save', name='Kış', rows=SLEEP)

    async def lost(store, data):
        """Home Assistant logs a write error and returns as if nothing happened."""

    with monkeypatch.context() as patch:
        patch.setattr(Store, 'async_save', lost)
        assert await ask('save', name='Yaz', rows=HOME) == 'storage'
        assert await ask('delete', template_id=saved[0]['id']) == 'storage'
    assert await ask('list') == saved
    assert len(await ask('save', name='Yaz', rows=HOME)) == 2


async def test_unreadable_file_is_reported_and_never_overwritten(hass, ask, simulation):  # noqa: F811
    path = storage_file(hass, simulation.entry_id)
    newer = json.dumps({'version': 99, 'minor_version': 1, 'key': path.name, 'data': {'templates': []}})
    await hass.async_add_executor_job(path.write_text, newer)
    assert await ask('list') == 'storage'
    assert await ask('save', name='Kış', rows=HOME) == 'storage'
    assert await hass.async_add_executor_job(path.read_text) == newer


@pytest.mark.parametrize(
    'content',
    [
        '{broken',
        json.dumps({'version': 1, 'minor_version': 1, 'key': 'k', 'data': 'text'}),
        json.dumps({'version': 1, 'minor_version': 1, 'key': 'k', 'data': {'templates': 7}}),
    ],
)
async def test_a_damaged_file_does_not_stop_the_entry(hass, ask, simulation, content):  # noqa: F811
    path = storage_file(hass, simulation.entry_id)
    await hass.async_add_executor_job(path.write_text, content)
    assert await hass.config_entries.async_reload(simulation.entry_id)
    await hass.async_block_till_done()
    assert simulation.state is config_entries.ConfigEntryState.LOADED
    assert await ask('list') == []
    assert len(await ask('save', name='Kış', rows=HOME)) == 1


async def test_damaged_templates_are_left_out(hass, ask, simulation):  # noqa: F811
    good = {'id': 'a' * 32, 'name': 'Kış', 'rows': HOME}
    items = [good, {**good, 'id': 'b' * 32, 'rows': ['9']}, {**good, 'name': ''}, 'text', good, {**good, 'id': 7}]
    content = {'version': 1, 'minor_version': 1, 'key': 'k', 'data': {'templates': items}}
    await hass.async_add_executor_job(storage_file(hass, simulation.entry_id).write_text, json.dumps(content))
    assert await ask('list') == [good]


async def test_a_save_waiting_at_unload_does_not_bring_the_file_back(hass, simulation):  # noqa: F811
    from custom_components.cosa_local.templates import TemplateError

    templates = simulation.runtime_data.templates
    async with templates.lock:
        waiting = asyncio.create_task(templates.save('Kış', HOME))
        removal = asyncio.create_task(hass.config_entries.async_unload(simulation.entry_id))
        await asyncio.sleep(0.1)
        assert not removal.done()  # a save that runs now is allowed to finish first
    with pytest.raises(TemplateError) as refused:
        await waiting
    assert refused.value.code == 'not_found'
    assert await removal
    assert not await hass.async_add_executor_job(storage_file(hass, simulation.entry_id).exists)
    await hass.config_entries.async_setup(simulation.entry_id)
