"""Smaller faults of the panel: each test names the item of docs/is-listesi.md it belongs to."""
import json

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from playwright.sync_api import expect  # noqa: E402

from panel_page import commands, paint, poll, save, status, tab  # noqa: E402

THREE = """entries=[{entry_id:'sim',simulation:true,title:'Simülasyon'},{entry_id:'fixture-entry',simulation:false,title:'Salon'},
  {entry_id:'second',simulation:false,title:'Ofis'}];"""
DAY = {'available': True, 'valid': 80000, 'expected': 86400, 'heat': 30000, 'ratio': .35, 'coverage': .95, 'comfort': .9,
       'eligible': 70000, 'mae': .2, 'cold': .1, 'hot': .1, 'starts': 40, 'cycle': 300, 'room': 21, 'target': 21, 'series': []}
FLOW = {'flow': 50, 'curve': 48, 'room_correction': 2, 'trim': 0, 'outdoor': 3, 'condensing': True, 'manual': 52,
        'boiler_set': 48, 'boiler_mode': 'fixed', 'adequacy': 'short', 'raise_to': 51}


def text(page):
    return page.locator('#tabpanel').inner_text()


def reopen(page):
    page.evaluate('ui().remove();mount()')
    page.wait_for_function('!ui().busy')


def open_section(page, name):
    page.locator('summary', has_text=name).click()


def statistics(page, answer):
    page.evaluate(f'window.stats={json.dumps(answer)}')
    tab(page, 'statistics')
    page.wait_for_function('ui().stats.current')


def with_flow(page, **values):
    """The device tab with a boiler card; the values are saved in entities of Home Assistant."""
    page.evaluate("""flow => {
      window.flow = flow; window.services = [];
      const get = fakeHass.callWS;
      fakeHass.callWS = async msg => {
        const result = await get(msg);
        if (msg.type === 'cosa_local/program/get') Object.assign(result, {flow: {...flow}, boiler_entity: 'number.boiler'});
        return result;
      };
      fakeHass.callService = async (domain, service, data) => { services.push(data.value); flow.boiler_set = data.value; };
    }""", {**FLOW, **values})
    tab(page, 'device')
    poll(page)


def undo_steps(page):
    return page.evaluate('ui().draft.undoSteps.length')


# ---- A07: the right device and the last place ------------------------------

def test_a07_real_device_comes_before_the_simulation(open_panel):
    page = open_panel(setup=THREE)
    expect(page.locator('#device-select')).to_have_value('fixture-entry')
    assert page.locator('#device-select option').all_inner_texts() == ['Salon', 'Ofis', 'Simülasyon']


def test_a07_last_device_and_tab_after_closing_the_browser_tab(open_panel):
    page = open_panel(setup=THREE)
    page.locator('#device-select').select_option('second')
    page.wait_for_function('!ui().busy')
    tab(page, 'device')
    page.evaluate('sessionStorage.clear()')  # what closing the tab or the app does
    page.reload()
    page.wait_for_function('window.ui && ui()?.entry && !ui().busy')
    expect(page.locator('#device-select')).to_have_value('second')
    expect(page.locator('#tab-device')).to_have_attribute('aria-selected', 'true')


# ---- A10, A16, A47: selecting and copying ----------------------------------

def test_a10_no_day_chosen_says_so(page):
    tab(page, 'program')
    open_section(page, 'Aralık seç')
    page.locator('#range-day-0').click()
    page.locator('#range-select').click()
    expect(status(page)).to_have_text('Önce en az bir gün seçin.')
    page.locator('#range-day-2').click()
    page.locator('#range-select').click()
    expect(status(page)).to_have_count(0)


def test_a10_a16_copying_needs_days_chosen_by_the_user(page):
    tab(page, 'program')
    open_section(page, 'Gün kopyala')
    assert page.locator('[id^=copy-day-][aria-pressed=true]').count() == 0
    page.locator('#copy-apply').click()
    expect(status(page)).to_have_text('Önce kopyalanacak günleri seçin.')
    assert undo_steps(page) == 0


def test_a16_a_new_source_starts_without_target_days(page):
    tab(page, 'program')
    open_section(page, 'Gün kopyala')
    page.locator('#copy-day-1').click()
    page.locator('#copy-source').select_option('5')
    assert page.locator('[id^=copy-day-][aria-pressed=true]').count() == 0


def test_a47_painting_the_same_profile_changes_nothing(page):
    tab(page, 'program')
    page.locator('[data-cell="0"]').dispatch_event('click')
    page.locator('#paint-sleep').click()  # it is sleep already
    assert undo_steps(page) == 0
    expect(page.locator('[data-cell].selected')).to_have_count(1)
    expect(status(page)).to_have_text('Seçilen dilimler zaten böyle, bir şey değişmedi.')


def test_a47_copying_an_equal_day_changes_nothing(page):
    tab(page, 'program')
    open_section(page, 'Gün kopyala')
    page.locator('#copy-day-1').click()  # all days are equal
    page.locator('#copy-apply').click()
    assert undo_steps(page) == 0
    expect(page.locator('#draft-undo')).to_be_disabled()
    expect(status(page)).to_have_text('Bu günler zaten aynı, bir şey değişmedi.')


# ---- A44: the program was changed in both places ---------------------------

def conflicting(page):
    """Slots 200 and 201 painted here; the thermostat changed 201 and 300 meanwhile."""
    paint(page, 200)
    paint(page, 201)
    page.evaluate("""() => {
      const week = [...rows.join('')]; week[201] = '5'; week[300] = '5';
      rows = Array.from({length: 7}, (_, d) => week.slice(d * 96, d * 96 + 96).join('')); rev = 'd'.repeat(64);
    }""")
    poll(page)


def test_a44_conflicting_slots_are_shown(page):
    conflicting(page)
    expect(page.locator('.cell.conflict')).to_have_count(1)
    expect(page.locator('[data-cell="201"]')).to_have_class('cell segment away changed conflict')
    expect(page.locator('[data-cell="201"]')).to_have_attribute('aria-label', 'Çarşamba 02:15–02:30 · Dışarıda · termostatta: Özel')
    expect(page.locator('#conflict')).to_contain_text('Çar 02:15–02:30')


@pytest.mark.parametrize(('button', 'code'), [('conflict-mine', '4'), ('conflict-device', '5')])
def test_a44_the_user_decides_which_one_stays(page, button, code):
    conflicting(page)
    page.locator('#' + button).click()
    expect(page.locator('.cell.conflict')).to_have_count(0)
    save(page)
    expect(status(page)).to_have_text('Program kaydedildi.')
    assert page.evaluate("[200,201,300].map(slot=>rows.join('')[slot])") == ['4', code, '5']


def test_a44_changes_in_different_slots_need_no_decision(page):
    paint(page, 200)
    page.evaluate("rows=rows.map((r,i)=>i===6?'5'+r.slice(1):r);rev='d'.repeat(64)")
    poll(page)
    expect(page.locator('#conflict')).to_have_count(0)
    page.once('dialog', lambda dialog: dialog.accept())
    page.locator('#draft-compare').click()
    expect(page.locator('#draft-save')).to_be_enabled()


# ---- A46: the timetable with the keyboard -----------------------------------

def focused_cell(page):
    return page.evaluate('Number(ui().shadowRoot.activeElement?.dataset.cell)')


@pytest.mark.parametrize(('cell', 'key'), [(30, 'ArrowUp'), (6 * 96 + 30, 'ArrowDown')])
def test_a46_no_jump_at_the_first_and_last_day(page, cell, key):
    tab(page, 'program')
    page.locator(f'[data-cell="{cell}"]').focus()
    page.keyboard.press(key)
    assert focused_cell(page) == cell


def test_a46_home_and_end_go_to_the_start_and_end_of_the_day(page):
    tab(page, 'program')
    page.locator('[data-cell="130"]').focus()
    page.keyboard.press('End')
    assert focused_cell(page) == 191
    page.keyboard.press('Home')
    assert focused_cell(page) == 96


def test_a46_shift_and_arrows_select_a_block_and_painting_returns(page):
    tab(page, 'program')
    page.locator('[data-cell="10"]').focus()
    for key in ('ArrowRight', 'ArrowRight', 'ArrowDown'):
        page.keyboard.press('Shift+' + key)
    assert page.evaluate('[...ui().draft.chosen].sort((a,b)=>a-b)') == [10, 11, 12, 106, 107, 108]
    page.keyboard.press('Shift+ArrowLeft')  # smaller again
    assert page.evaluate('[...ui().draft.chosen].sort((a,b)=>a-b)') == [10, 11, 106, 107]
    page.locator('#paint-away').focus()
    page.keyboard.press('Enter')
    expect(page.locator('.cell.changed')).to_have_count(4)
    assert focused_cell(page) == 107


# ---- A57, E03: failures have their real reason -----------------------------

def test_a57_an_entry_that_cannot_reconnect_by_itself(page):
    page.evaluate("""() => {
      const answer = fakeHass.callWS;
      fakeHass.callWS = msg => msg.type === 'cosa_local/resync'
        ? Promise.reject({code: 'cosa_unavailable', message: 'The device session cannot be renewed'}) : answer(msg);
      losesReply = true;
    }""")
    page.locator('#profile-sleep').click()
    page.locator('#resync-here').click()
    notice = page.locator('#pendingNotice')
    expect(notice).to_contain_text('Bu kayıt eski kurulum yöntemiyle eklenmiş')
    expect(notice).not_to_contain_text('yanıt vermedi')
    poll(page)
    expect(notice).to_contain_text('Bu kayıt eski kurulum yöntemiyle eklenmiş')


READ_FAILURES = [
    ('Promise.reject(3)', 'Home Assistant bağlantısı koptu'),
    ("Promise.reject({type:'result',success:false,error:{code:3,message:'Connection lost'}})", 'Home Assistant bağlantısı koptu'),
    ("Promise.reject({code:'not_found',message:'Cosa entry unavailable'})", 'Bu cihaz şu anda Home Assistant’ta yüklü değil'),
    ("Promise.resolve({available:true,rows:['x']})", 'Beklenmeyen bir yanıt geldi'),
    ("Promise.reject({code:'unknown_error',message:'secret-id-123'})", 'Güncel cihaz durumu alınamadı.'),
]


@pytest.mark.parametrize(('answer', 'message'), READ_FAILURES)
@pytest.mark.parametrize('name', ['general', 'program'])
def test_e03_a_failed_read_says_why(page, answer, message, name):
    log = []
    page.on('console', lambda entry: log.append(entry.text))
    tab(page, name)
    page.evaluate(f"""() => {{
      const get = fakeHass.callWS;
      fakeHass.callWS = msg => msg.type === 'cosa_local/program/get' ? {answer} : get(msg);
    }}""")
    for _ in range(3):  # single missed polls keep the last screen
        poll(page)
    assert message in page.locator('main').inner_text()
    assert message in page.get_by_role('alert').inner_text()
    assert any('Cosa Local' in line for line in log)
    assert not any(word in line for line in log for word in ('secret-id', 'fixture-entry', 'fixture-user'))


def test_e03_a_command_to_an_entry_that_is_not_loaded(page):
    page.evaluate("refuse='not_found'")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('Profil değişikliği gönderilmedi')
    expect(status(page)).to_contain_text('yüklü değil')


def test_e03_statistics_say_why_they_failed(page):
    page.evaluate("""() => {
      const get = fakeHass.callWS;
      fakeHass.callWS = msg => msg.type === 'cosa_local/statistics' ? Promise.reject(3) : get(msg);
    }""")
    tab(page, 'statistics')
    expect(page.locator('#tabpanel')).to_contain_text('Home Assistant bağlantısı koptu')
    expect(page.locator('#stats-retry')).to_be_visible()


# ---- E10: only what changed is drawn ----------------------------------------

def test_e10_a_poll_changes_only_what_is_different(page):
    tab(page, 'program')
    page.evaluate("""() => {
      window.changes = 0;
      window.cells = [...ui().shadowRoot.querySelectorAll('[data-cell]')];
      new MutationObserver(list => { changes += list.length; })
        .observe(ui().shadowRoot, {childList: true, subtree: true, attributes: true, characterData: true});
    }""")
    poll(page)
    assert page.evaluate('changes') <= 2  # the time of the last reading
    page.evaluate("rows=rows.map((row,day)=>day===3?'4'+row.slice(1):row);rev='c'.repeat(64)")
    poll(page)
    assert page.evaluate('changes') < 20
    assert page.evaluate("cells.length===672&&cells.every((cell,i)=>cell===ui().shadowRoot.querySelector(`[data-cell=\"${i}\"]`))")
