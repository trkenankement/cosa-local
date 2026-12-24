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
