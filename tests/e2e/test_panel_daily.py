"""Daily use of the panel: messages, lost confirmations, kept drafts, polling.

Every step is a click in the real frontend against the synthetic device.
"""

import pytest

from .device import DEFAULT_PROGRAM, Thermostat
from .harness import PANEL_TABS, start_instance

PROGRAM = [''.join(row) for row in DEFAULT_PROGRAM]
RESTORED = 'Kaydedilmemiş taslağınız geri yüklendi.'


# ---- fixtures and helpers -------------------------------------------------


@pytest.fixture(scope='module')
def ha():
    """The simulation entry gives the panel a device selector."""
    with start_instance(simulation=True, thermostat=Thermostat(mode='manual')) as instance:
        yield instance


@pytest.fixture(autouse=True)
def known_state(ha):
    device = ha.device
    device.set_heating(False)
    device.set_profile('home')
    for profile, value in Thermostat().profiles.items():
        device.set_temperature(profile, value)
    device.set_program(PROGRAM)
    yield
    device.reply_delay, device.on_command = 0.3, None
    device.drop_commands = device.drop_replies = False
    device.disconnect()  # the full report of a new connection releases every lock
    device.reconnect()
    ha.wait_device_ready()


@pytest.fixture
def phone(ha):
    browser = ha.open_browser(viewport='phone')
    yield browser
    browser.close()


def shown(browser, selector):
    """Text of an element, None if it is not there."""
    texts = browser.page.locator(selector).all_inner_texts()  # in one step: it can go at any moment
    return texts[0].strip() if texts else None


def message(browser):
    return shown(browser, '#panelStatus')


def pill(browser):
    return shown(browser, '.localStatus')


def is_enabled(browser, selector):
    element = browser.page.locator(selector)
    return element.count() == 1 and element.is_enabled()


def is_pressed(browser, profile):
    return browser.page.locator(f'#profile-{profile}').get_attribute('aria-checked') == 'true'


def paint(browser, day=5, profile='away'):
    """A draft that changes a whole day."""
    browser.open_tab('program')
    browser.wait_until(lambda: is_enabled(browser, f'#grid-day-{day}'))
    browser.page.click(f'#grid-day-{day}')
    browser.page.click(f'#paint-{profile}')
    assert is_enabled(browser, '#draft-save')


def has_draft(browser):
    return is_enabled(browser, '#draft-save')


def leave_panel(browser):
    """To another Home Assistant page, without a reload."""
    navigate(browser, '/profile')
    browser.wait_until(lambda: browser.panel.count() == 0)


def navigate(browser, path):
    browser.page.evaluate(
        """path => {
      history.pushState(null, '', path);
      window.dispatchEvent(new CustomEvent('location-changed', {detail: {replace: false}}));
    }""",
        path,
    )


def return_to_panel(browser):
    navigate(browser, '/cosa-local')
    browser.page.wait_for_selector('#tab-general')


def lose_confirmation(ha, browser, how, button='#profile-sleep'):
    setattr(ha.device, how, True)
    browser.click(button)
    setattr(ha.device, how, False)


def scroll_top(browser):
    """Scroll position of whatever scrolls the panel in Home Assistant."""
    return browser.panel.evaluate("""panel => {
      let top = 0;
      for (let n = panel; n; n = n.assignedSlot || n.parentNode || n.host) top += n.scrollTop || 0;
      return top;
    }""")


def on_screen(browser, selector):
    box = browser.page.locator(selector).bounding_box()
    return box is not None and box['y'] >= 0 and box['y'] + box['height'] <= browser.page.viewport_size['height']


# ---- A01: messages --------------------------------------------------------


def test_success_stays_at_its_control_and_leaves(ha, browser):
    for tab in PANEL_TABS[1:]:
        browser.open_tab('general')
        browser.page.click('#ventilation')
        browser.wait_until(lambda: message(browser) == 'Cihaz değişikliği doğruladı.')
        browser.open_tab(tab)
        assert message(browser) is None
        assert 'doğruladı' not in browser.text()
    browser.open_tab('general')
    browser.page.click('#ventilation')
    browser.wait_until(lambda: message(browser) == 'Cihaz değişikliği doğruladı.')
    browser.wait_until(lambda: message(browser) is None, timeout=5)


# ---- A05, A09, A21-A24: no confirmation -----------------------------------


def test_lost_command_keeps_the_screen_and_explains_itself(ha, phone):
    phone.page.locator('#profile-sleep').scroll_into_view_if_needed()
    place = scroll_top(phone)
    phone.panel.evaluate("""panel => {
      window.pills = new Set(); window.cards = [];
      new MutationObserver(() => {
        pills.add(panel.shadowRoot.querySelector('.localStatus')?.textContent);
        cards.push(panel.shadowRoot.querySelectorAll('.modeGroup').length);
      }).observe(panel.shadowRoot, {childList: true, subtree: true});
    }""")
    lose_confirmation(ha, phone, 'drop_commands')
    assert message(phone).startswith('Profil değişikliği gönderildi ama termostat onaylamadı')
    assert on_screen(phone, '#panelStatus')
    assert abs(scroll_top(phone) - place) < 250
    assert 'Bağlı değil' not in phone.page.evaluate('[...pills]')
    assert min(phone.page.evaluate('cards')) == 1


def test_lock_is_explained_on_all_tabs(ha, browser):
    lose_confirmation(ha, browser, 'drop_replies')
    for tab in PANEL_TABS:
        browser.open_tab(tab)
        assert 'Bu sürede ayarlar kilitli.' in shown(browser, '#pendingNotice')
        # One box with one button: the message at the control used, on the other tabs the notice.
        assert ('Son ayar doğrulanmadı' in browser.text()) is (tab != 'general')
        here, other = ('#resync-here', '#resync') if tab == 'general' else ('#resync', '#resync-here')
        assert is_enabled(browser, here)
        assert browser.page.locator(other).count() == 0
        assert pill(browser) == 'Onay bekleniyor'


@pytest.mark.parametrize(
    ('how', 'result', 'profile'),
    [
        ('drop_replies', 'Cihaz değişikliği doğruladı.', 'sleep'),
        ('drop_commands', 'Profil değişikliği uygulanmadı', 'home'),
    ],
)
def test_button_releases_the_lock(ha, browser, how, result, profile):
    lose_confirmation(ha, browser, how)
    sent = len(ha.device.commands)
    browser.page.click('#resync-here')
    browser.wait_until(lambda: shown(browser, '#pendingNotice') is None, timeout=30)
    assert (message(browser) or '').startswith(result)
    assert pill(browser) == 'Bağlı'
    assert is_pressed(browser, profile)
    assert ha.device.thermostat.option == profile
    assert len(ha.device.commands) == sent  # nothing is repeated


def test_error_survives_a_lost_connection(ha, browser):
    ha.device.drop_commands = True
    browser.page.click('#profile-sleep')
    ha.device.wait_command(lambda updates: updates.get('option') == 'sleep')
    ha.device.disconnect()
    # One box while the thermostat is away: its card also tells what became of the command.
    browser.wait_until(lambda: 'Termostata ulaşılamıyor' in browser.text(), timeout=20)
    browser.wait_until(lambda: 'Profil değişikliği' in browser.page.locator('#no-device').inner_text(), timeout=20)
    assert pill(browser) == 'Bağlı değil'
    assert not message(browser)
    ha.device.drop_commands = False
    ha.device.reconnect()
    browser.wait_until(lambda: pill(browser) == 'Bağlı', timeout=20)
    assert message(browser).startswith('Profil değişikliği uygulanmadı')


def test_home_assistant_stops_during_a_command(ha, browser):
    ha.device.drop_commands = True
    browser.page.click('#profile-sleep')
    ha.device.wait_command(lambda updates: updates.get('option') == 'sleep')
    ha.stop_home_assistant()
    try:
        browser.wait_until(lambda: (message(browser) or '').startswith('Home Assistant bağlantısı koptu'))
    finally:
        ha.start_home_assistant()


def test_click_after_a_change_at_the_thermostat(ha, browser):
    sent = len(ha.device.commands)
    ha.device.set_profile('away')
    ha.wait_until(lambda: ha.state(ha.climate_entity())['attributes'].get('temperature') == 17.0)
    if is_pressed(browser, 'away'):
        pytest.fail('the panel read the change before the click; the test needs a stale page')
    calls = browser.click('#profile-sleep')
    assert calls[0].answer['error']['code'] == 'stale'
    assert shown(browser, '#panelStatus .statusText') == (
        'Durum bu sırada değişti, komut gönderilmedi. Yeni durumu görüp tekrar deneyin.'
    )
    assert is_pressed(browser, 'away')
    assert len(ha.device.commands) == sent
    browser.click('#profile-sleep')
    assert is_pressed(browser, 'sleep')


# ---- A06, A26: the draft stays --------------------------------------------


def test_draft_survives_another_page_and_a_reload(ha, browser):
    paint(browser)
    leave_panel(browser)
    return_to_panel(browser)
    browser.wait_until(lambda: has_draft(browser))
    assert RESTORED in browser.text()
    assert browser.page.locator('#device-select').input_value() == ha.entry_id
    browser.page.reload()
    browser.page.wait_for_selector('#tab-general')
    browser.wait_until(lambda: has_draft(browser))
    browser.click('#draft-save')
    assert ha.device.thermostat.program[5] == '4' * 96
    assert browser.panel_errors == []


def test_draft_survives_a_restart_of_home_assistant(ha, browser):
    paint(browser)
    ha.restart_home_assistant()
    ha.wait_device_ready(60)
    if browser.panel.count() == 0:
        return_to_panel(browser)
    browser.wait_until(lambda: has_draft(browser), timeout=60)
    assert browser.page.locator('#device-select').input_value() == ha.entry_id
    assert browser.page.locator('#tab-program').get_attribute('aria-selected') == 'true'


# ---- A19, A20: state changes while the user works -------------------------


def test_page_follows_the_device_after_choosing_it(ha, browser):
    browser.page.focus('#device-select')
    browser.select_entry(ha.simulation_entry_id)
    browser.select_entry(ha.entry_id)
    ha.device.set_profile('away')
    browser.wait_until(lambda: is_pressed(browser, 'away'), timeout=8)
    assert browser.panel.evaluate('panel => panel.shadowRoot.activeElement?.id') == 'device-select'


def test_draft_is_not_locked_by_a_profile_change(ha, browser):
    paint(browser)
    ha.device.set_profile('away')
    ha.device.set_temperature('home', 21.5)
    browser.wait_until(lambda: '21,5' in shown(browser, '#legend-home'))
    assert has_draft(browser)
    browser.click('#draft-save')
    assert ha.device.thermostat.program[5] == '4' * 96
    assert message(browser) == 'Program kaydedildi.'


# ---- A25, A42: waiting temperatures ---------------------------------------


def test_target_is_sent_when_leaving_at_once(ha, browser):
    browser.page.click('#target-inc')
    leave_panel(browser)
    ha.device.wait_command(lambda updates: updates.get('customTemperature') == 22.1, timeout=3)


def test_temperature_and_program_are_both_saved(ha, browser):
    paint(browser)
    browser.page.click('#legend-home')
    browser.page.click('#temp-home-inc')
    browser.click('#draft-save')
    assert ha.device.thermostat.profiles['home'] == 22.1
    assert ha.device.thermostat.program[5] == '4' * 96
    assert message(browser) == 'Program kaydedildi.'


# ---- A40: finger on the program -------------------------------------------


@pytest.mark.parametrize('size', [(390, 844), (844, 390)], ids=['portrait', 'landscape'])
def test_finger_on_the_program_scrolls_the_page(phone, size):
    phone.page.set_viewport_size({'width': size[0], 'height': size[1]})
    phone.open_tab('program')
    phone.wait_until(lambda: is_enabled(phone, '#grid-day-2'))
    week, touched = ('.weekBars', '#grid-day-2 .profileBar') if size[0] < 650 else ('.draftGrid', '[data-cell="230"]')
    phone.page.locator(week).evaluate("week => week.scrollIntoView({block: 'center'})")
    before, box = scroll_top(phone), phone.page.locator(touched).bounding_box()
    touch = phone.page.context.new_cdp_session(phone.page)
    for step in range(11):
        point = {'x': box['x'], 'y': box['y'] + 10 - 12 * step}
        touch.send('Input.dispatchTouchEvent', {'type': 'touchMove' if step else 'touchStart', 'touchPoints': [point]})
        phone.page.wait_for_timeout(16)
    touch.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    phone.page.wait_for_timeout(300)
    assert scroll_top(phone) > before + 40
    assert phone.page.locator('[data-cell].selected').count() == 0


# ---- A02, A03, A04, A41: program and Custom profile ------------------------


def test_large_program_is_saved_in_one_step(ha, browser):
    ha.device.set_mode('schedule')  # the running slot changes as well
    browser.wait_until(lambda: browser.page.locator('#mode-schedule').get_attribute('aria-checked') == 'true')
    for day in range(7):
        paint(browser, day, 'away' if day % 2 else 'sleep')
    sent = len(ha.device.commands)
    calls = browser.click('#draft-save')
    assert calls[0].result['result'] == 'confirmed'
    assert calls[0].seconds < 5
    assert len(ha.device.commands) == sent + 1
    assert ha.device.thermostat.program == ['4' * 96 if day % 2 else '3' * 96 for day in range(7)]
    assert message(browser) == 'Program kaydedildi.'


def test_unconfirmed_program_keeps_the_draft(ha, browser):
    paint(browser)
    lose_confirmation(ha, browser, 'drop_replies', '#draft-save')
    assert message(browser).startswith('Program değişikliği gönderildi ama termostat onaylamadı')
    assert browser.page.locator('.cell.changed').count() > 0
    browser.page.click('#resync-here')
    browser.wait_until(lambda: message(browser) == 'Program kaydedildi.', timeout=30)
    assert browser.page.locator('.cell.changed').count() == 0
    assert ha.device.thermostat.program[5] == '4' * 96


def test_program_edited_at_the_thermostat_while_saving(ha, browser):
    paint(browser)
    ha.device.reply_delay = 1.5
    sent = len(ha.device.commands)
    browser.press('#draft-save')
    ha.device.wait_command(lambda updates: 'schedule' in updates, after=sent)
    ha.device.set_program(['5' * 96, *PROGRAM[1:]])
    browser.wait_until(lambda: message(browser) and 'termostatta da değiştirildi' in message(browser))


def test_target_changes_when_the_program_uses_custom(ha, browser):
    ha.device.set_program(['5' * 4 + PROGRAM[0][4:], *PROGRAM[1:]])
    browser.wait_until(lambda: 'Evde sıcaklığını kalıcı olarak değiştirir' in browser.text())
    browser.page.click('#target-inc')
    browser.wait_until(lambda: message(browser) == 'Cihaz değişikliği doğruladı.')
    thermostat = ha.device.thermostat
    assert (thermostat.mode, thermostat.option) == ('manual', 'home')
    assert (thermostat.profiles['home'], thermostat.profiles['custom']) == (22.1, 23.0)
