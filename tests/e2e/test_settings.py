"""Settings in Home Assistant's own dialogs: setup, Configure and Repairs.

The dialog leaves out empty fields and draws the options itself, so these paths
are clicked in the real page; the REST API alone would not show their errors.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
import json
import re
from zoneinfo import ZoneInfo

import pytest

from custom_components.cosa_local.protocol_core.bootstrap import BOOTSTRAP_FORMAT, fresh_template

from .harness import NETWORK, REPOSITORY, start_instance
from .wifi import WifiSetup

INTEGRATION_PAGE = '/config/integrations/integration/cosa_local'
SETUP_MENU = ('fresh', 'device')
# An own address for entries added by a test; the harness starts at .11.
SECOND_HOST = NETWORK + '10'
SCREENS = [('desktop', 'tr'), ('desktop', 'en'), ('phone', 'tr'), ('phone', 'en')]
SUBMIT = re.compile(r'^\s*(Gönder|Submit)\s*$')
ADD_DEVICE = re.compile(r'^\s*(Cihaz ekle|Add device)\s*$')
CLOSE = re.compile(r'^\s*(Bitir|Finish|Kapat|Close)\s*$')

TEXTS = {
    language: json.loads(
        (REPOSITORY / 'custom_components/cosa_local/translations' / f'{language}.json').read_text('utf-8')
    )
    for language in ('tr', 'en')
}

CONNECTED = "() => Boolean(document.querySelector('home-assistant')?.hass?.connected)"
VISIBLE_TEXT = r"""root => {
  const texts = [];
  const visit = node => {
    if (node.nodeType === Node.TEXT_NODE) { if (node.textContent.trim()) texts.push(node.textContent.trim()); return; }
    if (['STYLE', 'SCRIPT', 'TEMPLATE'].includes(node.nodeName)) return;
    if (node.nodeType === Node.ELEMENT_NODE && getComputedStyle(node).display === 'none') return;
    if (node.nodeName === 'SLOT' && node.assignedNodes().length) { node.assignedNodes().forEach(visit); return; }
    (node.shadowRoot || node).childNodes.forEach(visit);
  };
  visit(root);
  return texts.join('\n');
}"""

ICON_WIDTHS = r"""() => {
  const widths = [];
  const visit = root => root.querySelectorAll('*').forEach(node => {
    if (node.nodeName === 'IMG' && node.src.includes('/cosa_local/')) widths.push(node.naturalWidth);
    if (node.shadowRoot) visit(node.shadowRoot);
  });
  visit(document);
  return widths;
}"""


@pytest.fixture(scope='module')
def ha():
    with start_instance(history=True) as instance:
        yield instance


class Dialog:
    """One of Home Assistant's step-by-step dialogs on the integration page."""

    def __init__(self, ha, screenshots, viewport, language, path=INTEGRATION_PAGE, dark=False):
        self.browser = ha.open_browser(viewport=viewport, language=language, path=path, dark=dark)
        self.page = self.browser.page
        self.browser.wait_until(lambda: self.page.evaluate(CONNECTED), timeout=30)
        self.root = self.page.locator('dialog-data-entry-flow')
        self.screenshots, self.name = screenshots, f'{viewport}_{language}'
        self.setup = TEXTS[language]['config']
        self.options = TEXTS[language]['options']

    def screenshot(self, name):
        self.page.wait_for_timeout(600)  # the opening animation
        self.page.screenshot(path=str(self.screenshots / f'{name}_{self.name}.png'))

    def wait_step(self, tag):
        self.root.locator(tag).wait_for()
        self.page.wait_for_timeout(300)  # the fields are filled one frame later

    def choose(self, number):
        self.root.locator('step-flow-menu').locator('ha-list-item-button').nth(number).click()

    def choose_option(self, name):
        """By its name: the order depends on the connection."""
        label = self.options['step']['init_ready']['menu_options'][name]
        self.root.locator('step-flow-menu').locator('ha-list-item-button').filter(has_text=label).click()

    def open_configure(self):
        row = self.page.locator('ha-config-entry-row').first
        row.wait_for()
        row.locator('ha-icon-button[slot=end]').first.click()
        self.wait_step('step-flow-menu')

    def open_option(self, ha, name):
        self.open_configure()
        self.choose_option(name)
        self.wait_step('step-flow-form')

    def open_setup(self, name):
        self.page.get_by_text(ADD_DEVICE).first.click()
        self.wait_step('step-flow-menu')
        self.choose(SETUP_MENU.index(name))
        self.wait_step('step-flow-form')

    def text(self):
        return self.root.evaluate(VISIBLE_TEXT)

    def field(self, number):
        return self.root.locator('input:not([type=checkbox]):not([type=radio])').nth(number)

    def submit(self):
        self.root.locator('ha-button').filter(has_text=SUBMIT).click()
        self.page.wait_for_timeout(1500)

    def finish(self):
        self.root.locator('ha-button').filter(has_text=CLOSE).last.click()
        self.wait_closed()

    def wait_closed(self):
        self.root.locator('css=:is(step-flow-form, step-flow-menu, step-flow-create-entry)').wait_for(state='detached')
        self.page.wait_for_timeout(500)

    def close(self):
        self.browser.close()


@pytest.fixture(params=SCREENS, ids='-'.join)
def dialog(ha, request, tmp_path):
    opened = Dialog(ha, tmp_path, *request.param)
    yield opened
    opened.close()


def stored_options(ha):
    """Options as Home Assistant keeps them; it writes the file a second later."""
    entries = json.loads((ha.config_dir / '.storage/core.config_entries').read_text('utf-8'))['data']['entries']
    return next(entry['options'] for entry in entries if entry['entry_id'] == ha.entry_id)


def device_profiles(ha):
    return [
        json.loads(path.read_text('utf-8')) for path in (ha.config_dir / '.storage/cosa_local').glob('*/device.json')
    ]


# ---- statistics and storage (A48) -----------------------------------------


def selected(dialog):
    """The options shown as selected, read from what is drawn."""
    options = dialog.root.locator('ha-radio-option')
    return [
        options.nth(i).inner_text().strip()
        for i in range(options.count())
        if options.nth(i).get_attribute('aria-checked') == 'true'
    ]


def test_recording_interval_and_retention_show_the_selection(ha, dialog):
    words = {'tr': ('dakika', 'gün', 'Sınırsız'), 'en': ('minutes', 'days', 'No limit')}[dialog.name.split('_')[1]]
    before = stored_options(ha)
    dialog.open_option(ha, 'history')
    dialog.screenshot('history_open')
    assert selected(dialog) == [
        f'{before.get("history_minutes", 15)} {words[0]}',
        f'{days} {words[1]}' if (days := before.get('history_days', 367)) < 367 else words[2],
    ]
    dialog.root.get_by_text(f'60 {words[0]}', exact=True).click()
    dialog.root.get_by_text(f'180 {words[1]}', exact=True).click()
    dialog.screenshot('history_clicked')
    assert selected(dialog) == [f'60 {words[0]}', f'180 {words[1]}']


def set_history(ha, minutes, days):
    """Choose without the browser; longer retention is never asked about."""
    stored = stored_options(ha)
    if (stored.get('history_minutes', 15), stored.get('history_days', 36500)) == (minutes, days):
        return
    answer = ha.options_flow(
        {'next_step_id': 'history'},
        {'history_enabled': True, 'history_outdoor': True, 'history_minutes': str(minutes), 'history_days': str(days)},
    )
    assert answer['type'] == 'create_entry'


def hours_stored(ha, dialog):
    answer = dialog.browser.call_ws(
        {'type': 'cosa_local/statistics', 'entry_id': ha.entry_id, 'days': 365, 'tolerance': 0.5}
    )
    return answer['hours_stored']


def shorten(ha, dialog, days):
    """Up to the confirmation question; returns its text."""
    dialog.open_option(ha, 'history')
    dialog.root.get_by_text(re.compile(rf'^\s*{days} (gün|days)\s*$')).click()
    dialog.submit()
    dialog.wait_step('step-flow-menu')
    return dialog.text()


@pytest.mark.parametrize(('screen', 'days'), [(('desktop', 'tr'), 30), (('phone', 'en'), 7)])
def test_shorter_retention_asks_before_deleting(ha, tmp_path, screen, days):
    dialog = Dialog(ha, tmp_path, *screen)
    set_history(ha, 15, 36500)
    dialog.browser.wait_until(lambda: stored_options(ha).get('history_days', 36500) == 36500)
    before = hours_stored(ha, dialog)

    question = shorten(ha, dialog, days)
    dialog.screenshot('history_question')
    first_kept = datetime.now(ZoneInfo('Europe/Istanbul')) - timedelta(days=days)
    assert first_kept.strftime('%Y-%m-%d') in question

    dialog.root.locator('ha-icon-button[slot=headerNavigationIcon]').click()  # closing it changes nothing
    dialog.wait_closed()
    dialog.page.wait_for_timeout(2500)
    assert (stored_options(ha).get('history_days', 36500), hours_stored(ha, dialog)) == (36500, before)

    shorten(ha, dialog, days)
    dialog.choose(1)  # back to the form, which keeps the choice
    dialog.wait_step('step-flow-form')
    assert selected(dialog)[1].startswith(f'{days} ')
    assert hours_stored(ha, dialog) == before

    dialog.submit()
    dialog.wait_step('step-flow-menu')
    dialog.choose(0)
    dialog.page.wait_for_timeout(1000)
    dialog.screenshot('history_saved')
    dialog.finish()
    dialog.browser.wait_until(lambda: stored_options(ha).get('history_days') == days)
    dialog.browser.wait_until(lambda: hours_stored(ha, dialog) <= days * 24 + 1)
    dialog.close()


def test_no_question_when_nothing_is_deleted(ha, tmp_path):
    dialog = Dialog(ha, tmp_path, 'desktop', 'en')
    set_history(ha, 15, 36500)
    before = hours_stored(ha, dialog)
    dialog.open_option(ha, 'history')
    dialog.root.get_by_text('180 days', exact=True).click()
    dialog.submit()
    dialog.finish()  # no other step in between
    dialog.browser.wait_until(lambda: stored_options(ha).get('history_days') == 180)
    assert hours_stored(ha, dialog) == before
    dialog.close()


# ---- Cosa address in "Local services" (A50) -------------------------------


def service_clients(ha):
    return next(profile['services']['clients'] for profile in device_profiles(ha) if profile['host'] == ha.host)


def test_device_address_can_be_cleared(ha, dialog):
    assert service_clients(ha) == [ha.device_ip]
    dialog.open_option(ha, 'services')
    dialog.screenshot('services_open')
    assert dialog.field(0).input_value() == ha.device_ip
    dialog.field(0).fill('')
    dialog.submit()
    dialog.finish()
    dialog.browser.wait_until(lambda: service_clients(ha) == [])
    ha.wait_device_ready()  # the paired device needs no address

    dialog.open_option(ha, 'services')
    dialog.screenshot('services_cleared')
    assert dialog.field(0).input_value() == ''
    dialog.field(0).fill('abc')
    dialog.submit()
    assert dialog.field(0).input_value() == 'abc'  # what was typed, not the stored value
    dialog.field(0).fill(ha.device_ip)
    dialog.submit()
    dialog.finish()
    dialog.browser.wait_until(lambda: service_clients(ha) == [ha.device_ip])
    ha.wait_device_ready()


# ---- Cosa address in the setup forms (A51) --------------------------------


def startup_file():
    """Content of a synthetic startup file; every call is another device."""
    template = fresh_template('Europe/Istanbul', '02:00:00:00:00:02')
    template['nodeSetup']['node'].update(macAddress='02:00:00:00:00:01', serialNo='SYNTHETIC')
    control = '/endpoint/' + template['identity']['endpoint']
    topics = {
        'config': control,
        'nodeSetup': control,
        'subscription': '/subscription/' + template['identity']['receiver'],
    }
    return json.dumps(
        {
            'format': BOOTSTRAP_FORMAT,
            'messages': {
                name: {'topic': topic, 'payload': template[name], 'payload_b64': ''} for name, topic in topics.items()
            },
        }
    )


@contextmanager
def only_for_this_test(ha):
    """Entries and startup files added inside are removed again."""
    listing = '/api/config/config_entries/entry'
    known = {entry['entry_id'] for entry in ha.api('GET', listing)}
    try:
        yield
    finally:
        for entry in ha.api('GET', listing):
            if entry['entry_id'] not in known:
                ha.api('DELETE', f'{listing}/{entry["entry_id"]}')
        (ha.config_dir / 'cosa_bootstrap.json').unlink(missing_ok=True)


@pytest.mark.parametrize('form', SETUP_MENU)
def test_mistyped_device_address_can_be_corrected_and_cleared(ha, dialog, form):
    host = 0 if form == 'fresh' else 1  # the startup file name comes first
    address = host + 1
    with only_for_this_test(ha):
        (ha.config_dir / 'cosa_bootstrap.json').write_text(startup_file(), 'utf-8')
        dialog.open_setup(form)
        dialog.field(host).fill(SECOND_HOST)
        for typed in ('abc', '10.77.0'):
            dialog.field(address).fill(typed)
            dialog.submit()
            assert dialog.field(address).input_value() == typed
            assert dialog.field(host).input_value() == SECOND_HOST
        dialog.screenshot(f'setup_{form}_mistyped')
        dialog.field(address).fill('')
        dialog.submit()
        dialog.screenshot(f'setup_{form}_cleared')
        assert dialog.root.locator('step-flow-form').count() == 0
        assert [
            profile['services']['clients'] for profile in device_profiles(ha) if profile['host'] == SECOND_HOST
        ] == [[]]


def test_network_check_keeps_what_was_typed(ha, tmp_path):
    dialog = Dialog(ha, tmp_path, 'phone', 'tr')
    dialog.page.get_by_text('Cihaz ekle').first.click()
    dialog.wait_step('step-flow-menu')
    dialog.choose(3)
    dialog.wait_step('step-flow-form')
    dialog.field(0).fill(ha.host)
    dialog.field(1).fill('abc')
    dialog.submit()
    assert (dialog.field(0).input_value(), dialog.field(1).input_value()) == (ha.host, 'abc')
    dialog.field(1).fill('')
    dialog.submit()
    dialog.wait_step('step-flow-menu')  # the result
    dialog.close()


# ---- startup file notice in Repairs (A49) ---------------------------------


def bootstrap_notices(dialog):
    issues = dialog.browser.call_ws({'type': 'repairs/list_issues'})['issues']
    return [issue['issue_id'] for issue in issues if issue['issue_id'].startswith('bootstrap_file_')]


@pytest.mark.parametrize('screen', [('desktop', 'tr'), ('phone', 'en')])
def test_only_the_imported_startup_file_is_offered_for_deletion(ha, tmp_path, screen):
    path = ha.config_dir / 'cosa_bootstrap.json'
    dialog = Dialog(ha, tmp_path, *screen, path='/config/repairs')

    def reload(entry_id):
        ha.api('POST', f'/api/config/config_entries/entry/{entry_id}/reload')

    def open_notice():
        dialog.browser.open('/config/repairs')
        dialog.page.locator('ha-list-item-button').filter(has_text='cosa_bootstrap.json').click()
        dialog.page.locator('step-flow-form').wait_for()
        dialog.page.wait_for_timeout(300)

    def submit():
        dialog.page.locator('ha-button:visible').filter(has_text=SUBMIT).last.click()
        dialog.page.wait_for_timeout(1500)

    with only_for_this_test(ha):
        path.write_text(startup_file(), 'utf-8')
        reload(ha.entry_id)  # set up without a file: this one is not its own
        assert bootstrap_notices(dialog) == []

        added = ha.config_flow({'next_step_id': 'device'}, {'bootstrap': path.name, 'host': SECOND_HOST})['result'][
            'entry_id'
        ]
        assert bootstrap_notices(dialog) == ['bootstrap_file_' + added]
        open_notice()
        dialog.screenshot('startup_file_offered')
        other = startup_file()
        path.write_text(other, 'utf-8')  # replaced while the question is open
        submit()
        dialog.screenshot('startup_file_replaced')
        assert path.read_text('utf-8') == other
        assert bootstrap_notices(dialog) == []

        ha.api('DELETE', f'/api/config/config_entries/entry/{added}')
        added = ha.config_flow({'next_step_id': 'device'}, {'bootstrap': path.name, 'host': SECOND_HOST})['result'][
            'entry_id'
        ]
        open_notice()
        submit()
        dialog.screenshot('startup_file_deleted')
        assert not path.exists()
        assert bootstrap_notices(dialog) == []
    dialog.close()


# ---- from "Add device" to the connected Cosa (F02, F03, H12) --------------


@pytest.fixture
def new_ha():
    with start_instance(device=False, simulation=True) as instance:
        yield instance


def fill_wifi(dialog, *, bssid='AA-BB-CC-DD-EE-FF'):
    for number, value in enumerate(('Ev ağı', 'secret-word', bssid)):
        dialog.field(number).fill(value)
    confirm = dialog.root.locator('ha-checkbox').last
    if confirm.get_attribute('checked') is None:
        confirm.click()


def wait_text(dialog, text, timeout=30):
    dialog.browser.wait_until(lambda: dialog.root.count() and text in dialog.text(), timeout)


def plain(text):
    """The first words before any formatting, as the page shows them."""
    return re.split(r'\*\*|\n', text)[0].strip()


@pytest.mark.parametrize('screen', [('desktop', 'tr'), ('phone', 'en')], ids='-'.join)
def test_one_dialog_leads_to_the_connected_device(new_ha, tmp_path, screen):
    ha = new_ha
    dialog = Dialog(ha, tmp_path, *screen)
    steps, errors = dialog.options['step'], dialog.options['error']
    assert dialog.page.locator('ha-config-entry-row').first.locator('ha-icon-button[slot=end]').count() == 0, (
        'the simulation has nothing to configure (H04)'
    )

    dialog.open_setup('fresh')
    dialog.screenshot('new_1_form')
    dialog.field(0).fill(ha.host)
    dialog.field(1).fill(ha.host)
    dialog.submit()
    assert TEXTS[screen[1]]['config']['error']['own_address'] in dialog.text()  # A14
    dialog.screenshot('new_2_own_address')
    dialog.field(1).fill(ha.device_ip)
    dialog.submit()
    wait_text(dialog, steps['connect']['title'])
    dialog.screenshot('new_3_connect')
    ha.entry_id = next(
        entry['entry_id']
        for entry in ha.api('GET', '/api/config/config_entries/entry?domain=cosa_local')
        if entry['entry_id'] != ha.simulation_entry_id
    )
    device = ha.create_device()

    dialog.choose_option('native')
    dialog.wait_step('step-flow-form')
    dialog.screenshot('new_4_wifi')
    fill_wifi(dialog, bssid='AA-BB-CC')
    dialog.submit()
    assert errors['invalid_bssid'] in dialog.text()
    assert [dialog.field(n).input_value() for n in range(3)] == ['Ev ağı', '', 'AA-BB-CC']
    dialog.screenshot('new_5_wrong_bssid')

    with WifiSetup(ha, 'Ev ağı', 'secret-word', accepts=False):
        fill_wifi(dialog)
        dialog.submit()
        wait_text(dialog, errors['native_configure_failed'], 60)
        dialog.screenshot('new_6_refused')
    with WifiSetup(ha, 'Ev ağı', 'secret-word') as cosa:
        fill_wifi(dialog)
        dialog.submit()
        dialog.screenshot('new_7_sending')
        wait_text(dialog, dialog.options['progress']['wait_device'], 60)
        dialog.screenshot('new_8_waiting')
        assert len(cosa.requests) == 1
        device.start()
        wait_text(dialog, plain(dialog.options['abort']['connected']))
        dialog.screenshot('new_9_connected')
    dialog.finish()
    dialog.close()


def test_page_reload_joins_the_running_wifi_setup(new_ha, tmp_path):
    """A53: the reloaded page started a second attempt, which stopped the first."""
    ha = new_ha
    ha.api('DELETE', f'/api/config/config_entries/entry/{ha.simulation_entry_id}')
    ha.add_device_entry()
    dialog = Dialog(ha, tmp_path, 'desktop', 'en')
    sending = dialog.options['progress']['native_setup']
    with WifiSetup(ha, 'Ev ağı', 'secret-word', answers=False) as cosa:
        dialog.open_configure()
        dialog.choose_option('native')
        dialog.wait_step('step-flow-form')
        fill_wifi(dialog)
        dialog.submit()
        wait_text(dialog, sending)
        dialog.browser.open(INTEGRATION_PAGE)
        dialog.open_configure()
        dialog.choose_option('native')
        wait_text(dialog, sending)
        dialog.screenshot('reload_joined')
        dialog.root.locator('ha-icon-button[slot=headerNavigationIcon]').click()  # closing it stops the attempt
        dialog.page.wait_for_timeout(1000)
        sent = cosa.packets
        dialog.page.wait_for_timeout(2000)
        assert cosa.packets == sent > 0
        assert not pairing_open(ha)
    dialog.close()


def pairing_open(ha):
    return ha.api('GET', f'/api/diagnostics/config_entry/{ha.entry_id}')['data']['pairing_open']


def test_closing_the_page_ends_the_permission_to_connect(new_ha, tmp_path):
    ha = new_ha
    ha.api('DELETE', f'/api/config/config_entries/entry/{ha.simulation_entry_id}')
    ha.add_device_entry()
    dialog = Dialog(ha, tmp_path, 'phone', 'tr')
    dialog.open_configure()
    dialog.choose_option('pair')
    dialog.wait_step('step-flow-form')
    dialog.root.locator('ha-checkbox').click()
    dialog.submit()
    wait_text(dialog, dialog.options['progress']['wait_pairing'])
    dialog.screenshot('pair_wait')
    assert pairing_open(ha)
    dialog.root.locator('ha-icon-button[slot=headerNavigationIcon]').click()
    ha.wait_until(lambda: not pairing_open(ha), 10, 'the permission outlived the dialog')
    dialog.close()


# ---- heating water form (H03, H10) ----------------------------------------


def test_wrong_numbers_are_named_with_their_range(ha, dialog):
    errors = dialog.options['error']
    dialog.open_option(ha, 'flow')
    dialog.screenshot('flow_open')
    dialog.field(0).fill('10')
    dialog.submit()
    assert errors['out_of_range'].format(low=20, high=60) in dialog.text()
    dialog.screenshot('flow_low')
    dialog.field(0).fill('38')
    dialog.root.locator('ha-expansion-panel').first.locator('#summary').click()
    dialog.page.wait_for_timeout(500)
    dialog.screenshot('flow_advanced')
    slope = dialog.root.locator('ha-expansion-panel').first.locator('input[type=number]').nth(3)
    assert slope.input_value() == '1.4'
    slope.fill('9')
    dialog.submit()
    dialog.screenshot('flow_advanced_wrong')
    assert errors['flow_slope_range'] in dialog.text()
    message = dialog.root.locator('ha-alert').first.bounding_box()
    assert 0 < message['y'] < dialog.page.viewport_size['height'] - 100, 'the message must be on the screen'


# ---- icon (H14) -----------------------------------------------------------


def test_home_assistant_serves_the_icon_itself(ha, tmp_path):
    """The internet collection has no picture for this integration, so every page showed a broken one."""
    dialog = Dialog(ha, tmp_path, 'desktop', 'tr')
    dialog.browser.wait_until(lambda: dialog.page.evaluate(ICON_WIDTHS) and all(dialog.page.evaluate(ICON_WIDTHS)))
    dialog.close()
