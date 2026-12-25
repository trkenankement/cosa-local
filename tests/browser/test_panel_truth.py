"""What the panel says stays true: after a lost connection, a change by hand or a restart of Home Assistant."""

import re

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import BY_HA, FULL, PHONE, TABS, commands, paint, poll, status, tab  # noqa: E402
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


# ---- the entry reloads, is switched off, does not start, is renamed or removed


def entry_is(page, state, **more):
    """Home Assistant lists every entry; one that is not loaded cannot be asked for anything."""
    page.evaluate(
        """([state,more])=>{Object.assign(entries[0],{state,disabled:false,reason:null,reason_key:null},more);
      if(!window.lists){window.lists=true;const next=fakeHass.callWS;fakeHass.callWS=async m=>{
        if(m.entry_id&&entries.find(e=>e.entry_id===m.entry_id)?.state!=='loaded')throw {code:'not_found',message:'gone'};
        return next(m);};}
      ui().lastEntryRetry=0;}""",
        [state, more],
    )


def texts(page):
    return page.locator('main').inner_text()


@pytest.mark.parametrize('name', TABS)
@pytest.mark.parametrize(
    ('state', 'more', 'title', 'body'),
    [
        ('not_loaded', {}, 'Cihaz yükleniyor', 'kendiliğinden açılır'),
        ('setup_in_progress', {}, 'Cihaz yükleniyor', 'kendiliğinden açılır'),
        ('not_loaded', {'disabled': True}, 'Bu cihaz devre dışı bırakılmış', 'Etkinleştir'),
        ('setup_retry', {'reason_key': 'port_in_use'}, 'Cihaz başlatılamadı, yeniden deneniyor', '8883 dolu'),
        ('setup_error', {'reason': 'Broken file'}, 'Cihaz başlatılamadı', 'Broken file'),
        ('failed_unload', {}, 'Cihaz başlatılamadı', 'Home Assistant’ı yeniden başlatın'),
    ],
)
def test_one_card_says_why_the_device_is_not_loaded(open_panel, name, state, more, title, body):
    page = open_panel(
        setup="""fakeHass.loadBackendTranslation=async(kind,domain)=>(key)=>
      kind==='exceptions'&&key==='component.'+domain+'.exceptions.port_in_use.message'?'8883 dolu':'';"""
    )
    tab(page, name)
    entry_is(page, state, **more)
    poll(page)
    card = page.locator('#no-device')
    expect(card.locator('h2')).to_have_text(title)
    expect(card).to_contain_text(body)
    expect(page.locator('#open-settings')).to_have_attribute('href', '/config/integrations/integration/cosa_local')
    expect(page.locator('main').locator('.notice, .status, .surface')).to_have_count(1)
    expect(page.locator('.localStatus')).to_have_text('Veri yok')
    expect(page.get_by_role('alert')).to_contain_text(title)
    entry_is(page, 'loaded')
    poll(page)
    expect(card).to_have_count(0)
    expect(page.locator('.localStatus')).to_have_text('Bağlı')


def test_a_short_reload_is_not_worth_a_card_and_keeps_the_draft(page):
    paint(page)
    entry_is(page, 'setup_in_progress')
    page.evaluate('ui().lastEntryRetry=Date.now()')
    poll(page)
    expect(page.locator('#draft-save')).to_be_visible()
    poll(page)
    expect(page.locator('#no-device')).to_contain_text('Taslağınız duruyor.')
    entry_is(page, 'loaded')
    expect(page.locator('#draft-save')).to_be_enabled()  # by itself
    expect(page.locator('[data-cell="200"]')).to_have_class('cell segment away changed')


def test_the_panel_opens_with_a_device_that_does_not_start(open_panel):
    page = open_panel(setup="Object.assign(entries[0],{state:'setup_retry',reason:'Port in use'});")
    expect(page.locator('#no-device h2')).to_have_text('Cihaz başlatılamadı, yeniden deneniyor')
    page.locator('#tab-statistics').click()
    expect(page.locator('#no-device')).to_have_count(1)
    assert page.evaluate("[sent('program/get').length,sent('statistics').length]") == [0, 0]
    page.evaluate("entries[0].state='loaded'")
    page.locator('#device-retry').click()
    expect(page.locator('#stats-7')).to_be_visible()


def test_a_device_that_works_comes_before_one_that_is_switched_off(open_panel):
    page = open_panel(
        setup="""entries=[{entry_id:'off',simulation:false,title:'Ofis',state:'not_loaded',disabled:true},
      {entry_id:'fixture-entry',simulation:false,title:'Salon',state:'loaded',disabled:false}];
      localStorage.setItem('cosa-local:place',JSON.stringify({user:'fixture-user',entry:'off',tab:'general'}));"""
    )
    expect(page.locator('#device-select')).to_have_value('fixture-entry')
    expect(page.locator('#target-dial')).to_be_visible()


def test_the_open_panel_follows_a_new_name_and_a_removed_device(open_panel):
    page = open_panel(setup="entries.push({entry_id:'second',simulation:false,title:'Ofis'});")
    page.evaluate("entries[1].title='Yazlık';ui().lastEntryRetry=0")
    poll(page)
    expect(page.locator('#device-select option')).to_have_text(['Salon', 'Yazlık'])
    page.evaluate('entries.shift();ui().lastEntryRetry=0')
    poll(page)
    expect(page.locator('#device-select')).to_have_count(0)
    expect(page.locator('h1')).to_have_text('Yazlık')
    expect(page.locator('#target-dial')).to_be_visible()
    assert page.evaluate('ui().entry') == 'second'
    page.evaluate('entries.shift();ui().lastEntryRetry=0')
    poll(page)
    expect(page.locator('#target-dial')).to_have_count(0)
    expect(page.locator('main')).to_contain_text('entegrasyonu eklenmemiş')


# ---- one explanation at a time


@pytest.mark.parametrize('mode', ['station', 'auto'])
def test_the_locked_ventilation_says_why_in_another_mode(open_panel, mode):
    page = open_panel(setup=f"mode='{mode}';")
    expect(page.locator('#ventilation')).to_be_disabled()
    expect(page.locator('#ventilationNote')).to_contain_text('haftalık programı ya da bir profili seçin')


@pytest.mark.parametrize(
    ('next_change', 'text'),
    [
        ("{day:0,slot:28,profile:'home'}", 'Sonra haftalık program devam eder.'),
        ('null', 'Sonra önceki ayara dönülür.'),
    ],
)
def test_ventilation_says_what_follows(open_panel, next_change, text):
    page = open_panel(
        setup=f"""mode='ventilation';const plain=fakeHass.callWS;fakeHass.callWS=async m=>{{const a=await plain(m);
        if(a.control)Object.assign(a.control,{{ventilation:true,rollback_at:'2026-12-24T09:00:00Z',next_change:{next_change}}});return a;}};"""
    )
    expect(page.locator('#ventilationNote')).to_contain_text(text)


@pytest.mark.parametrize('end', ['2099-12-25T12:40:23Z', None, 'bad', '2000-01-01T00:00:00Z'])
def test_ventilation_shows_only_a_current_ha_estimate(open_panel, end):
    page = open_panel(
        setup=f"""mode='ventilation';const plain=fakeHass.callWS;fakeHass.callWS=async m=>{{const a=await plain(m);
        if(a.control)Object.assign(a.control,{{ventilation:true,rollback_at:'2099-12-25T12:41:36Z',
        ventilation_estimate:{repr(end) if end else 'null'}}});return a;}};"""
    )
    note = page.locator('#ventilationNote')
    expect(note).to_contain_text('Açık')
    expect(note).not_to_contain_text('15:41')
    if end and end.startswith('2099'):
        expect(note).to_contain_text('tahmini bitiş 15:40:23')
    else:
        expect(note).not_to_contain_text('tahmini bitiş')


def test_an_open_window_has_one_end(open_panel):
    page = open_panel(
        setup="""mode='ventilation';const plain=fakeHass.callWS;fakeHass.callWS=async m=>{const a=await plain(m);
        if(a.control)Object.assign(a.control,{ventilation:true,window_detected:true,rollback_at:'2026-12-24T09:00:00Z'});return a;};"""
    )
    expect(page.locator('#windowOpen')).to_be_visible()
    expect(page.locator('main')).not_to_contain_text('tahmini bitiş')


def test_a_lost_home_assistant_is_not_shown_as_connected(page):
    expect(page.locator('.localStatus')).to_have_text('Bağlı')
    page.evaluate('ui().hass={...fakeHass,connected:false}')
    expect(page.locator('.localStatus')).to_have_text('Home Assistant yok')
    expect(page.locator('.localStatus')).to_have_class('localStatus offline')
    page.evaluate('ui().hass=fakeHass')
    expect(page.locator('.localStatus')).to_have_text('Bağlı')


def test_trying_again_names_the_value(page):
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-sleep').click()
    expect(page.locator('#status-retry')).to_have_text('Yeniden dene: Uyku')
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#target-inc').click()
    expect(page.locator('#status-retry')).to_have_text(re.compile(r'Yeniden dene: \d\d,\d °C'))


@pytest.mark.parametrize('failure', ["refuse='cosa_unavailable'", 'losesReply=true'])
def test_a_thermostat_lost_after_a_click_is_one_box(page, failure):
    page.evaluate(failure + ';')
    page.evaluate(
        '()=>{const run=fakeHass.callWS;fakeHass.callWS=m=>{if(isCommand(m.type))online=false;return run(m);};}'
    )
    page.locator('#profile-sleep').click()
    expect(page.locator('#no-device')).to_be_visible()
    expect(page.locator('#panelStatus, .notice')).to_have_count(0)
    expect(page.locator('#no-device')).to_contain_text(
        'Profil değişikliği ' + ('gönderilemedi' if 'refuse' in failure else 'gönderildi ama termostat onaylamadı')
    )


def test_the_room_stays_inside_the_dial_with_large_letters(open_panel):
    page = open_panel(PHONE, setup=FULL)
    page.evaluate("document.documentElement.style.fontSize='200%'")
    gap = page.evaluate("""()=>{const s=ui().shadowRoot,r=s.querySelector('.roomNow').getBoundingClientRect(),
      d=s.querySelector('.dialText').getBoundingClientRect();return [r.width/d.width,r.height];}""")
    assert gap[0] < 0.58
