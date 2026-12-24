"""What the panel tells the user, and what it keeps, in daily use.

Runs the panel in Chromium against the in-memory backend of test_weekly_panel,
extended with the error codes and the resync command of the real backend.
"""
import os

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from playwright.sync_api import expect, sync_playwright  # noqa: E402

import test_weekly_panel as base  # noqa: E402

ORIGIN = 'http://panel.test/'  # answered below, no network; sessionStorage needs an origin
BACKEND = '''
window.refuse=null;          // error code of the next command; nothing is applied
window.losesReply=false;     // the command is sent, its confirmation never arrives
window.slow=0;               // milliseconds until a command is answered
window.afterResync=()=>{};   // what the thermostat turns out to have done
window.offlineReads=1;       // reads without data while it reconnects
window.resyncKnown=true;
window.resyncAnswers=true;
window.entries=[{entry_id:'fixture-entry',simulation:false,title:'Salon'}];
const answer=fakeHass.callWS;let reconnecting=0;
const pause=ms=>new Promise(done=>setTimeout(done,ms));
const isCommand=type=>['cosa_local/control','cosa_local/program/draft'].includes(type);
fakeHass.callWS=async msg=>{
  if(msg.type==='cosa_local/entries'){requests.push(structuredClone(msg));return structuredClone(entries);}
  if(msg.type==='cosa_local/resync'){
    requests.push(structuredClone(msg));
    if(!resyncKnown)throw {code:'unknown_command',message:'Unknown command.'};
    if(!pending)throw {code:'not_needed',message:'Nothing is unconfirmed'};
    if(resyncAnswers)reconnecting=offlineReads+1;
    return {result:'reconnecting'};
  }
  if(msg.type==='cosa_local/program/get'&&reconnecting){
    reconnecting--;online=reconnecting===0;
    if(online){pending=false;afterResync();rev='e'.repeat(64);}
  }
  if(isCommand(msg.type)){
    if(slow)await pause(slow);
    if(refuse||losesReply)requests.push(structuredClone(msg));
    if(refuse){const code=refuse;refuse=null;throw {code,message:'refused'};}
    if(losesReply){
      losesReply=false;pending=true;
      if(msg.type.endsWith('/draft'))return {result:'interrupted',confirmed:0,requested:4,pending:true,conflict:false};
      throw {code:'unconfirmed',message:'no confirmation'};
    }
  }
  const result=await answer(msg);
  if(msg.type==='cosa_local/program/get')result.simulation=false;
  return result;
};
window.ui=()=>document.querySelector('cosa-local-panel');
window.sent=type=>requests.filter(r=>r.type==='cosa_local/'+type);
window.mount=()=>{const el=document.createElement('cosa-local-panel');el.hass=window.fakeHass;document.body.append(el);};
'''
PAGE = '''<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;font-family:Arial,sans-serif"><script>%s</script><script>%s</script>
<script type="module">%s
mount();</script></body></html>'''
DESKTOP = {'viewport': {'width': 1280, 'height': 900}}
PHONE = {'viewport': {'width': 390, 'height': 700}, 'is_mobile': True, 'has_touch': True}
LANDSCAPE = {'viewport': {'width': 844, 'height': 390}, 'is_mobile': True, 'has_touch': True}
TABS = ('general', 'program', 'statistics', 'device')
STALE = 'Durum bu sırada değişti, komut gönderilmedi. Yeni durumu görüp tekrar deneyin.'


@pytest.fixture(scope='module')
def chromium():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get('COSA_TEST_CHROMIUM') or None,
                                             args=['--no-sandbox'])
        yield browser
        browser.close()


@pytest.fixture
def open_panel(chromium):
    """Opens the panel; ``setup`` is JavaScript that runs before it, on every load."""
    contexts, errors = [], []

    def open_page(options=DESKTOP, setup='', language='tr'):
        context = chromium.new_context(**options)
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(4000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        script = f"{BACKEND}\nfakeHass.language='{language}';\n{setup}"
        body = PAGE % (base.FIXTURE, script, base.MODULE.read_text(encoding='utf-8'))
        page.route('**/*', lambda route: route.fulfill(content_type='text/html; charset=utf-8', body=body))
        page.goto(ORIGIN)
        page.wait_for_selector('#tab-general')
        page.wait_for_function('!ui()._busy')
        return page
    yield open_page
    for context in contexts:
        context.close()
    assert errors == []


@pytest.fixture
def page(open_panel):
    return open_panel()


def tab(page, name):
    page.locator('#tab-' + name).click()


def status(page):
    return page.locator('#panelStatus')


def poll(page):
    page.evaluate('ui().poll()')


def commands(page):
    return page.evaluate("requests.filter(r=>isCommand(r.type)).map(r=>r.operation||'draft')")


def paint(page, cell=200, profile='away'):
    """One changed slot in the program draft."""
    tab(page, 'program')
    page.locator(f'[data-cell="{cell}"]').dispatch_event('click')
    page.locator(f'[data-paint="{profile}"]').click()
    expect(page.locator('#draft-save')).to_be_enabled()


def save(page):
    page.once('dialog', lambda dialog: dialog.accept())
    page.locator('#draft-save').click()


def in_view(page, locator):
    box = locator.bounding_box()
    return box is not None and box['y'] >= 0 and box['y'] + box['height'] <= page.viewport_size['height']


def scrolled(page):
    return page.evaluate('document.scrollingElement.scrollTop')


# ---- A01: success is short and stays where it belongs ----------------------

def test_success_is_next_to_the_control_and_leaves(page):
    page.locator('#profile-sleep').click()
    expect(status(page)).to_have_text('Cihaz değişikliği doğruladı.')
    assert status(page).evaluate("e=>e.previousElementSibling.classList.contains('profileButtons')")
    expect(page.get_by_role('status')).to_have_text('Cihaz değişikliği doğruladı.')
    page.wait_for_timeout(1500)
    expect(status(page)).to_be_visible()
    expect(status(page)).to_have_count(0, timeout=2500)
    expect(page.get_by_role('status')).to_have_text('')


def test_mode_button_shows_the_result_at_the_mode_card(page):
    page.locator('#mode-schedule').click()
    expect(status(page)).to_be_visible()
    page.locator('#mode-manual').click()
    page.wait_for_function("mode==='manual'&&!ui()._busy")
    assert status(page).evaluate("e=>e.previousElementSibling.classList.contains('modeCard')")


def test_success_never_appears_on_another_tab(page):
    for name in TABS[1:]:
        tab(page, 'general')
        page.locator('#ventilation').click()
        expect(status(page)).to_be_visible()
        tab(page, name)
        expect(status(page)).to_have_count(0)
        tab(page, 'general')
        expect(status(page)).to_have_count(0)


def test_success_of_a_slow_command_is_not_shown_on_the_next_tab(page):
    page.evaluate('slow=400')
    page.locator('#profile-sleep').click()
    tab(page, 'device')
    page.wait_for_function("option==='sleep'&&!ui()._busy")
    expect(status(page)).to_have_count(0)


def test_success_leaves_when_the_state_changes_again(page):
    page.locator('#profile-sleep').click()
    expect(status(page)).to_be_visible()
    page.evaluate("option='away';rev='c'.repeat(64)")
    poll(page)
    expect(page.locator('#profile-away')).to_have_attribute('aria-pressed', 'true')
    expect(status(page)).to_have_count(0, timeout=500)


def test_device_change_removes_the_message(open_panel):
    page = open_panel(setup="entries.push({entry_id:'second',simulation:false,title:'Ofis'});")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_be_visible()
    page.locator('.entrySelector select').select_option('second')
    expect(status(page)).to_have_count(0, timeout=1000)


def test_error_stays_on_every_tab_until_closed(page):
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('Profil değişikliği gönderilemedi')
    page.wait_for_timeout(3500)
    for name in TABS:
        tab(page, name)
        expect(status(page)).to_contain_text('Profil değişikliği gönderilemedi')
    page.get_by_role('button', name='Mesajı kapat', exact=True).click()
    expect(status(page)).to_have_count(0)
    expect(page.get_by_role('alert')).to_have_text('')


def test_error_leaves_with_the_next_successful_command(page):
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-sleep').click()
    expect(page.get_by_role('alert')).to_contain_text('Profil değişikliği')
    page.locator('#ventilation').click()
    expect(status(page)).to_have_text('Cihaz değişikliği doğruladı.')


def test_error_leaves_when_the_wanted_state_is_there(page):
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('gönderilemedi')
    page.evaluate("option='sleep';rev='c'.repeat(64)")
    poll(page)
    expect(status(page)).to_have_count(0)


# ---- A09, A21, A24, A29: errors --------------------------------------------

OPERATIONS = {
    'manual_target': {'value': 21}, 'manual': {'profile': 'away'}, 'schedule': {}, 'ventilation_on': {},
    'ventilation_off': {}, 'temperature': {'profile': 'home', 'value': 21}, 'window_detection': {'enabled': False},
    'window_duration': {'minutes': 45}, 'pid_window': {'low': .2, 'high': .5},
}


@pytest.mark.parametrize('language', ['tr', 'en'])
def test_each_operation_and_code_has_its_own_text(open_panel, language):
    page = open_panel(language=language)
    texts = {}
    for code in ('stale', 'unconfirmed', 'cosa_unavailable'):
        for operation, parameters in OPERATIONS.items():
            texts[code, operation] = page.evaluate('''async([code,operation,parameters])=>{
              refuse=code;await ui().control(operation,parameters);
              return ui().shadowRoot.querySelector('#panelStatus').textContent;
            }''', [code, operation, parameters])
    print(texts)
    assert len({text for (code, _), text in texts.items() if code == 'stale'}) == 1
    assert len({text for (code, _), text in texts.items() if code != 'stale'}) == 2 * len(OPERATIONS)
    assert not any(' program' in text.lower() for (_, operation), text in texts.items() if operation != 'schedule')


def test_stale_command_shows_the_new_state_and_is_not_repeated(page):
    page.evaluate("option='away';rev='c'.repeat(64);refuse='stale'")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_have_text(STALE)
    expect(page.locator('#profile-away')).to_have_attribute('aria-pressed', 'true')
    assert commands(page) == ['manual']


def test_failed_command_keeps_the_cards_and_the_place(open_panel):
    page = open_panel(PHONE)
    page.locator('#profile-sleep').scroll_into_view_if_needed()
    before = scrolled(page)
    assert before > 0
    page.evaluate('''()=>{refuse='cosa_unavailable';window.pills=new Set();window.heights=[];
      new MutationObserver(()=>{const root=ui().shadowRoot;pills.add(root.querySelector('.localStatus')?.textContent);
        heights.push(root.querySelectorAll('.profileButtons').length);}).observe(ui().shadowRoot,{childList:true,subtree:true});}''')
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('gönderilemedi')
    assert page.evaluate('[...pills]') == ['Yerel']
    assert page.evaluate('Math.min(...heights)') == 1
    assert in_view(page, status(page))
    assert abs(scrolled(page) - before) < 200


def test_failed_read_after_a_command_does_not_claim_a_lost_device(page):
    page.evaluate('''()=>{refuse='cosa_unavailable';const get=fakeHass.callWS;
      fakeHass.callWS=async m=>{if(m.type==='cosa_local/program/get')throw {code:'timeout'};return get(m);};}''')
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('gönderilemedi')
    expect(page.locator('.localStatus')).to_have_text('Yerel')
    expect(page.locator('.profileButtons')).to_have_count(1)
    for _ in range(3):
        poll(page)
    expect(page.locator('.localStatus')).to_have_text('Veri yok')


def test_error_is_scrolled_into_view_on_a_phone(open_panel):
    page = open_panel(PHONE)
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-custom').evaluate("e=>e.scrollIntoView({block:'end'})")
    page.locator('#profile-custom').tap()
    expect(status(page)).to_contain_text('gönderilemedi')
    assert in_view(page, status(page))


def test_error_survives_a_lost_connection(page):
    page.evaluate("refuse='cosa_unavailable'")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('gönderilemedi')
    page.evaluate('online=false')
    poll(page)
    expect(page.locator('.localStatus')).to_have_text('Bağlı değil')
    expect(status(page)).to_contain_text('gönderilemedi')
    page.evaluate('online=true')
    poll(page)
    expect(page.locator('.localStatus')).to_have_text('Yerel')
    expect(status(page)).to_contain_text('gönderilemedi')


def test_lost_home_assistant_link_says_that_the_result_is_unknown(page):
    page.evaluate('''()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{
      if(isCommand(m.type))throw {type:'result',success:false,error:{code:3,message:'Connection lost'}};return next(m);};}''')
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('Home Assistant bağlantısı koptu')


# ---- A05, A22: unconfirmed write -------------------------------------------

@pytest.mark.parametrize(('language', 'pill', 'button'), [
    ('tr', 'Onay bekleniyor', 'Termostattan doğrula'), ('en', 'Waiting for confirmation', 'Check with thermostat')])
def test_unconfirmed_write_is_explained_on_all_tabs(open_panel, language, pill, button):
    page = open_panel(setup='pending=true;', language=language)
    texts = set()
    for name in TABS:
        tab(page, name)
        expect(page.locator('.localStatus')).to_have_text(pill)
        notice = page.locator('#pendingNotice')
        expect(notice).to_have_count(1)
        expect(notice.get_by_role('button', name=button, exact=True)).to_be_enabled()
        texts.add(notice.inner_text())
    assert len(texts) == 1


def lose_reply(page):
    page.evaluate('losesReply=true')
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('Profil değişikliği gönderildi ama termostat onaylamadı')
    expect(page.locator('#pendingNotice')).to_be_visible()


@pytest.fixture
def quick_resync():
    return "customElements.whenDefined('cosa-local-panel').then(c=>Object.assign(c.RESYNC,{limit:700,pause:100}));"


def test_resync_releases_the_lock(open_panel, quick_resync):
    page = open_panel(setup=quick_resync + "offlineReads=4;afterResync=()=>{option='sleep';};")
    lose_reply(page)
    page.locator('#resync-here').click()
    expect(page.locator('#pendingNotice')).to_contain_text('yeniden bağlanıyor')
    expect(page.locator('#resync-here')).to_be_disabled()
    expect(page.locator('.localStatus')).to_have_text('Onay bekleniyor')
    expect(page.locator('.profileButtons')).to_have_count(1)
    expect(page.locator('#pendingNotice')).to_have_count(0)
    expect(page.locator('.localStatus')).to_have_text('Yerel')
    expect(page.locator('#profile-sleep')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#profile-home')).to_be_enabled()
    expect(status(page)).to_have_text('Cihaz değişikliği doğruladı.')
    assert commands(page) == ['manual']  # no automatic repetition
    assert page.evaluate("sent('resync')") == [{'type': 'cosa_local/resync', 'entry_id': 'fixture-entry'}]


def test_resync_tells_that_the_command_was_lost(open_panel, quick_resync):
    page = open_panel(setup=quick_resync)
    lose_reply(page)
    page.locator('#resync-here').click()
    expect(page.locator('#pendingNotice')).to_have_count(0)
    expect(status(page)).to_contain_text('Profil değişikliği uygulanmadı')
    expect(page.locator('#profile-home')).to_have_attribute('aria-pressed', 'true')


def test_resync_gives_up_with_a_next_step(open_panel, quick_resync):
    page = open_panel(setup=quick_resync + 'resyncAnswers=false;')
    lose_reply(page)
    page.locator('#resync-here').click()
    expect(page.locator('#pendingNotice')).to_contain_text('Kontrol ünitesinin elektriğini ve Wi-Fi bağlantısını')
    expect(page.locator('#resync-here')).to_be_enabled()
    expect(page.get_by_role('alert')).to_contain_text('Termostat yanıt vermedi')


def test_older_backend_only_reads_again(open_panel, quick_resync):
    page = open_panel(setup=quick_resync + 'resyncKnown=false;')
    lose_reply(page)
    page.locator('#resync-here').click()
    expect(page.locator('#pendingNotice')).to_contain_text('Termostat yanıt vermedi')
    page.evaluate("pending=false;option='sleep'")
    page.locator('#resync-here').click()
    expect(page.locator('#pendingNotice')).to_have_count(0)


@pytest.mark.parametrize('connected', [True, False])
def test_unconfirmed_program_is_explained_once(open_panel, connected):
    page = open_panel()
    paint(page)
    page.evaluate('losesReply=true')
    save(page)
    expect(status(page)).to_contain_text('termostat onaylamadı')
    if not connected:
        page.evaluate('online=false')
        poll(page)
        expect(page.locator('#pendingNotice')).to_contain_text('Termostat bağlı değil')
    expect(page.locator('#pendingNotice')).to_have_count(1)
    expect(page.locator('#panelMessage')).to_have_text('')
    expect(page.get_by_text('Son ayar doğrulanana kadar')).to_have_count(0)
    expect(page.get_by_role('button', name='Termostattan doğrula')).to_have_count(1 if connected else 0)


# ---- A06, A26: the draft and the place survive -----------------------------

def replace_element(page):
    """What Home Assistant does when the user leaves the panel and comes back."""
    page.evaluate('ui().remove()')
    page.wait_for_timeout(50)
    page.evaluate('mount()')
    page.wait_for_function('!ui()._busy')


@pytest.mark.parametrize('leave', ['element', 'reload'])
def test_draft_tab_and_device_survive(open_panel, leave):
    page = open_panel(setup="entries.push({entry_id:'second',simulation:false,title:'Ofis'});")
    page.locator('.entrySelector select').select_option('second')
    page.wait_for_function('!ui()._busy')
    paint(page)
    if leave == 'element':
        replace_element(page)
    else:
        page.reload()
    expect(page.locator('#tab-program')).to_have_attribute('aria-selected', 'true')
    assert page.locator('.entrySelector select').input_value() == 'second'
    expect(page.locator('#draft-save')).to_be_enabled()
    expect(page.locator('.restoredNote')).to_have_text('Kaydedilmemiş taslağınız geri yüklendi.')
    expect(page.locator('[data-cell="200"]')).to_have_class('cell segment away changed')
    assert commands(page) == []
    paint(page, 201)
    expect(page.locator('.restoredNote')).to_have_count(0)


def test_draft_waits_until_the_integration_is_loaded(page):
    paint(page)
    page.evaluate('window.later=entries;entries=[];ui().remove();mount()')
    expect(page.get_by_text('entegrasyonu eklenmemiş', exact=False).first).to_be_attached()
    page.evaluate('entries=later;ui()._lastEntryRetry=0')
    poll(page)
    expect(page.locator('#draft-save')).to_be_enabled()


def test_late_device_is_selected_again(open_panel):
    page = open_panel(setup="entries.unshift({entry_id:'sim',simulation:false,title:'Deneme'});")
    page.locator('.entrySelector select').select_option('fixture-entry')
    page.wait_for_function('!ui()._busy')
    paint(page)
    page.evaluate('window.later=entries;entries=[later[0]]')
    replace_element(page)
    page.evaluate('entries=later;ui()._lastEntryRetry=0')
    poll(page)
    expect(page.locator('.entrySelector select')).to_have_value('fixture-entry')
    expect(page.locator('#draft-save')).to_be_enabled()


def test_stored_draft_holds_only_what_it_needs(page):
    paint(page)
    kept = page.evaluate("Object.fromEntries(Object.entries(sessionStorage).map(([k,v])=>[k,JSON.parse(v)]))")
    assert sorted(kept) == ['cosa-local:draft:fixture-entry', 'cosa-local:place']
    assert sorted(kept['cosa-local:draft:fixture-entry']) == ['base', 'entry', 'rows', 'user']
    assert kept['cosa-local:place'] == {'user': 'fixture-user', 'entry': 'fixture-entry', 'tab': 'program'}


@pytest.mark.parametrize('end', ['save', 'discard', 'undo'])
def test_finished_draft_is_forgotten(page, end):
    paint(page)
    if end == 'save':
        save(page)
        expect(status(page)).to_have_text('Program kaydedildi.')
    elif end == 'discard':
        page.once('dialog', lambda dialog: dialog.accept())
        page.locator('#draft-discard').click()
    else:
        page.locator('#draft-undo').click()
    assert page.evaluate("Object.keys(sessionStorage).filter(k=>k.includes('draft'))") == []
    replace_element(page)
    expect(page.locator('#draft-save')).to_be_disabled()
    expect(page.locator('.restoredNote')).to_have_count(0)


@pytest.mark.parametrize('user', ["{id:'other',is_admin:true}", "{id:'other',is_admin:false}"])
def test_draft_is_not_shown_to_another_user(page, user):
    paint(page)
    page.evaluate(f'ui().hass={{...fakeHass,user:{user}}}')
    page.wait_for_function('!ui()._busy')
    assert page.evaluate("Object.keys(sessionStorage).filter(k=>k.includes('draft'))") == []
    page.evaluate('ui().hass=fakeHass')
    page.wait_for_function('!ui()._busy')
    tab(page, 'program')
    expect(page.locator('#draft-save')).to_be_disabled()


def test_restored_draft_is_compared_with_a_changed_program(page):
    paint(page)
    page.evaluate('ui().remove()')
    page.evaluate("rows[6]='2'.repeat(96);rev='c'.repeat(64);mount()")
    page.wait_for_function('!ui()._busy')
    expect(page.locator('#draft-save')).to_be_disabled()
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Güncel programla karşılaştır').click()
    save(page)
    page.wait_for_function("rows[6]==='2'.repeat(96)&&rows[2][8]==='4'")


# ---- A20: polling while a list or field is in use --------------------------

def mark(page, selector):
    page.evaluate("selector=>{const e=ui().shadowRoot.querySelector(selector);e.marked=true;e.focus();}", selector)


def assert_same_field(page, selector):
    assert page.evaluate('''selector=>{const root=ui().shadowRoot,e=root.querySelector(selector);
      return e.marked===true&&root.activeElement===e;}''', selector)


def test_polling_continues_after_choosing_a_device(open_panel):
    page = open_panel(setup="entries.push({entry_id:'second',simulation:false,title:'Ofis'});")
    selector = '.entrySelector select'
    mark(page, selector)
    page.locator(selector).select_option('second')
    page.wait_for_function('!ui()._busy')
    page.evaluate("option='away';rev='c'.repeat(64)")
    poll(page)
    expect(page.locator('#profile-away')).to_have_attribute('aria-pressed', 'true')
    assert_same_field(page, selector)
    page.keyboard.press('ArrowUp')
    page.wait_for_function("ui()._entry==='fixture-entry'")


@pytest.mark.parametrize('leaves', [False, True])
def test_focus_returns_after_a_slow_read(open_panel, leaves):
    page = open_panel(setup="entries.push({entry_id:'second',simulation:false,title:'Ofis'});")
    page.evaluate('''()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{
      if(m.type==='cosa_local/program/get')await new Promise(done=>setTimeout(done,300));return next(m);};
      const other=document.createElement('input');other.id='elsewhere';document.body.append(other);}''')
    page.locator('#device-select').focus()
    page.locator('#device-select').select_option('second')
    expect(page.locator('#device-select')).to_be_disabled()
    page.wait_for_timeout(100)  # the browser takes the focus from a disabled list with the next frame
    if leaves:
        page.locator('#elsewhere').focus()
    expect(page.locator('#device-select')).to_be_enabled()
    expect(page.locator('#elsewhere' if leaves else '#device-select')).to_be_focused()


def test_polling_keeps_the_time_lists(page):
    tab(page, 'program')
    page.locator('summary', has_text='Aralık seç').click()
    page.locator('#range-day-3').click()
    mark(page, '#range-start')
    page.locator('#range-start').select_option('40')
    assert_same_field(page, '#range-start')
    page.evaluate("rows[0]='5'.repeat(96);rev='c'.repeat(64);profiles.home=22.4")
    poll(page)
    expect(page.locator('#legend-home b')).to_have_text('22,4 °C')
    expect(page.locator('[data-cell="0"]')).to_have_class('cell segment custom')
    assert_same_field(page, '#range-start')
    assert page.locator('#range-start').input_value() == '40'
    expect(page.locator('#range-day-3')).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#range-start')).to_have_count(1)
    page.locator('#range-select').click()
    assert page.evaluate('ui()._chosen.size') == 2 * 30


def test_polling_keeps_a_half_typed_date(page):
    tab(page, 'statistics')
    page.locator('summary', has_text='Özel tarih aralığı').click()
    mark(page, '#stats-start')
    page.keyboard.type('12')
    page.evaluate("option='away';rev='c'.repeat(64)")
    poll(page)
    assert_same_field(page, '#stats-start')
    page.keyboard.type('012026')
    assert page.locator('#stats-start').input_value().startswith('2026-')


def test_section_stays_open_when_the_page_is_redrawn_at_once(page):
    tab(page, 'statistics')
    page.evaluate('''()=>{const el=ui();[...el.shadowRoot.querySelectorAll('summary')]
      .find(s=>s.textContent==='Özel tarih aralığı').click();el.render();}''')
    page.wait_for_timeout(100)
    expect(page.locator('#stats-start')).to_be_visible()


def test_field_in_use_follows_the_device(page):
    tab(page, 'device')
    mark(page, '#window-duration')
    page.evaluate("duration=45;rev='c'.repeat(64)")
    poll(page)
    assert_same_field(page, '#window-duration')
    assert page.locator('#window-duration').input_value() == '45'


# ---- A25, A42: waiting temperatures ----------------------------------------

@pytest.mark.parametrize('leave', ['ui().remove()', "window.dispatchEvent(new PageTransitionEvent('pagehide'))"])
def test_waiting_target_is_sent_when_leaving(page, leave):
    page.locator('#target-inc').click()
    page.locator('#target-inc').click()
    page.evaluate(leave)
    assert page.evaluate("sent('control').map(r=>[r.operation,r.value])") == [['manual_target', 22.2]]
    page.wait_for_timeout(1000)
    assert len(commands(page)) == 1


def test_waiting_profile_temperature_is_sent_when_leaving(page):
    tab(page, 'program')
    page.locator('#legend-sleep').click()
    page.locator('#temp-sleep-inc').click()
    page.evaluate('ui().remove()')
    assert page.evaluate("sent('control').map(r=>[r.operation,r.profile,r.value])") == [['temperature', 'sleep', 19.1]]


def test_waiting_temperature_is_sent_before_the_program(page):
    paint(page)
    page.locator('#legend-home').click()
    page.locator('#temp-home-inc').click()
    save(page)
    expect(status(page)).to_have_text('Program kaydedildi.')
    assert commands(page) == ['temperature', 'draft']
    assert page.evaluate('[profiles.home,rows[2][8]]') == [22.1, '4']


def test_program_is_not_sent_when_the_temperature_fails(page):
    paint(page)
    page.locator('#legend-home').click()
    page.locator('#temp-home-inc').click()
    page.evaluate("refuse='cosa_unavailable'")
    save(page)
    expect(status(page)).to_contain_text('Profil sıcaklığı değişikliği gönderilemedi')
    assert commands(page) == ['temperature']
    expect(page.locator('#draft-save')).to_be_enabled()


# ---- A40: finger on the grid -----------------------------------------------

def swipe(page, dx, dy, cell='[data-cell="230"]'):
    box = page.locator(cell).bounding_box()
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    touch = page.context.new_cdp_session(page)
    touch.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
    for step in range(1, 11):
        point = {'x': x + dx * step / 10, 'y': y + dy * step / 10}
        touch.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [point]})
        page.wait_for_timeout(16)
    touch.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    page.wait_for_timeout(300)


def chosen(page):
    return page.evaluate('ui()._chosen.size')


@pytest.mark.parametrize('options', [PHONE, LANDSCAPE], ids=['portrait', 'landscape'])
def test_vertical_swipe_on_the_grid_scrolls(open_panel, options):
    page = open_panel(options)
    tab(page, 'program')
    page.locator('.draftGrid').evaluate("e=>e.scrollIntoView({block:'center'})")
    before = scrolled(page)
    swipe(page, 5, -110)
    assert scrolled(page) > before + 50
    assert chosen(page) == 0


def test_landscape_drag_and_tap_still_select(open_panel):
    page = open_panel(LANDSCAPE)
    tab(page, 'program')
    page.locator('.draftGrid').evaluate("e=>e.scrollIntoView({block:'center'})")
    swipe(page, 100, 4)
    assert chosen(page) > 5
    page.locator('#quick-clear').click()
    page.locator('[data-cell="230"]').tap()
    assert page.evaluate('[...ui()._chosen]') == [230]


# ---- A02, A08, A19, A41, A43: saving the program ---------------------------

def test_saving_is_one_step(page):
    dialogs = []
    page.on('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.accept()))
    paint(page)
    page.evaluate('slow=400')
    page.locator('#draft-save').click()
    expect(page.locator('#draft-save')).to_have_text('Kaydediliyor…')
    expect(page.locator('#draft-save')).to_have_attribute('aria-busy', 'true')
    expect(status(page)).to_have_text('Program kaydedildi.')
    assert dialogs == ['Program termostata yazılsın mı? Değişecek dilim: 1']
    expect(page.locator('#draft-save')).to_have_text('Kaydet')


def test_unconfirmed_program_keeps_the_draft_until_it_is_settled(open_panel, quick_resync):
    page = open_panel(setup=quick_resync + "afterResync=()=>{rows[2]=rows[2].slice(0,8)+'4'+rows[2].slice(9);};")
    paint(page)
    page.evaluate('losesReply=true')
    save(page)
    expect(status(page)).to_contain_text('Program değişikliği gönderildi ama termostat onaylamadı')
    expect(status(page)).to_contain_text('Taslağınız duruyor')
    assert page.evaluate("Object.keys(sessionStorage).filter(k=>k.includes('draft')).length") == 1
    status(page).get_by_role('button', name='Termostattan doğrula', exact=True).click()
    expect(status(page)).to_have_text('Program kaydedildi.')
    expect(page.locator('#draft-discard')).to_be_disabled()
    assert commands(page) == ['draft']


def test_program_conflict_is_shown(page):
    page.evaluate('''()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{const r=await next(m);
      if(m.type.endsWith('/draft')){rows[6]='5'.repeat(96);return {...r,conflict:true};}return r;};}''')
    paint(page)
    save(page)
    expect(page.get_by_role('alert')).to_contain_text('program termostatta da değiştirildi')
    expect(page.locator('#draft-save')).to_be_disabled()  # compare first
    expect(page.get_by_role('button', name='Güncel programla karşılaştır')).to_be_visible()


def test_conflict_stays_although_the_own_program_was_saved(page):
    page.evaluate("""()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{const r=await next(m);
      return m.type.endsWith('/draft')?{...r,conflict:true}:r;};}""")
    paint(page)
    save(page)
    expect(status(page)).to_have_text('Siz kaydederken program termostatta da değiştirildi. Çizelgeyi kontrol edin.')
    poll(page)
    page.wait_for_timeout(200)
    expect(status(page)).to_be_visible()


def test_unconfirmed_conflict_offers_the_button(page):
    page.evaluate("""()=>{const next=fakeHass.callWS;fakeHass.callWS=async m=>{const r=await next(m);
      return m.type.endsWith('/draft')?{...r,conflict:true}:r;};}""")
    paint(page)
    page.evaluate('losesReply=true')
    save(page)
    expect(status(page)).to_contain_text('termostatta da değiştirildi')
    expect(status(page)).to_contain_text('Taslağınız duruyor')
    expect(status(page).get_by_role('button', name='Termostattan doğrula', exact=True)).to_be_enabled()


@pytest.mark.parametrize('new_backend', [True, False])
def test_draft_is_locked_only_by_a_changed_program(open_panel, new_backend):
    page = open_panel(setup='' if new_backend else 'window.oldBackend=true;')
    paint(page)
    page.evaluate("mode='schedule';option='away';profiles.home=21;rev='c'.repeat(64)")
    poll(page)
    expect(page.locator('#legend-home b')).to_have_text('21,0 °C')
    expect(page.locator('#draft-save')).to_be_enabled()
    page.evaluate('online=false')
    poll(page)
    page.evaluate("online=true;rev='d'.repeat(64)")
    poll(page)
    expect(page.locator('#draft-save')).to_be_enabled()
    revision = page.evaluate('oldBackend?rev:programRevision()')
    save(page)
    expect(status(page)).to_have_text('Program kaydedildi.')
    assert page.evaluate("sent('program/draft')[0].revision") == revision


def test_own_temperature_change_does_not_lock_the_draft(page):
    paint(page)
    page.locator('#legend-home').click()
    page.locator('#temp-home-inc').click()
    page.wait_for_function("profiles.home===22.1&&!ui()._busy")
    expect(page.locator('#draft-save')).to_be_enabled()
    expect(page.locator('#draft-undo')).to_be_enabled()


# ---- A04: target temperature -----------------------------------------------

@pytest.mark.parametrize(('language', 'text'), [
    ('tr', 'Evde sıcaklığını kalıcı olarak değiştirir'), ('en', 'Permanently changes the Home temperature')])
def test_target_of_the_running_profile(open_panel, language, text):
    page = open_panel(setup="rows[0]='5'+rows[0].slice(1);", language=language)
    expect(page.locator('.hero')).to_contain_text(text)
    page.locator('#target-inc').click()
    page.wait_for_function("profiles.home===22.1&&!ui()._busy")
    assert page.evaluate('[mode,option,profiles.custom]') == ['manual', 'home', 23]
