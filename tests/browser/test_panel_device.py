"""The Device tab: settings, the advice for the boiler, and the state in words."""

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import DESKTOP, FULL, PHONE, TABS, commands, tab  # noqa: E402
from playwright.sync_api import expect  # noqa: E402


def device(open_panel, setup=FULL, language='tr', size=DESKTOP, now=None):
    page = open_panel(size, setup=setup, language=language, now=now)
    tab(page, 'device')
    return page


@pytest.mark.parametrize(
    ('language', 'state', 'text'),
    [
        ('tr', 'waiting', 'Öneri hazırlanıyor.'),
        ('en', 'waiting', 'The recommendation is being prepared.'),
        ('tr', 'no_outdoor', 'Öneri için dış sıcaklık gerekiyor.'),
        ('en', 'no_outdoor', 'The recommendation needs the outdoor temperature.'),
    ],
)
def test_a_missing_recommendation_says_what_is_missing(open_panel, language, state, text):
    page = device(open_panel, FULL + f"flow=null;flowStatus='{state}';", language)
    expect(page.locator('.flowAdvice')).to_contain_text(text)
    expect(page.locator('#boiler-settings')).to_have_count(1 if state == 'no_outdoor' else 0)


def test_an_older_backend_shows_no_empty_card(open_panel):
    page = device(open_panel, FULL + 'flow=null;flowStatus=undefined;')
    expect(page.locator('.flowAdvice')).to_have_count(0)


def test_following_the_advice_only_notes_it(open_panel):
    page = device(open_panel)
    expect(page.locator('#boiler-hint')).to_have_text('Kombiyi 48 °C’ye düşürebilirsiniz.')
    page.locator('#boiler-followed').click()
    expect(page.locator('#dialog')).to_contain_text('kombiye bir şey gönderilmez')
    page.locator('#dialog-cancel').click()
    assert page.evaluate("requests.filter(r=>r.type==='service').length") == 0
    page.locator('#boiler-followed').click()
    page.locator('#dialog-ok').click()
    page.wait_for_function("requests.some(r=>r.type==='service')")
    assert page.evaluate("requests.filter(r=>r.type==='service').map(r=>r.call)") == [
        ['number', 'set_value', {'entity_id': 'number.boiler', 'value': 48}]
    ]
    assert commands(page) == []


def test_daily_things_first_and_technical_things_folded(open_panel):
    page = device(open_panel)
    expect(page.locator('.deviceInformation')).to_contain_text('Orta')  # the signal in words
    technical = page.locator('details', has_text='Teknik ayrıntılar')
    expect(technical.get_by_text('dBm')).to_be_hidden()
    page.locator('summary', has_text='Teknik ayrıntılar').click()
    for text in ('−63 dBm', '3 gün 4 sa', '0,6 sn', '1.4.2 / 2.0.8'):
        expect(technical.get_by_text(text, exact=True)).to_be_visible()


def test_settings_are_offered_only_while_the_thermostat_answers(open_panel):
    page = device(open_panel, FULL + "online=false;health.problem='disconnected';health.problem_at=1766480000;")
    expect(page.locator('#no-device h2')).to_have_text('Termostata ulaşılamıyor')
    expect(page.locator('#window-detection, #window-duration, #pid-edit')).to_have_count(0)
    expect(page.locator('#dial-step')).to_be_enabled()  # belongs to this screen, not to the thermostat


# ---- C21, C22 for the whole panel


@pytest.mark.parametrize(
    ('language', 'wanted', 'foreign'),
    [
        ('tr', {'general': '22,0', 'statistics': '%27', 'device': '47,6 °C'}, ['22.0', '27%', '47.6']),
        ('en', {'general': '22.0', 'statistics': '27%', 'device': '47.6 °C'}, ['22,0', '%27', '47,6']),
    ],
)
def test_numbers_follow_the_language(open_panel, language, wanted, foreign):
    page = open_panel(setup=FULL, language=language)
    for name, text in wanted.items():
        tab(page, name)
        if name == 'device':
            page.locator('summary', has_text='Teknik' if language == 'tr' else 'Technical').click()
        expect(page.locator('main')).to_contain_text(text)
        shown = page.locator('main').inner_text()
        assert [value for value in foreign if value in shown] == []


@pytest.mark.parametrize('size', [DESKTOP, PHONE], ids=['desktop', 'phone'])
def test_tab_reaches_every_control_in_reading_order(open_panel, size):
    """The timetable counts as one stop: the arrow keys move inside."""
    page = open_panel(size, setup=FULL)
    for name in TABS:
        tab(page, name)
        page.wait_for_function('!ui().busy&&!ui().stats.isReading')
        wanted = page.evaluate("""() => {const all = [...ui().shadowRoot.querySelectorAll('button, select, input, summary, a[href], [tabindex="0"]')]
          .filter(e => !e.disabled && e.tabIndex >= 0 && e.checkVisibility() && !e.closest('dialog'));
          all[0].focus(); return all.length;}""")
        reached = []
        page.keyboard.press('Shift+Tab')  # before the first one
        for _ in range(wanted + 5):
            page.keyboard.press('Tab')
            focused = page.evaluate("""() => {const e = ui().shadowRoot.activeElement; if (!e) return null;
              const shown = getComputedStyle(e);
              if (shown.outlineStyle === 'none' || !parseFloat(shown.outlineWidth)) throw Error('no visible focus on ' + (e.id || e.className));
              return [...ui().shadowRoot.querySelectorAll('*')].indexOf(e);}""")
            if focused is None or focused in reached:
                break
            reached.append(focused)
        assert len(reached) == wanted, name
        assert reached == sorted(reached), name


def test_no_line_above_the_only_setting(open_panel):
    page = device(open_panel, FULL + 'online=false;')
    assert page.locator('.panelPrefs').evaluate('e=>getComputedStyle(e).borderTopWidth') == '0px'


# ---- a boiler entity is written by Home Assistant, or the boiler is set by hand

WRITTEN = FULL + 'delete flow.manual;delete flow.boiler_set;flow.advice=null;flow.recommended=47.6;'


@pytest.mark.parametrize(
    ('language', 'plan', 'now', 'next_write'),
    [
        ('tr', '{boiler_now:52,next_write_at:1782220800}', '52 °C', 'Kombiye yazılacak: 16:20'),
        ('en', '{boiler_now:52,next_write_at:1782220800}', '52 °C', 'Next write to the boiler: 16:20'),
        (
            'tr',
            '{boiler_now:47.5,next_write_at:null}',
            '47,5 °C',
            'Kombideki değer öneriye uygun, yazılacak bir şey yok.',
        ),
        ('tr', '{boiler_now:null,next_write_at:null}', '—', None),
        ('tr', '{boiler_now:52,next_write_at:null}', '52 °C', None),  # an open window, for example
    ],
)
def test_the_boiler_entity_shows_its_value_and_the_next_write(open_panel, language, plan, now, next_write):
    page = device(open_panel, WRITTEN + f'Object.assign(flow,{plan});', language, now='2026-06-23T13:12:00Z')
    expect(page.locator('#boiler-now b')).to_have_text(now)
    if next_write:
        expect(page.locator('#boiler-next')).to_have_text(next_write)
    else:
        expect(page.locator('#boiler-next')).to_have_count(0)


def test_an_older_backend_does_not_tell_the_value_of_the_boiler_entity(open_panel):
    page = device(open_panel, WRITTEN)
    expect(page.locator('.flowAdvice')).to_contain_text('47,6 °C')
    expect(page.locator('#boiler-now, #boiler-next')).to_have_count(0)


def test_a_value_that_is_good_enough_is_the_reason_for_the_recommendation(open_panel):
    """The recommendation keeps a value that covers the week, so it can follow the one that the user enters."""
    page = device(
        open_panel,
        FULL
        + """Object.assign(flow,{manual:50,boiler_set:46,advice:'raise'});fakeHass.callService=async(d,s,{value})=>{
          Object.assign(flow,value>=47?{manual:value,boiler_set:value,advice:null}:{boiler_set:value});};""",
    )
    expect(page.locator('#boiler-hint')).to_have_text('Kombiyi 50 °C’ye çıkarın.')
    page.locator('#boiler-inc').click()
    expect(page.locator('.flowAdvice .fact').first).to_contain_text('47 °C')
    expect(page.locator('#boiler-hint')).to_have_text('Kombideki 47 °C bu hafta için yeterli, değiştirmeniz gerekmez.')
