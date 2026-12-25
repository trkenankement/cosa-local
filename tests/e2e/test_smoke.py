"""The harness works, and the panel's most basic paths work through it."""

import pytest

from .device import Thermostat
from .harness import PANEL_TABS, start_instance


def test_device_pairs(ha):
    assert ha.device.connected
    assert 'Cosa Local: device paired' in ha.log_text()
    shown = ha.state(ha.climate_entity())['attributes']
    assert shown['temperature'] == ha.device.thermostat.control_fields()['targetTemperature']


@pytest.mark.parametrize(
    ('viewport', 'dark', 'language', 'heading'),
    [
        ('desktop', False, 'tr', 'Nasıl ısıtsın?'),
        ('phone', True, 'en', 'How should it heat?'),
    ],
)
def test_all_tabs_open(ha, viewport, dark, language, heading):
    browser = ha.open_browser(viewport=viewport, dark=dark, language=language)
    assert heading in browser.text()
    seen = set()
    for tab in PANEL_TABS:
        browser.open_tab(tab)
        browser.page.wait_for_timeout(500)
        seen.add(browser.text())
    assert len(seen) == len(PANEL_TABS)
    assert browser.panel_errors == []
    assert browser.page.locator('dialog-http-pending-config').count() == 0
    browser.close()


def test_profile_command_is_confirmed(ha, browser):
    before = len(ha.device.commands)
    calls = browser.click('#profile-sleep')
    assert [(call.type, call.result) for call in calls] == [('cosa_local/control', {'result': 'confirmed'})]
    updates = ha.device.wait_command(after=before).updates
    assert (updates['mode'], updates['option']) == ('manual', 'sleep')
    assert ha.device.thermostat.mode == 'manual'
    assert ha.state(ha.climate_entity())['attributes']['temperature'] == 19.0


def test_lost_command_is_not_confirmed(ha, browser):
    ha.device.set_profile('sleep')
    ha.device.drop_commands = True
    try:
        calls = browser.click('#profile-home')
    finally:
        ha.device.drop_commands = False
    assert calls and calls[0].result != {'result': 'confirmed'}
    assert ha.device.thermostat.option == 'sleep'
    # A full report after a reconnection settles the uncertain write.
    ha.device.disconnect()
    ha.device.reconnect()
    ha.wait_device_ready()


def test_disconnect_and_reconnect(ha):
    ha.device.disconnect()
    climate = ha.climate_entity()
    ha.wait_until(lambda: ha.state(climate)['state'] == 'unavailable', message='still available')
    ha.device.set_profile('away')  # changed while Home Assistant could not see it
    ha.device.reconnect()
    ha.wait_device_ready()
    ha.wait_until(lambda: ha.state(climate)['attributes'].get('temperature') == 17.0)


def test_outside_changes_reach_the_panel(ha, browser):
    ha.device.set_heating(False)
    ha.device.set_room(18.4, 61)
    ha.device.set_temperature('home', 23.5)
    ha.device.set_profile('home')
    for text in ('18,4 °C', '%61', '23,5°'):
        browser.wait_text(text)
    ha.device.set_window_open(True)
    ha.wait_until(lambda: ha.device.thermostat.mode == 'ventilation')
    climate = ha.climate_entity()
    ha.wait_until(
        lambda: any(
            state['state'] == 'on' and 'pencere' in entity
            for entity, state in ha.states().items()
            if entity.startswith('binary_sensor.')
        )
    )
    ha.device.set_window_open(False)
    ha.wait_until(lambda: ha.state(climate)['attributes'].get('temperature') == 23.5)
    assert browser.panel_errors == []


@pytest.mark.parametrize('mode', ['station', 'auto'])
def test_starting_mode(mode):
    with start_instance(thermostat=Thermostat(mode=mode)) as instance:
        assert any(
            state['state'] == mode
            for entity, state in instance.states().items()
            if entity.startswith('sensor.cosa_local')
        )


def test_simulation_and_history():
    with start_instance(language='en', simulation=True, history=True) as instance:
        browser = instance.open_browser()
        browser.open_tab('statistics')
        browser.click('#stats-30')
        answer = [call for call in browser.calls if call.type == 'cosa_local/statistics'][-1].result
        assert answer['heat'] > 0
        assert answer['hours_stored'] > 1500
        browser.select_entry(instance.simulation_entry_id)
        assert browser.panel_errors == []


def test_two_instances_do_not_meet(ha):
    with start_instance() as other:
        assert (other.host, other.url, other.config_dir) != (ha.host, ha.url, ha.config_dir)
        before = len(ha.device.commands)
        other.open_browser().click('#profile-custom')
        other.device.wait_command(lambda updates: updates.get('option') == 'custom')
        assert len(ha.device.commands) == before
