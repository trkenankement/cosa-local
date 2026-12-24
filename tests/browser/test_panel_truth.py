"""What the panel says stays true: after a lost connection, a change by hand or a restart of Home Assistant."""

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import BY_HA, commands, poll, status, tab  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

# From now on nothing answers, as after a lost connection. ``applied``: what the thermostat did before.
CUT_LINK = """applied=>{const next=fakeHass.callWS;window.linkIsUp=false;
  fakeHass.callWS=async m=>{
    if(linkIsUp)return next(m);
    if(applied&&isCommand(m.type))await next(m);
    throw {type:'result',success:false,error:{code:3,message:'Connection lost'}};
  };}"""


# ---- the connection to Home Assistant is lost during a command


@pytest.mark.parametrize(
    ('applied', 'answer'), [(True, 'Cihaz değişikliği doğruladı.'), (False, 'Profil değişikliği uygulanmadı')]
)
def test_only_a_new_state_answers_what_became_of_a_command(page, applied, answer):
    page.evaluate(CUT_LINK, applied)
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('uygulandı mı belli değil')
    for _ in range(4):
        poll(page)
        expect(status(page)).to_contain_text('uygulandı mı belli değil')
    page.evaluate('linkIsUp=true')
    poll(page)
    expect(status(page)).to_contain_text(answer)
    assert commands(page).count('manual') == (1 if applied else 0)


# ---- the thermostat is changed by hand afterwards


def change_by_hand(page, change):
    page.evaluate(f"{change};rev='c'.repeat(64)")
    poll(page)


def test_a_profile_change_that_was_not_applied_is_forgotten_after_a_change_by_hand(page):
    page.evaluate(CUT_LINK, False)
    page.locator('#profile-sleep').click()
    page.evaluate('linkIsUp=true')
    poll(page)
    expect(status(page)).to_contain_text('Profil değişikliği uygulanmadı')
    change_by_hand(page, 'duration=45')  # has nothing to do with it
    expect(status(page)).to_contain_text('Profil değişikliği uygulanmadı')
    change_by_hand(page, "option='away'")
    expect(page.locator('#profile-away')).to_have_attribute('aria-checked', 'true')
    expect(status(page)).to_have_count(0)


@pytest.mark.parametrize('change', ["option='away'", "mode='schedule'", 'profiles.custom=19'])
def test_half_a_target_change_is_forgotten_after_a_change_by_hand(page, change):
    page.evaluate("""()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{
      if(m.operation!=='manual_target')return next(m);
      profiles.custom=m.value;rev='d'.repeat(64);throw {code:'unconfirmed',message:'half'};};}""")
    page.locator('#target-inc').click()
    expect(status(page)).to_contain_text('ama termostat bu profile geçmedi')
    poll(page)
    expect(status(page)).to_contain_text('ama termostat bu profile geçmedi')
    change_by_hand(page, change)
    expect(status(page)).to_have_count(0)


# ---- Home Assistant runs the weekly program: the thermostat itself reports "manual"


SLEEP_ALL_WEEK_BUT = "rows=Array.from({length:7},()=>'3'.repeat(96));rows[%d]='2'.repeat(96);"
IN_THE_AFTERNOON = {
    'now': '2026-12-23T12:20:00Z'
}  # 15:20 in Istanbul, a Wednesday; the fixture has "away" from 9 to 17


def panel_run_by_ha(open_panel, option, language='tr', rows=''):
    page = open_panel(
        setup=f"{BY_HA}option='{option}';hold={str(option == 'custom').lower()};{rows}",
        language=language,
        **IN_THE_AFTERNOON,
    )
    expect(page.locator('#mode-schedule')).to_be_visible()
    return page


@pytest.mark.parametrize(
    ('language', 'note', 'hint', 'profile', 'choose'),
    [
        (
            'tr',
            'Şimdi Dışarıda · sonraki: 17:00 Evde Home Assistant yürütüyor',
            'Sıcaklığı değiştirirseniz Özel profil kullanılır; haftalık program sıradaki saatinde devam eder: 17:00.',
            '17,0 °C · şimdi',
            'ya da elle seçin; haftalık program sıradaki saatinde devam eder (17:00):',
        ),
        (
            'en',
            'Now Away · next: 17:00 Home Run by Home Assistant',
            'If you change the temperature, the Custom preset is used; the weekly program continues at its next change: 17:00.',
            '17.0 °C · now',
            'or choose by hand; the weekly program continues at its next change (17:00):',
        ),
    ],
)
def test_a_program_run_by_home_assistant_is_shown_as_running(open_panel, language, note, hint, profile, choose):
    page = panel_run_by_ha(open_panel, 'away', language)
    program = page.locator('#mode-schedule')
    expect(program).to_have_attribute('aria-checked', 'true')
    expect(page.locator('[role=radio][aria-checked=true]')).to_have_count(1)
    assert ' '.join(program.locator('.muted').all_inner_texts()) == note
    expect(page.locator('#profile-away .muted')).to_have_text(profile)
    expect(page.locator('.targetEffect')).to_have_text(hint)
    expect(page.locator('.modeNote')).to_have_text(choose)
    program.click()
    assert commands(page) == []  # it runs already
    tab(page, 'program')
    runs = 'programı Home Assistant yürütüyor' if language == 'tr' else 'Home Assistant runs the program'
    expect(page.locator('.programMeta')).to_contain_text(runs)


def test_a_profile_chosen_by_hand_lasts_until_the_next_change_of_the_program(open_panel):
    page = panel_run_by_ha(open_panel, 'custom')
    expect(page.locator('#profile-custom')).to_have_attribute('aria-checked', 'true')
    expect(page.locator('#mode-schedule')).to_have_attribute('aria-checked', 'false')
    expect(page.locator('.modeNote')).to_have_text(
        'Elle seçildi. Haftalık program sıradaki saatinde devam eder: 17:00.'
    )
    expect(page.locator('.targetEffect')).to_have_text(
        'Bu hedef, haftalık programın sıradaki saatine kadar geçerlidir: 17:00.'
    )
    page.locator('#mode-schedule').click()  # back to the program now: Home Assistant keeps running it
    expect(page.locator('#mode-schedule')).to_have_attribute('aria-checked', 'true')
    assert page.evaluate("sent('control').map(r=>[r.operation,r.profile??null])") == [['schedule', None]]


def test_the_day_is_named_when_the_program_continues_later(open_panel):
    page = panel_run_by_ha(open_panel, 'custom', rows=SLEEP_ALL_WEEK_BUT % 6)
    expect(page.locator('.modeNote')).to_have_text(
        'Elle seçildi. Haftalık program sıradaki saatinde devam eder: Paz 00:00.'
    )


def test_a_program_without_changes_does_not_promise_a_time(open_panel):
    page = panel_run_by_ha(open_panel, 'custom', rows="rows=Array(7).fill('3'.repeat(96));")
    expect(page.locator('.modeNote')).to_have_text('Elle seçildi. Devam ettirmek için “Haftalık program”ı seçin.')
    expect(page.locator('.targetEffect')).to_have_count(0)


def test_ventilation_during_a_program_run_by_home_assistant(open_panel):
    page = panel_run_by_ha(open_panel, 'away', rows="mode='ventilation';")
    expect(page.locator('#mode-schedule')).to_have_attribute('aria-checked', 'false')
    expect(page.locator('.modeNote')).to_contain_text('Havalandırma')


def test_a_lost_return_to_the_program_of_home_assistant_is_recognized(open_panel):
    page = panel_run_by_ha(open_panel, 'custom')
    page.evaluate(CUT_LINK, True)
    page.locator('#mode-schedule').click()
    expect(status(page)).to_contain_text('uygulandı mı belli değil')
    page.evaluate('linkIsUp=true')
    poll(page)
    expect(status(page)).to_have_text('Cihaz değişikliği doğruladı.')
