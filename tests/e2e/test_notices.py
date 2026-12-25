"""Every Repairs notice, the end of the permission to connect, and all dialogs on a dark phone.

The waiting times are shortened in the copy of the integration that runs here.
"""

from datetime import datetime
import json
import re
import time
from zoneinfo import ZoneInfo

import pytest

from .device import Identity, SyntheticDevice
from .harness import Instance, start_instance
from .test_settings import (
    CONNECTED,
    SUBMIT,
    TEXTS,
    VISIBLE_TEXT,
    Dialog,
    fill_wifi,
    pairing_open,
    plain,
    startup_file,
    wait_text,
)
from .wifi import WifiSetup

SCREENS = [('desktop', 'tr', False), ('phone', 'en', True)]
SHORTENED = {
    'const.py': ('PAIRING_SECONDS = 10 * 60', 'PAIRING_SECONDS = 25'),
    'clock_health.py': ('MISSING_AFTER = 10 * 60', 'MISSING_AFTER = 2'),
}
# Breaks the listening socket the way a network failure does.
FAULT = """
import socket

async def async_setup(hass, config):
    async def break_listener(call):
        entry = hass.config_entries.async_get_entry(call.data['entry'])
        entry.runtime_data.backend._listener.shutdown(socket.SHUT_RDWR)
    hass.services.async_register('e2e_fault', 'break_listener', break_listener)
    return True
"""
NOTICE_TEXT = (
    """() => {
  const visible = """
    + VISIBLE_TEXT
    + r""";
  const found = [];
  const search = root => root.querySelectorAll('*').forEach(node => {
    if (/^DIALOG-(REPAIRS|DATA-ENTRY)/.test(node.nodeName)) found.push(visible(node));
    if (node.shadowRoot) search(node.shadowRoot);
  });
  search(document);
  return found.join('\n');
}"""
)


def prepare(instance):
    """Shorter waiting times and the fault service."""
    components = instance.config_dir / 'custom_components'
    for name, (old, new) in SHORTENED.items():
        path = components / 'cosa_local' / name
        text = path.read_text('utf-8')
        assert text.count(old) == 1, name
        path.write_text(text.replace(old, new), 'utf-8')
    (components / 'e2e_fault').mkdir()
    (components / 'e2e_fault' / '__init__.py').write_text(FAULT, 'utf-8')
    manifest = {'domain': 'e2e_fault', 'name': 'Fault', 'version': '1.0.0', 'codeowners': [], 'documentation': ''}
    (components / 'e2e_fault' / 'manifest.json').write_text(json.dumps(manifest), 'utf-8')
    with (instance.config_dir / 'configuration.yaml').open('a', encoding='utf-8') as file:
        file.write('e2e_fault:\n')


@pytest.fixture(scope='module')
def ha():
    with pytest.MonkeyPatch.context() as patch:
        original = Instance.write_configuration

        def write_configuration(instance):
            original(instance)
            prepare(instance)

        patch.setattr(Instance, 'write_configuration', write_configuration)
        instance = start_instance()
    with instance:
        yield instance


def reload(ha):
    ha.api('POST', f'/api/config/config_entries/entry/{ha.entry_id}/reload')


def storage(ha, name):
    return ha.config_dir / '.storage' / f'{name}.{ha.entry_id}'


def ask(ha, message):
    """One question to Home Assistant's own WebSocket API, from a page of its own."""
    if not hasattr(ha, 'spare_page'):
        ha.spare_page = ha.open_browser(path='/config/repairs')
    page = ha.spare_page
    page.wait_until(lambda: page.page.evaluate(CONNECTED), 60)
    return page.call_ws(message)


def notices(ha):
    """Keys of the notices shown now."""
    issues = ask(ha, {'type': 'repairs/list_issues'})['issues']
    return {issue['translation_key'] for issue in issues if issue['domain'] == 'cosa_local'}


def words(text):
    """Comparable text: no formatting, no line breaks, placeholders open."""
    parts = re.split(r'\{\w+\}|\*\*|(?:^|\n)(?:\d\. |- )?', text)
    return [part.strip() for part in parts if len(part.strip()) > 3]


def read_notice(ha, screenshots, screen, key):
    """Open one notice from the list and check that the whole text is on the page."""
    viewport, language, dark = screen
    dialog = Dialog(ha, screenshots, viewport, language, path='/config/repairs', dark=dark)
    texts = TEXTS[language]['issues'][key]
    label = max(words(texts['title']), key=len)
    dialog.page.locator('ha-list-item-button').filter(has_text=label).first.click()
    expected = texts.get('description') or texts['fix_flow']['step']['confirm']['description']
    dialog.browser.wait_until(lambda: words(expected)[0] in dialog.page.evaluate(NOTICE_TEXT))
    dialog.screenshot('notice_' + key)
    shown = ' '.join(dialog.page.evaluate(NOTICE_TEXT).split())
    for part in words(expected):
        assert ' '.join(part.split()) in shown, (key, part)
    assert '{' not in shown and '**' not in shown
    return dialog


def press_submit(dialog):
    dialog.page.locator('ha-button:visible').filter(has_text=SUBMIT).last.click()
    dialog.page.wait_for_timeout(1500)


# ---- Repairs notices ------------------------------------------------------


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
@pytest.mark.parametrize(
    ('source', 'offset', 'key'),
    [('na', 0, 'device_clock_missing'), ('boot', 3701, 'device_clock_fast'), ('boot', -3701, 'device_clock_slow')],
)
def test_clock_notices(ha, tmp_path, screen, source, offset, key):
    device = ha.device
    device.disconnect()
    device.clock_source, device.clock_offset = source, offset
    device.reconnect()
    ha.wait_until(lambda: key in notices(ha), 30, key)
    read_notice(ha, tmp_path, screen, key).close()
    device.disconnect()
    device.clock_source, device.clock_offset = 'boot', 26.0
    device.reconnect()
    ha.wait_until(lambda: not notices(ha), 30, 'the notice stayed')


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_unreadable_heating_water_setting(ha, tmp_path, screen):
    path = storage(ha, 'cosa_local_flow')
    # Home Assistant looks for new files only when it starts.
    ha.stop_home_assistant()
    path.write_text(json.dumps({'version': 1, 'minor_version': 1, 'key': path.name, 'data': {'mode': '?'}}), 'utf-8')
    path.chmod(0o600)
    ha.start_home_assistant()
    ha.wait_until(lambda: 'flow_storage' in notices(ha), 20)
    read_notice(ha, tmp_path, screen, 'flow_storage').close()
    ha.wait_device_ready()
    entity = next(
        name for name, state in ha.states().items() if name.startswith('select.') and 'follow' in options(state)
    )
    ha.call_service('select', 'select_option', entity_id=entity, option='follow')
    ha.wait_until(lambda: not notices(ha), 20, 'choosing the setting again did not clear the notice')


def options(state):
    return state['attributes'].get('options') or []


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_file_permissions(ha, tmp_path, screen):
    profile = next((ha.config_dir / '.storage/cosa_local').glob('*/device.json'))
    profile.chmod(0o644)
    reload(ha)
    ha.wait_until(lambda: 'store_permissions' in notices(ha), 20)
    dialog = read_notice(ha, tmp_path, screen, 'store_permissions')
    press_submit(dialog)
    dialog.screenshot('notice_store_permissions_fixed')
    dialog.close()
    ha.wait_until(lambda: not notices(ha), 20, 'the notice stayed')
    assert profile.stat().st_mode & 0o777 == 0o600
    ha.wait_device_ready()


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_date_question_of_the_statistics(ha, tmp_path, screen):
    """The last record is ahead of the clock, as after a wrong date."""
    path = storage(ha, 'cosa_local_stats')
    if not path.exists():
        time.sleep(40)  # the first measurements; a reload starts them again
        reload(ha)  # writes the file
    ha.wait_until(path.exists, 20)
    stored = json.loads(path.read_text('utf-8'))
    ahead = int(time.time() // 3600) * 3600 + 5 * 86400
    reload_with(ha, path, {**stored, 'data': {**stored['data'], 'through': ahead}})
    ha.wait_until(lambda: 'statistics_clock' in notices(ha), 30)
    dialog = read_notice(ha, tmp_path, screen, 'statistics_clock')
    assert datetime.now(ZoneInfo('Europe/Istanbul')).strftime('%Y-%m-%d') in dialog.page.evaluate(NOTICE_TEXT)
    press_submit(dialog)
    dialog.screenshot('notice_statistics_clock_done')
    dialog.close()
    ha.wait_until(lambda: not notices(ha), 20, 'the notice stayed')


def reload_with(ha, path, content):
    """Change a stored file while the entry is not running."""
    for disabled in ('user', None):
        ask(ha, {'type': 'config_entries/disable', 'entry_id': ha.entry_id, 'disabled_by': disabled})
        if disabled:
            time.sleep(2)  # a delayed save of the entry would replace the file
            path.write_text(json.dumps(content), 'utf-8')
            path.chmod(0o600)


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_stopped_listener(ha, tmp_path, screen):
    """The first failure is repaired by itself; the second one is told."""
    for _failure in range(2):
        if 'listener_stopped' not in notices(ha):
            ha.wait_device_ready()
            ha.call_service('e2e_fault', 'break_listener', entry=ha.entry_id)
            time.sleep(4)
    assert 'listener_stopped' in notices(ha)
    read_notice(ha, tmp_path, screen, 'listener_stopped').close()
    reload(ha)
    ha.wait_until(lambda: not notices(ha), 20, 'the notice stayed')
    ha.wait_device_ready()


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_cosas_own_sensor_as_outdoor_source(ha, tmp_path, screen):
    """Refused in the form; an older choice is pointed out and can be replaced."""
    viewport, language, dark = screen
    own = next(
        name
        for name, state in ha.states().items()
        if name.startswith('sensor.cosa') and state['attributes'].get('device_class') == 'temperature'
    )
    ha.stop_home_assistant()
    path = ha.config_dir / '.storage/core.config_entries'
    entries = json.loads(path.read_text('utf-8'))
    for entry in entries['data']['entries']:
        if entry['entry_id'] == ha.entry_id:
            entry['options']['outdoor_entity'] = own
    path.write_text(json.dumps(entries), 'utf-8')
    ha.start_home_assistant()
    ha.wait_device_ready()  # the entry works as before
    assert 'outdoor_own_source' in notices(ha)
    read_notice(ha, tmp_path, screen, 'outdoor_own_source').close()

    dialog = Dialog(ha, tmp_path, viewport, language, dark=dark)
    dialog.open_option(ha, 'outdoor')
    message = dialog.options['error']['own_outdoor_source']
    assert message in dialog.text()
    dialog.screenshot('outdoor_own')
    dialog.submit()
    assert message in dialog.text()  # not accepted again
    dialog.root.locator('ha-entity-picker').click()
    dialog.page.wait_for_timeout(1000)
    dialog.screenshot('outdoor_picker')
    dialog.close()
    answer = ha.options_flow({'next_step_id': 'outdoor'}, {'outdoor_entity': 'sensor.outdoor_temperature'})
    assert answer['type'] == 'create_entry', answer
    ha.wait_until(lambda: not notices(ha), 20, 'the notice stayed')


# ---- permission to connect ------------------------------------------------


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_permission_to_connect_expires(ha, tmp_path, screen):
    viewport, language, dark = screen
    ha.wait_device_ready()
    ha.device.disconnect()
    dialog = Dialog(ha, tmp_path, viewport, language, dark=dark)
    dialog.open_configure()
    dialog.choose_option('pair')
    dialog.wait_step('step-flow-form')
    dialog.root.locator('ha-checkbox').click()
    dialog.submit()
    wait_text(dialog, dialog.options['progress']['wait_pairing'])
    assert pairing_open(ha)
    wait_text(dialog, dialog.options['step']['not_connected']['title'], 40)
    dialog.screenshot('permission_expired')
    ha.wait_until(lambda: not pairing_open(ha), 30, 'the permission did not end')
    # Another device is refused now, the one known from before still connects.
    known = ha.device
    other = SyntheticDevice(ha.host, ha.device_ip, known.identity)
    other.start()
    time.sleep(4)
    assert not other.connected
    other.stop()
    known.reconnect()
    ha.wait_device_ready()
    dialog.close()


# ---- setup from a startup file, Wi-Fi errors, all dialogs -------------------


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_setup_from_a_startup_file(tmp_path, screen):
    viewport, language, dark = screen
    with start_instance(device=False, language=language) as ha:
        content = startup_file()
        path = ha.config_dir / 'cosa_bootstrap.json'
        path.write_text(content, 'utf-8')
        dialog = Dialog(ha, tmp_path, viewport, language, dark=dark)
        dialog.open_setup('device')
        dialog.field(1).fill(ha.host)
        dialog.field(2).fill(ha.device_ip)
        dialog.screenshot('file_1_form')
        dialog.submit()
        steps, errors = dialog.options['step'], dialog.options['error']
        wait_text(dialog, steps['connect']['title'])
        dialog.screenshot('file_2_connect')
        device = ha.create_device()
        device.serial = 'SYNTHETIC'  # as in the file
        assert device.identity == Identity(**identity_in(content))  # the one from the file, not a new one
        ha.entry_id = ha.api('GET', '/api/config/config_entries/entry?domain=cosa_local')[0]['entry_id']

        dialog.choose_option('native')
        dialog.wait_step('step-flow-form')
        with WifiSetup(ha, 'Ev ağı', 'secret-word', accepts=False) as cosa:
            fill_wifi(dialog)
            dialog.submit()
            wait_text(dialog, errors['native_configure_failed'], 60)
            assert errors['retype_password'] in dialog.text()
            dialog.screenshot('file_3_password_again')
            before = len(cosa.requests)
            dialog.root.locator('ha-checkbox').last.click()
            dialog.submit()  # without typing it
            assert errors['password_missing'] in dialog.text() and len(cosa.requests) == before
            dialog.screenshot('file_4_password_missing')
        with WifiSetup(ha, 'Ev ağı', 'secret-word'):
            fill_wifi(dialog)
            dialog.submit()
            wait_text(dialog, dialog.options['progress']['wait_device'], 60)
            device.start()
            wait_text(dialog, plain(dialog.options['abort']['connected']))
            dialog.screenshot('file_5_connected')
        dialog.finish()
        dialog.close()
        ha.wait_device_ready()
        assert notices(ha) == {'bootstrap_file_left'}
        dialog = read_notice(ha, tmp_path, screen, 'bootstrap_file_left')
        press_submit(dialog)
        dialog.close()
        assert not path.exists() and not notices(ha)
        ha.restart_home_assistant()
        ha.wait_device_ready()  # nothing needed the file


def identity_in(content):
    messages = json.loads(content)['messages']
    return {
        'endpoint': messages['config']['topic'].rpartition('/')[2],
        'receiver': messages['subscription']['topic'].rpartition('/')[2],
        'node': messages['nodeSetup']['payload']['node']['id'],
    }


@pytest.mark.parametrize('screen', SCREENS, ids=['desktop-tr', 'phone-en-dark'])
def test_every_dialog_shows_its_texts(ha, tmp_path, screen):
    viewport, language, dark = screen
    dialog = Dialog(ha, tmp_path, viewport, language, dark=dark)

    def check(texts, name):
        dialog.screenshot('dialog_' + name)
        shown = ' '.join(dialog.text().split())
        for part in [*words(texts['title']), *words(texts['description']), *texts.get('data', {}).values()]:
            assert ' '.join(part.split()) in shown, (name, part)
        for help_text in texts.get('data_description', {}).values():
            assert words(help_text)[0] in shown, (name, help_text)
        assert '{' not in shown and '**' not in shown
        dialog.browser.open('/config/integrations/integration/cosa_local')

    dialog.page.locator('ha-config-entry-row').first.wait_for()
    for name in ('fresh', 'device'):
        dialog.open_setup(name)
        check(dialog.setup['step'][name], 'setup_' + name)
    for name in ('native', 'pair', 'services', 'outdoor', 'gas', 'flow', 'control', 'history'):
        dialog.open_option(ha, name)
        check(dialog.options['step'][name], 'option_' + name)
    dialog.close()
