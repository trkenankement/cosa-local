"""An unconfirmed change, then a new connection or a restart of Home Assistant.

With both kinds of device that the startup settings must suit: one that names
its temperatures only when asked, and one that says nothing before ``config``.
Both take over what ``config`` contains, so an outdated value would be seen.
"""

import pytest

from .harness import ApiError
from .test_program_save import resync, view, wait_in_sync, wait_released

DEVICES = {
    'temperatures on request': {'reports_first': True, 'temperatures_on_request': True},
    'silent before config': {'reports_first': False, 'temperatures_on_request': False},
}


@pytest.fixture(scope='module')
def browser(ha):
    page = ha.open_browser()
    yield page
    page.close()


@pytest.fixture(params=DEVICES, autouse=True)
def device(ha, browser, request):
    """The thermostat as the wanted kind, holding "home"."""
    device = ha.device
    device.disconnect()
    device.obeys_config, device.reply_delay = True, 0.1
    for option, value in DEVICES[request.param].items():
        setattr(device, option, value)
    device.reconnect()
    ha.wait_device_ready()
    device.set_profile('home')
    wait_in_sync(ha, browser)
    return device


def lose_answer(ha, service, **data):
    ha.device.drop_replies = True
    with pytest.raises(ApiError):
        ha.call_service('climate', service, entity_id=ha.climate_entity(), **data)
    ha.device.drop_replies = False


def new_session(ha, browser, how):
    ha.device.received.clear()
    if how == 'resync':
        assert resync(ha, browser) == {'result': 'reconnecting'}
        return
    if how == 'power cut':
        ha._process.kill()
    ha.restart_home_assistant()
    ha.wait_device_ready(60)
    ha.wait_until(lambda: connected_again(ha, browser), 30, 'the panel did not reconnect')


def connected_again(ha, browser):
    try:
        return view(ha, browser)['available']
    except Exception:  # the open page is still reconnecting
        return False


def configs(ha):
    return [message['endpoint'] for message in list(ha.device.received) if message['action'] == 'config']


@pytest.mark.parametrize('how', ['resync', 'restart', 'power cut'])
def test_changed_profile_survives(ha, browser, device, how):
    lose_answer(ha, 'set_preset_mode', preset_mode='away')
    commands = len(device.commands)
    new_session(ha, browser, how)
    wait_released(ha, browser, 30)
    wait_in_sync(ha, browser)
    assert (device.thermostat.mode, device.thermostat.option) == ('manual', 'away')
    assert len(device.commands) == commands  # nothing was sent again
    assert len(configs(ha)) == 1


@pytest.mark.parametrize('how', ['resync', 'power cut'])
def test_unconfirmed_target_never_leaves_the_entry_unavailable(ha, browser, device, how):
    before = dict(device.thermostat.profiles)
    lose_answer(ha, 'set_temperature', temperature=20.5)
    new_session(ha, browser, how)
    wait_released(ha, browser, 40)
    wait_in_sync(ha, browser)
    if device.temperatures_on_request:
        # It needed the complete settings; they carry the last reported values.
        assert ['customTemperature' in config for config in configs(ha)] == [False, True]
        assert device.thermostat.profiles == before
    else:
        assert len(configs(ha)) == 1
        assert device.thermostat.profiles == {**before, 'custom': 20.5}
    ha.call_service('climate', 'set_preset_mode', entity_id=ha.climate_entity(), preset_mode='sleep')
    wait_in_sync(ha, browser)
