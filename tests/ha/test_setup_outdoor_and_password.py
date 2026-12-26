"""The outdoor source is never Cosa's own value; an empty Wi-Fi password is a deliberate choice."""

import asyncio

import pytest

pytest.importorskip(
    'homeassistant', reason='needs homeassistant and pytest-homeassistant-custom-component (CI "ha" job)'
)
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from homeassistant.helpers import entity_registry, issue_registry  # noqa: E402

from tests.ha.test_setup_dialogs import (  # noqa: E402,F401
    COSA,
    DOMAIN,
    HOST,
    WIFI,
    add_entry,
    auto_enable_custom_integrations,
    open_options,
    open_setup,
    ports,
    running_entry,
)
from tests.ha.test_stored_options_and_cancel import add_entry as add_real_entry  # noqa: E402
from tests.ha.test_stored_options_and_cancel import loopback  # noqa: E402,F401

pytestmark = pytest.mark.usefixtures('auto_enable_custom_integrations')


# ---- outdoor source -------------------------------------------------------


def own_sensor(hass, entry):
    """The room temperature sensor of the Cosa."""
    return (
        entity_registry.async_get(hass)
        .async_get_or_create('sensor', DOMAIN, 'room', config_entry=entry, original_device_class='temperature')
        .entity_id
    )


def offered(form):
    """The entity picker of the form as the browser gets it."""
    return form['data_schema'].schema['outdoor_entity'].serialize()['selector']['entity']


async def test_own_sensor_is_not_an_outdoor_source_in_options(hass, ports):  # noqa: F811
    entry = await running_entry(hass)
    own, options = own_sensor(hass, entry), hass.config_entries.options
    form = await open_options(hass, entry, 'outdoor')
    assert own in offered(form)['exclude_entities'] and not form['errors']
    form = await options.async_configure(form['flow_id'], {'outdoor_entity': own})
    assert form['type'] is FlowResultType.FORM and form['errors'] == {'outdoor_entity': 'own_outdoor_source'}
    assert 'outdoor_entity' not in entry.options
    done = await options.async_configure(form['flow_id'], {'outdoor_entity': 'weather.home'})
    assert done['type'] is FlowResultType.CREATE_ENTRY and entry.options['outdoor_entity'] == 'weather.home'


async def test_own_sensor_is_not_an_outdoor_source_in_setup(hass, ports):  # noqa: F811
    own = own_sensor(hass, await add_entry(hass))
    form = await open_setup(hass, 'fresh')
    assert own in offered(form)['exclude_entities']
    values = {'host': '192.168.1.11', 'outdoor_entity': own}
    form = await hass.config_entries.flow.async_configure(form['flow_id'], values)
    assert form['type'] is FlowResultType.FORM and form['errors'] == {'outdoor_entity': 'own_outdoor_source'}


async def test_stored_own_source_is_pointed_out_and_can_be_replaced(hass, loopback):  # noqa: F811
    entry = await add_real_entry(hass)
    own, options = own_sensor(hass, entry), hass.config_entries.options
    hass.config_entries.async_update_entry(entry, options={'outdoor_entity': own, 'history_days': 90})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    issues, notice = issue_registry.async_get(hass), 'outdoor_own_' + entry.entry_id
    assert entry.options == {'outdoor_entity': own, 'history_days': 90}
    assert issues.async_get_issue(DOMAIN, notice).translation_key == 'outdoor_own_source'
    form = await open_options(hass, entry, 'outdoor')
    assert form['errors'] == {'outdoor_entity': 'own_outdoor_source'}
    await options.async_configure(form['flow_id'], {})
    await hass.async_block_till_done()
    assert entry.options == {'history_days': 90}
    assert issues.async_get_issue(DOMAIN, notice) is None


async def test_notice_leaves_with_the_entry(hass, loopback):  # noqa: F811
    entry = await add_real_entry(hass)
    hass.config_entries.async_update_entry(entry, options={'outdoor_entity': own_sensor(hass, entry)})
    await hass.async_block_till_done()
    issues, notice = issue_registry.async_get(hass), 'outdoor_own_' + entry.entry_id
    assert issues.async_get_issue(DOMAIN, notice) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    assert issues.async_get_issue(DOMAIN, notice) is None


@pytest.mark.parametrize(('value', 'shown'), [(6.5, '7'), (4.25, '4'), (-0.4, '0'), (-6.5, '-6')])
async def test_value_of_the_source_reads_the_same_in_every_language(hass, ports, value, shown):  # noqa: F811
    """The dialog does not know the reader's language, so a decimal point was wrong in Turkish."""
    entry = await running_entry(hass)
    hass.states.async_set(
        'weather.home', 'sunny', {'friendly_name': 'Home', 'temperature': value, 'temperature_unit': '°C'}
    )
    form = await open_options(hass, entry, 'outdoor')
    assert form['description_placeholders'] == {'source': f'Home ({shown} °C)'}


# ---- Wi-Fi password -------------------------------------------------------


@pytest.fixture
async def wifi(hass, ports):  # noqa: F811
    """(entry, passwords that were sent); every attempt ends without an answer."""
    entry, sent = await running_entry(hass), []

    async def native_setup(_ssid, password, _bssid, _host):
        sent.append(password)
        await asyncio.sleep(0)  # a real attempt never ends at once
        return {'result': 'esptouch_timeout'}

    entry.runtime_data.native_setup = native_setup
    return entry, sent


async def send(hass, form, **changes):
    """Submit the Wi-Fi form and wait for the page that follows."""
    options = hass.config_entries.options
    result = await options.async_configure(form['flow_id'], {**WIFI, **changes})
    if result['type'] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done(wait_background_tasks=True)
        result = await options.async_configure(form['flow_id'])
    return result


async def test_after_a_failed_attempt_the_password_is_asked_again(hass, wifi):
    entry, sent = wifi
    form = await send(hass, await open_options(hass, entry, 'native'))
    assert form['errors'] == {'base': 'native_esptouch_timeout', 'password': 'retype_password'}
    form = await send(hass, form, password='')
    assert form['type'] is FlowResultType.FORM and form['errors'] == {'password': 'password_missing'}
    assert sent == ['pw']


@pytest.mark.parametrize(
    ('typed', 'error'),
    [({'bssid': 'zz'}, {'bssid': 'invalid_bssid'}), ({'confirm': False}, {'base': 'wifi_mode_required'})],
)
async def test_after_a_wrong_field_the_password_is_asked_again(hass, wifi, typed, error):
    entry, sent = wifi
    form = await send(hass, await open_options(hass, entry, 'native'), **typed)
    assert form['errors'] == {**error, 'password': 'retype_password'} and not sent


async def test_network_without_a_password_needs_an_explicit_choice(hass, wifi):
    entry, sent = wifi
    form = await send(hass, await open_options(hass, entry, 'native'), password='')
    assert form['errors'] == {'password': 'password_missing'} and not sent
    form = await send(hass, form, password='', open_network=True)
    assert sent == [''] and form['errors'] == {'base': 'native_esptouch_timeout'}
    kept = {str(field): field.default() for field in form['data_schema'].schema}
    assert kept['open_network'] is True and kept['password'] == ''


async def test_password_and_no_password_contradict_each_other(hass, wifi):
    entry, sent = wifi
    form = await send(hass, await open_options(hass, entry, 'native'), open_network=True)
    assert form['errors'] == {'password': 'password_not_expected'} and not sent
