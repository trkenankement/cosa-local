"""Panel faults that depend on the real backend's answers (items of docs/is-listesi.md)."""
import pytest

from .device import DEFAULT_PROGRAM, Thermostat
from .harness import start_instance

PROGRAM = [''.join(row) for row in DEFAULT_PROGRAM]


@pytest.fixture(scope='module')
def ha():
    with start_instance(simulation=True, thermostat=Thermostat(mode='manual')) as instance:
        yield instance


def enabled(browser, selector):
    element = browser.page.locator(selector)
    return element.count() == 1 and element.is_enabled()


def focused(browser):
    return browser.panel.evaluate('panel => panel.shadowRoot.activeElement?.id')


def test_a07_first_visit_shows_the_real_device(ha, browser):
    # The simulation was added first.
    assert browser.page.locator('#device-select').input_value() == ha.entry_id


def test_a35_focus_stays_on_the_chosen_profile(ha, browser):
    browser.page.focus('#profile-sleep')
    browser.page.keyboard.press('Enter')
    ha.device.wait_command(lambda updates: updates.get('option') == 'sleep')
    browser.wait_until(lambda: enabled(browser, '#profile-away'))
    assert focused(browser) == 'profile-sleep'


def test_a27_ventilation_without_window_detection(ha, browser):
    browser.open_tab('device')
    browser.click('#window-detection')
    browser.open_tab('general')
    browser.wait_until(lambda: 'Açık pencere algılama” açık olmalı' in browser.text())
    assert not enabled(browser, '#ventilation')
    browser.open_tab('device')
    browser.click('#window-detection')
    browser.open_tab('general')
    browser.wait_until(lambda: enabled(browser, '#ventilation'))


@pytest.mark.parametrize(('mode', 'name'), [('station', 'İstasyon'), ('auto', 'Otomatik')])
def test_a28_the_way_out_of_other_modes(ha, browser, mode, name):
    ha.device.set_mode(mode)
    browser.wait_until(lambda: f'Termostat {name} modunda' in browser.text())
    assert browser.page.locator('#target-inc').count() == 0
    browser.click('#profile-home')
    browser.wait_until(lambda: enabled(browser, '#target-inc'))
    assert ha.device.thermostat.mode == 'manual'


def test_a33_second_half_of_a_target_change_is_lost(ha, browser):
    ha.device.on_command = lambda updates: 'mode' not in updates  # only the temperature of Custom arrives
    try:
        browser.page.click('#target-inc')
        browser.wait_until(lambda: enabled(browser, '#resync-here'), timeout=45)
    finally:
        ha.device.on_command = None
    assert ha.device.thermostat.profiles['custom'] == 22.1
    browser.page.click('#resync-here')
    browser.wait_until(lambda: 'ama termostat bu profile geçmedi' in browser.text(), timeout=30)
    assert ha.device.thermostat.option == 'home'
    browser.click('#profile-custom')
    assert ha.device.thermostat.option == 'custom'


def test_a44_conflict_with_an_edit_at_the_thermostat(ha, browser):
    browser.open_tab('program')
    browser.wait_until(lambda: enabled(browser, '#grid-day-5'))
    browser.page.click('#grid-day-5')
    browser.page.click('#paint-away')
    ha.device.set_program([*PROGRAM[:5], '5' * 4 + PROGRAM[5][4:], PROGRAM[6]])
    browser.wait_until(lambda: browser.page.locator('#conflict').count() == 1)
    assert browser.page.locator('.cell.conflict').count() == 4
    browser.page.click('#conflict-device')
    browser.click('#draft-save')
    assert ha.device.thermostat.program[5] == '5' * 4 + '4' * 92


def test_e03_an_entry_that_is_not_loaded_is_named(ha, browser):
    browser.call_ws({'type': 'config_entries/disable', 'entry_id': ha.entry_id, 'disabled_by': 'user'})
    try:
        browser.wait_until(lambda: 'şu anda Home Assistant’ta yüklü değil' in browser.text(), timeout=40)
    finally:
        browser.call_ws({'type': 'config_entries/disable', 'entry_id': ha.entry_id, 'disabled_by': None})
    browser.wait_until(lambda: enabled(browser, '#profile-home'), timeout=60)
    assert browser.panel_errors == []
