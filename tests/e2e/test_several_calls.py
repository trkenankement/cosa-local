"""Several calls of Home Assistant at once: each value arrives, each command is sent once."""

from concurrent.futures import ThreadPoolExecutor
import json
import time

import pytest

from .device import Thermostat
from .harness import ApiError

LATENCIES = (0.3, 2.0)


@pytest.fixture(params=LATENCIES, ids=lambda seconds: f'{seconds}s')
def device(ha, request):
    device = ha.device
    device.reply_delay = 0.05
    device.set_window_open(False)
    device.set_profile('home')
    for profile, value in Thermostat().profiles.items():
        device.set_temperature(profile, value)
    ha.wait_until(lambda: ha.state(ha.climate_entity())['attributes'].get('preset_mode') == 'home')
    time.sleep(0.5)
    device.commands.clear()
    device.reply_delay = request.param
    yield device
    device.reply_delay = 0.3


def entities(ha):
    """Entity ids by the end of their unique id; empty until Home Assistant has stored them."""
    path = ha.config_dir / '.storage/core.entity_registry'
    found = json.loads(path.read_text('utf-8'))['data']['entities'] if path.exists() else []
    return {
        entity['unique_id'].removeprefix(ha.entry_id + '_'): entity['entity_id']
        for entity in found
        if entity['config_entry_id'] == ha.entry_id
    }


@pytest.fixture(scope='module')
def ids(ha):
    ha.wait_until(lambda: 'profile_home' in entities(ha), 60, 'the entity registry is not stored')
    return entities(ha)


def settled(ha, device, count):
    ha.wait_until(lambda: len(device.commands) >= count, 25, f'only {len(device.commands)} of {count} commands')
    time.sleep(device.reply_delay + 1)  # a repetition would come now
    assert len(device.commands) == count, [command.updates for command in device.commands]


def test_one_call_for_three_entities(ha, device, ids):
    numbers = [ids[f'profile_{name}'] for name in ('home', 'sleep', 'away')]
    ha.call_service('number', 'set_value', entity_id=numbers, value=20.0)
    settled(ha, device, 3)
    assert [device.thermostat.profiles[name] for name in ('home', 'sleep', 'away')] == [20.0] * 3
    assert [float(ha.state(number)['state']) for number in numbers] == [20.0] * 3


def test_scene_with_a_preset_and_two_temperatures(ha, device, ids):
    scene = {
        ids['climate']: {'state': 'heat', 'preset_mode': 'away'},
        ids['profile_home']: '21.5',
        ids['profile_sleep']: '18.5',
    }
    ha.call_service('scene', 'apply', entities=scene)
    settled(ha, device, 3)
    thermostat = device.thermostat
    assert (thermostat.mode, thermostat.option) == ('manual', 'away')
    assert (thermostat.profiles['home'], thermostat.profiles['sleep']) == (21.5, 18.5)


def test_two_automations_at_the_same_moment(ha, device, ids):
    data = {
        key: ids[name] for key, name in (('climate', 'climate'), ('home', 'profile_home'), ('away', 'profile_away'))
    }
    ha.api('POST', '/api/events/evening', {**data, 'duration': ids['duration']})
    settled(ha, device, 4)
    thermostat = device.thermostat
    assert (thermostat.option, thermostat.window_duration) == ('sleep', 45)
    assert (thermostat.profiles['home'], thermostat.profiles['away']) == (21.2, 16.4)
    ha.call_service('select', 'select_option', entity_id=ids['duration'], option='15')


def test_plus_pressed_four_times(ha, device, ids):
    with ThreadPoolExecutor(4) as presses:
        for step in range(1, 5):
            presses.submit(
                ha.call_service, 'climate', 'set_temperature', entity_id=ids['climate'], temperature=22 + step / 10
            )
            time.sleep(0.1)
    ha.wait_until(lambda: device.thermostat.profiles['custom'] == 22.4 and device.thermostat.option == 'custom')
    settled(ha, device, 5)  # Custom, manual mode, then Custom three times


def test_call_during_a_panel_command(ha, device, ids, browser):
    program = browser.call_ws({'type': 'cosa_local/program/get', 'entry_id': ha.entry_id})
    with ThreadPoolExecutor(1) as other:

        def service():
            ha.wait_until(lambda: device.commands)  # the panel's command is out, its answer is not
            ha.call_service('number', 'set_value', entity_id=ids['profile_sleep'], value=18.0)

        call = other.submit(service)
        answer = browser.call_ws(
            {
                'type': 'cosa_local/control',
                'entry_id': ha.entry_id,
                'revision': program['revision'],
                'operation': 'manual',
                'profile': 'away',
            }
        )
        call.result()
    assert answer == {'result': 'confirmed'}
    settled(ha, device, 2)
    assert (device.thermostat.option, device.thermostat.profiles['sleep']) == ('away', 18.0)


def test_refused_calls_leave_no_traceback(ha, ids):
    ha.device.set_window_open(True)
    ha.wait_until(lambda: ha.state(ids['window_detected'])['state'] == 'on')
    before, sent = len(ha.log_text()), len(ha.device.commands)
    for domain, service, data in (
        ('climate', 'set_temperature', {'entity_id': ids['climate'], 'temperature': 21}),
        ('climate', 'set_preset_mode', {'entity_id': ids['climate'], 'preset_mode': 'home'}),
        ('number', 'set_value', {'entity_id': ids['profile_home'], 'value': 21}),
    ):
        with pytest.raises(ApiError, match='open window'):
            ha.call_service(domain, service, **data)
    data = {
        key: ids[name] for key, name in (('climate', 'climate'), ('home', 'profile_home'), ('away', 'profile_away'))
    }
    ha.api('POST', '/api/events/evening', {**data, 'duration': ids['duration']})
    ha.wait_until(lambda: 'Evening window' in ha.log_text()[before:])
    assert 'Traceback' not in ha.log_text()[before:]
    assert len(ha.device.commands) == sent
    ha.device.set_window_open(False)


def test_no_traceback_of_ours_in_the_whole_log(ha):
    log = ha.log_text()
    assert 'updating its capabilities too often' not in log
    assert not [part[:2000] for part in log.split('Traceback')[1:] if 'custom_components/cosa_local' in part]
