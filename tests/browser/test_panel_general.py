"""The Overview tab: the dial, the choice of program or profile, and what stands there without a thermostat."""

import json
import math
from pathlib import Path

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import DESKTOP, FULL, PHONE, TABS, commands, paint, poll, scrolled, status, swipe, tab  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

TRANSLATIONS = Path(__file__).resolve().parents[2] / 'custom_components/cosa_local/translations'


def targets(page):
    """Every target temperature that was sent."""
    return page.evaluate("requests.filter(r=>r.operation==='manual_target').map(r=>r.value)")


def point(page, value):
    """Where ``value`` is on the dial: 270 degrees from the bottom left, 5 to 32 °C."""
    box = page.locator('#target-dial').bounding_box()
    angle = math.radians(135 + 270 * (value - 5) / 27)
    radius = box['width'] * 112 / 264
    return (
        box['x'] + box['width'] / 2 + radius * math.cos(angle),
        box['y'] + box['height'] / 2 + radius * math.sin(angle),
    )


def drag(page, start, *stops, release=True):
    page.mouse.move(*point(page, start))
    page.mouse.down()
    for stop in stops:
        page.mouse.move(*point(page, stop), steps=4)
    if release:
        page.mouse.up()


# ---- the dial


def test_drag_sends_one_command_on_release(page):
    drag(page, 22, 25, 19, 20.5, release=False)
    expect(page.locator('.target')).to_have_text('20,5°')
    expect(page.locator('#target-dial')).to_have_attribute('aria-valuenow', '20.5')
    page.wait_for_timeout(1000)  # longer than the pause after which + and − send
    assert commands(page) == []
    page.mouse.up()
    page.wait_for_function('requests.some(r=>r.operation)')
    page.wait_for_timeout(1000)
    assert targets(page) == [20.5]
    assert commands(page) == ['manual_target']


def test_drag_back_to_the_start_sends_nothing(page):
    drag(page, 22, 25, 22)
    page.wait_for_timeout(1000)
    assert commands(page) == []


def test_drag_stops_at_the_ends_and_does_not_jump_over_the_gap(page):
    drag(page, 22, 27, 32)
    page.wait_for_function('requests.some(r=>r.operation)&&!ui().busy')
    assert targets(page) == [32]
    drag(page, 32, 5)  # the shortest way crosses the gap at the bottom
    page.wait_for_timeout(1000)
    assert all(value > 25 for value in targets(page))


def test_escape_cancels_a_drag(page):
    drag(page, 22, 26, release=False)
    expect(page.locator('.target')).to_have_text('26,0°')
    page.keyboard.press('Escape')
    expect(page.locator('.target')).to_have_text('22,0°')
    page.mouse.move(*point(page, 28), steps=3)
    page.mouse.up()
    page.wait_for_timeout(1000)
    expect(page.locator('.target')).to_have_text('22,0°')
    assert commands(page) == []


def test_reading_pauses_while_dragging_and_goes_on_afterwards(page):
    drag(page, 22, 24, release=False)
    reads = page.evaluate("sent('program/get').length")
    poll(page)
    assert page.evaluate("sent('program/get').length") == reads
    page.keyboard.press('Escape')
    page.mouse.up()
    poll(page)
    assert page.evaluate("sent('program/get').length") == reads + 1


def test_reading_goes_on_when_the_dial_disappears_under_the_finger(page):
    """A read that was already on its way can find the thermostat gone."""
    page.evaluate(
        "()=>{const get=fakeHass.callWS;fakeHass.callWS=async m=>{const a=await get(m);if(m.type.endsWith('/get'))await pause(500);return a;};}"
    )
    page.evaluate('online=false;void ui().poll()')
    drag(page, 22, 24, release=False)
    expect(page.locator('#no-device')).to_be_visible()
    page.mouse.up()
    page.evaluate('online=true')
    poll(page)
    expect(page.locator('.target')).to_have_text('22,0°')
    assert commands(page) == []


def test_a_finger_beside_the_handle_scrolls_and_changes_nothing(open_panel):
    page = open_panel({**PHONE, 'viewport': {'width': 390, 'height': 500}})
    before = scrolled(page)
    swipe(page, 5, -110, '.dialText .muted')
    assert scrolled(page) > before + 50
    page.wait_for_timeout(1000)
    assert commands(page) == []


def test_the_handle_follows_a_finger(open_panel):
    page = open_panel(PHONE)
    client = page.context.new_cdp_session(page)
    before = scrolled(page)

    def touch(kind, *points):
        client.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y} for x, y in points]})

    touch('touchStart', point(page, 22))
    for value in (23, 24, 25):
        touch('touchMove', point(page, value))
    touch('touchEnd')
    page.wait_for_function('requests.some(r=>r.operation)&&!ui().busy')
    assert targets(page) == [25]
    assert scrolled(page) == before


@pytest.mark.parametrize(
    ('keys', 'wanted'),
    [
        (['ArrowUp'], 22.1),
        (['ArrowRight', 'ArrowRight'], 22.2),
        (['ArrowDown'], 21.9),
        (['ArrowLeft'], 21.9),
        (['PageUp'], 23),
        (['PageDown', 'PageDown', 'ArrowUp'], 20.1),
    ],
)
def test_the_dial_works_with_the_keyboard(page, keys, wanted):
    page.locator('#target-dial').focus()
    for key in keys:
        page.keyboard.press(key)
    assert commands(page) == []
    page.wait_for_function('requests.some(r=>r.operation)&&!ui().busy')
    assert targets(page) == [wanted]
    assert page.evaluate('ui().shadowRoot.activeElement.id') == 'target-dial'


def test_escape_takes_a_key_press_back(page):
    page.locator('#target-dial').focus()
    page.keyboard.press('ArrowUp')
    expect(page.locator('.target')).to_have_text('22,1°')
    page.keyboard.press('Escape')
    expect(page.locator('.target')).to_have_text('22,0°')
    page.wait_for_timeout(1000)
    assert commands(page) == []


@pytest.mark.parametrize(
    ('language', 'name', 'value'),
    [('tr', 'Hedef sıcaklık', '22,0 °C, Evde'), ('en', 'Target temperature', '22.0 °C, Home')],
)
def test_a_screen_reader_knows_the_dial_as_a_slider(open_panel, language, name, value):
    page = open_panel(language=language)
    dial = page.get_by_role('slider', name=name)
    for attribute, wanted in {
        'aria-valuemin': '5',
        'aria-valuemax': '32',
        'aria-valuenow': '22',
        'aria-valuetext': value,
    }.items():
        expect(dial).to_have_attribute(attribute, wanted)


@pytest.mark.parametrize('setup', ["mode='ventilation';", 'pending=true;'])
def test_a_locked_dial_does_nothing(open_panel, setup):
    page = open_panel(setup=setup)
    expect(page.locator('.dialHandle')).to_have_count(0)
    expect(page.locator('#target-dial')).to_have_attribute('aria-disabled', 'true')
    drag(page, 22, 25)
    page.locator('#target-dial').press('ArrowUp')
    page.wait_for_timeout(1000)
    assert commands(page) == []


@pytest.mark.parametrize(
    ('setup', 'text'),
    [
        ("mode='schedule';", 'Sıcaklığı değiştirirseniz haftalık program durur ve Özel profil kullanılır.'),
        ("mode='manual';option='home';", 'Sıcaklığı değiştirirseniz Özel profile geçilir.'),
        ("mode='manual';option='custom';", None),
        (
            "mode='schedule';rows[6]='5'.repeat(96);option='home';",
            'Evde sıcaklığını kalıcı olarak değiştirir. Bu profili kullanan bütün saatler etkilenir.',
        ),
    ],
)
def test_the_hint_tells_what_a_new_target_does(open_panel, setup, text):
    page = open_panel(setup=setup)
    hint = page.locator('.targetEffect')
    if text is None:
        expect(hint).to_have_count(0)
    else:
        expect(hint).to_have_text(text)


# ---- questions


@pytest.mark.parametrize('leave', ['#dialog-cancel', 'Escape'])
def test_a_question_without_a_yes_changes_nothing_and_gives_the_focus_back(open_panel, leave):
    page = open_panel(setup='stats={available:true,series:[],valid:0,heat:0,size_bytes:1};')
    tab(page, 'statistics')
    page.locator('summary', has_text='Kayıtları indir ya da sil').click()
    page.locator('#stats-clear').focus()
    page.keyboard.press('Enter')
    expect(page.get_by_role('dialog', name='Bu cihazın bütün istatistikleri silinsin mi?')).to_be_visible()
    assert page.evaluate('ui().shadowRoot.activeElement.id') == 'dialog-cancel'  # Enter by habit deletes nothing
    page.keyboard.press('Tab')
    page.keyboard.press('Tab')
    assert page.evaluate('ui().shadowRoot.activeElement?.closest("dialog")?.id ?? "outside the page"') in (
        'dialog',
        'outside the page',
    )
    page.keyboard.press(leave) if leave == 'Escape' else page.locator(leave).click()
    expect(page.locator('#dialog')).to_have_count(0)
    assert page.evaluate('ui().shadowRoot.activeElement.id') == 'stats-clear'
    assert page.evaluate("sent('statistics/clear').length") == 0


# ---- waiting and trying again


def test_a_long_wait_says_what_it_is_waiting_for(page):
    page.evaluate('slow=7000')
    page.locator('#ventilation').click()
    expect(status(page)).to_have_text('Gönderiliyor…')
    expect(status(page)).to_have_text('Termostatın onayı bekleniyor · 5 sn', timeout=6500)
    expect(page.get_by_role('status').first).to_have_text(
        'Termostatın onayı bekleniyor.'
    )  # a screen reader hears it once
    page.wait_for_function('!ui().busy')
    assert commands(page) == ['ventilation_on']


@pytest.mark.parametrize(
    ('code', 'offered'),
    [
        ('stale', True),
        ('cosa_unavailable', True),
        ('unconfirmed', False),
        ('internal_error', False),
        ('not_loaded', False),
    ],
)
def test_trying_again_is_offered_only_when_nothing_was_sent(page, code, offered):
    page.evaluate('code=>{refuse=code}', code)
    page.locator('#profile-sleep').click()
    expect(status(page)).to_have_class('status error')
    expect(page.locator('#status-retry')).to_have_count(1 if offered else 0)
    page.wait_for_timeout(1500)
    poll(page)
    assert commands(page) == ['manual']  # nothing is sent by itself
    if offered:
        page.locator('#status-retry').click()
        expect(page.locator('#profile-sleep')).to_have_attribute('aria-checked', 'true')
        assert commands(page) == ['manual', 'manual']


def test_a_command_that_may_have_arrived_is_only_checked(page):
    page.evaluate('losesReply=true')
    page.locator('#profile-sleep').click()
    expect(page.locator('#resync-here')).to_have_text('Termostattan doğrula')
    expect(page.locator('#status-retry')).to_have_count(0)
    expect(page.locator('#resync')).to_have_count(0)  # one box, one button


# ---- the mode and an open window


@pytest.mark.parametrize(
    ('language', 'names'),
    [
        ('tr', ['Haftalık program', 'Evde', 'Uyku', 'Dışarıda', 'Özel']),
        ('en', ['Weekly program', 'Home', 'Sleep', 'Away', 'Custom']),
    ],
)
def test_one_choice_of_five(open_panel, language, names):
    page = open_panel(setup="mode='schedule';", language=language)
    options = page.get_by_role('radiogroup').get_by_role('radio')
    assert options.locator('b').all_inner_texts() == names
    expect(page.locator('[role=radio][aria-checked=true]')).to_have_count(1)
    page.locator('#profile-away').click()
    expect(page.locator('#profile-away')).to_have_attribute('aria-checked', 'true')
    expect(page.locator('[role=radio][aria-checked=true]')).to_have_count(1)
    assert commands(page) == ['manual']


@pytest.mark.parametrize(
    ('language', 'title', 'state'),
    [
        ('tr', 'Açık pencere algılandı, ısıtma durdu', 'Pencere açık, ısıtmıyor'),
        ('en', 'Open window detected, heating stopped', 'Window open, not heating'),
    ],
)
def test_an_open_window_is_explained(open_panel, language, title, state):
    page = open_panel(
        language=language,
        setup="""const read=fakeHass.callWS;fakeHass.callWS=async m=>{const a=await read(m);
      if(a.control){a.control.window_detected=true;a.control.capabilities.normal=false;a.control.capabilities.manual_target=false;}return a;};""",
    )
    expect(page.locator('#windowOpen b')).to_have_text(title)
    expect(page.locator('.heatingLine')).to_have_text(state)
    expect(page.locator('[role=radio]:enabled')).to_have_count(0)


# ---- without a thermostat


@pytest.mark.parametrize(
    ('language', 'title', 'folder'),
    [('tr', 'Cosa henüz bağlanmadı', 'tr.json'), ('en', 'The Cosa has not connected yet', 'en.json')],
)
def test_a_new_thermostat_is_told_how_to_connect(open_panel, language, title, folder):
    page = open_panel(setup=FULL + 'online=false;health.connected_at=null;', language=language)
    card = page.locator('#no-device')
    expect(card.locator('h2')).to_have_text(title)
    menu = json.loads((TRANSLATIONS / folder).read_text(encoding='utf-8'))['options']['step']['init_waiting'][
        'menu_options'
    ]
    quoted = card.inner_text().split('“')[1].split('”')[0]
    assert quoted in menu.values(), 'the text must name the option as Home Assistant shows it'
    expect(page.locator('#open-settings')).to_have_attribute('href', '/config/integrations/integration/cosa_local')
    page.evaluate('online=true;health.connected_at=1766480000')
    page.locator('#device-retry').click()
    expect(page.locator('#target-dial')).to_be_visible()


def test_a_lost_thermostat_says_since_when(open_panel):
    page = open_panel(setup=FULL + "online=false;health.problem='disconnected';health.problem_at=1766480000;")
    card = page.locator('#no-device')
    expect(card.locator('h2')).to_have_text('Termostata ulaşılamıyor')
    expect(card).to_contain_text('Bağlantı kesildi: 23 Ara 11:53.')
    expect(page.locator('#open-settings')).to_have_count(0)
    expect(page.get_by_role('slider')).to_have_count(0)


# ---- remembered choices


def test_choices_are_remembered_in_this_browser(open_panel):
    page = open_panel(setup=FULL)
    tab(page, 'device')
    page.locator('#dial-step').select_option('0.5')
    tab(page, 'statistics')
    page.locator('#stats-30').click()
    page.locator('#tolerance-1').click()
    page.reload()
    expect(page.locator('#stats-30')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#tolerance-1')).to_have_attribute('aria-pressed', 'true')
    page.wait_for_function("sent('statistics').length")
    assert page.evaluate("sent('statistics').map(r=>[r.days,r.tolerance])") == [[30, 1]]
    tab(page, 'device')
    expect(page.locator('#dial-step')).to_have_value('0.5')
    tab(page, 'general')
    page.locator('#target-inc').click()
    expect(page.locator('.target')).to_have_text('22,5°')
    assert page.evaluate("requests.filter(r=>JSON.stringify(r).includes('dialStep')).length") == 0


def test_a_damaged_or_foreign_choice_is_ignored(open_panel):
    for kept in (
        "{user:'fixture-user',dialStep:7,period:'never',tolerance:null}",
        "{user:'somebody',dialStep:1,period:30,tolerance:1}",
    ):
        page = open_panel(setup=f"localStorage.setItem('cosa-local:prefs',JSON.stringify({kept}));" + FULL)
        assert page.evaluate('[ui().dialStep,ui().stats.period,ui().stats.tolerance]') == [0.1, 7, 0.5]


def test_colours_follow_the_theme_without_reloading(open_panel):
    page = open_panel(DESKTOP)
    page.evaluate("ui().hass={...fakeHass,themes:{darkMode:true},language:'en'}")
    expect(page.locator('cosa-local-panel')).to_have_class('dark')
    expect(page.locator('#tab-general')).to_contain_text('Overview')


@pytest.mark.parametrize('language', ['tr', 'en'])
def test_the_panel_names_options_as_home_assistant_shows_them(open_panel, language):
    page = open_panel(language=language)
    translation = json.loads((TRANSLATIONS / f'{language}.json').read_text(encoding='utf-8'))
    menu = translation['options']['step']['init_waiting']['menu_options']
    for text, option in (
        ('ui().t.pending.cannotAsk', translation['selector']['legacy_action']['options']['approve_startup']),
        ('ui().t.noDevice.firstTime', menu['native']),
        ('ui().t.boiler.noOutdoor', menu['outdoor']),
    ):
        assert f'“{option}”' in page.evaluate(text)


def test_a_message_does_not_touch_the_profiles(page):
    page.evaluate("refuse='stale'")
    page.locator('#profile-sleep').click()
    message, buttons = status(page).bounding_box(), page.locator('.profileButtons').bounding_box()
    assert message['y'] - (buttons['y'] + buttons['height']) >= 8


@pytest.mark.parametrize('name', TABS)
def test_every_tab_explains_a_lost_thermostat_once(open_panel, name):
    page = open_panel(setup=FULL + 'online=false;')
    tab(page, name)
    expect(page.locator('main').get_by_text('Termostata ulaşılamıyor', exact=True)).to_have_count(1)
    expect(page.locator('main')).not_to_contain_text('alınamadı')
    assert page.locator('.notice, .status, #no-device').count() == 1


@pytest.mark.parametrize('language', ['tr', 'en'])
def test_a_draft_is_said_to_be_kept_while_offline(open_panel, language):
    page = open_panel(setup=FULL, language=language)
    paint(page)
    page.evaluate('online=false')
    poll(page)
    expect(page.locator('#no-device')).to_contain_text(
        'Taslağınız duruyor.' if language == 'tr' else 'Your draft is kept.'
    )


def test_an_open_window_is_the_reason_in_every_tab(open_panel):
    """The thermostat reports ventilation as its mode while a window is open."""
    page = open_panel(
        setup="""mode='ventilation';const read=fakeHass.callWS;fakeHass.callWS=async m=>{const a=await read(m);
      if(a.control)a.control.window_detected=true;return a;};"""
    )
    expect(page.locator('.modeNote')).to_have_text('Pencere kapanınca yeniden seçebilirsiniz.')
    tab(page, 'device')
    expect(page.locator('.deviceBanner .bannerTitle')).to_have_text('Açık pencere algılandı')
