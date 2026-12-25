"""The Program tab: the day as a list, ranges and copies, the draft's save bar, templates and a program that changed on
the thermostat meanwhile."""

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import DESKTOP, PHONE, commands, paint, poll, save, status, tab  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

# Every day: sleep to 06:00, home to 09:00, away to 17:00, home to 22:00, sleep.
DAY = '3' * 24 + '2' * 12 + '4' * 32 + '2' * 20 + '3' * 8
OWN = "templates=[{id:'own7',name:'Kış',rows:Array(7).fill('2'.repeat(96))}];"


def day_row(page, day=0):
    return page.evaluate('day=>ui().draft.rows[day]', day)


def monday(page):
    tab(page, 'program')
    page.locator('#grid-day-0').click()


# ---- one day as a list


@pytest.mark.parametrize('size', [PHONE, DESKTOP], ids=['phone', 'desktop'])
def test_a_block_gets_another_time_and_profile(open_panel, size):
    page = open_panel(size)
    monday(page)
    expect(page.locator('.blockRow')).to_have_count(5)
    page.locator('#block-1').click()
    page.locator('#block-end').select_option('40')  # 10:00
    page.locator('#block-profile-custom').click()
    assert day_row(page) == '3' * 24 + '5' * 16 + '4' * 28 + '2' * 20 + '3' * 8
    assert day_row(page, 1) == DAY
    assert commands(page) == []
    expect(page.locator('.changes')).to_contain_text('Pazartesi 06:00–09:00: Evde → Özel')
    save(page)
    page.wait_for_function('!ui().busy')
    assert commands(page) == ['draft']
    assert page.evaluate('rows[0]') == '3' * 24 + '5' * 16 + '4' * 28 + '2' * 20 + '3' * 8


def test_time_that_a_block_gives_up_goes_to_its_neighbour(page):
    monday(page)
    page.locator('#block-1').click()
    page.locator('#block-start').select_option('28')
    page.locator('#block-end').select_option('32')
    assert day_row(page) == '3' * 28 + '2' * 4 + '4' * 36 + '2' * 20 + '3' * 8


def test_trying_times_overwrites_nothing_for_good_and_is_one_step(page):
    """Going through a list of times with the keyboard selects each one on the way."""
    monday(page)
    page.locator('#block-1').click()
    for end in ('60', '80', '37'):
        page.locator('#block-end').select_option(end)
    assert day_row(page) == '3' * 24 + '2' * 13 + '4' * 31 + '2' * 20 + '3' * 8
    page.locator('#draft-undo').click()
    assert day_row(page) == DAY
    expect(page.locator('.saveBar')).to_have_count(0)


def test_a_block_can_be_deleted(page):
    monday(page)
    page.locator('#block-2').click()
    page.locator('#block-remove').click()
    assert day_row(page) == '3' * 24 + '2' * 64 + '3' * 8
    page.locator('#grid-day-1').click()
    page.locator('#block-0').click()
    expect(page.locator('#block-start')).to_be_disabled()  # the day begins there
    page.locator('#block-remove').click()
    assert day_row(page, 1) == '2' * 36 + '4' * 32 + '2' * 20 + '3' * 8


def test_a_range_is_added_to_the_chosen_days(open_panel):
    page = open_panel(PHONE)
    monday(page)
    page.locator('summary', has_text='+ Aralık ekle').click()
    expect(page.locator('#range-day-0')).to_have_attribute('aria-pressed', 'true')
    page.locator('#range-day-3').click()
    page.locator('#range-start').select_option('48')
    page.locator('#range-end').select_option('52')
    page.locator('#range-profile-sleep').click()
    page.locator('#range-apply').click()
    wanted = DAY[:48] + '3333' + DAY[52:]
    assert [day_row(page, day) for day in range(7)] == [wanted, DAY, DAY, wanted, DAY, DAY, DAY]
    assert commands(page) == []


def test_the_shown_day_is_copied(open_panel):
    page = open_panel(PHONE, setup="rows[2]='4'.repeat(96);")
    tab(page, 'program')
    page.locator('#grid-day-2').click()
    page.locator('summary', has_text='Başka günlere kopyala').click()
    expect(page.locator('#copy-day-2')).to_be_disabled()
    page.locator('#copy-day-5').click()
    page.locator('#copy-apply').click()
    assert [day_row(page, day) for day in (2, 5, 6)] == ['4' * 96, '4' * 96, DAY]


def test_the_timetable_and_the_list_work_with_the_keyboard(page):
    monday(page)
    page.locator('#block-1').focus()
    page.keyboard.press('Enter')
    expect(page.locator('#block-1')).to_have_attribute('aria-expanded', 'true')
    page.locator('#block-profile-away').focus()
    page.keyboard.press('Space')
    assert day_row(page)[24:68] == '4' * 44
    expect(page.locator('#draft-save')).to_be_enabled()


# ---- saving, undoing, discarding


@pytest.mark.parametrize(
    ('language', 'lines'),
    [
        ('tr', ['Çarşamba 02:00–02:15: Uyku → Dışarıda', 'Başka hiçbir saat değişmez.']),
        ('en', ['Wednesday 02:00–02:15: Sleep → Away', 'No other hours change.']),
    ],
)
def test_the_question_names_what_will_change(open_panel, language, lines):
    page = open_panel(language=language)
    paint(page)
    page.locator('#draft-save').click()
    assert page.locator('#dialog-text p').all_inner_texts() == lines
    page.keyboard.press('Escape')
    assert commands(page) == []
    expect(page.locator('#draft-save')).to_be_enabled()


def test_many_changes_are_summed_up(page):
    tab(page, 'program')
    page.locator('summary', has_text='Hazır programlar').click()
    page.locator('#template-office').click()
    expect(page.locator('.changes')).to_contain_text('7 gün değişti')


def test_discarding_asks_first(page):
    paint(page)
    page.locator('#draft-discard').click()
    page.locator('#dialog-cancel').click()
    expect(page.locator('#draft-save')).to_be_enabled()
    page.locator('#draft-discard').click()
    page.locator('#dialog-ok').click()
    expect(page.locator('.saveBar')).to_have_count(0)
    assert commands(page) == []


# ---- templates


@pytest.mark.parametrize('answer', ['#dialog-cancel', '#dialog-ok'])
def test_a_template_replaces_unsaved_changes_only_after_asking(page, answer):
    paint(page)
    before = page.evaluate('ui().draft.rows')
    page.locator('summary', has_text='Hazır programlar').click()
    page.locator('#template-early').click()
    expect(page.locator('#dialog h2')).to_have_text('“Erken mesai” taslağınızın yerine geçsin mi?')
    page.locator(answer).click()
    assert (page.evaluate('ui().draft.rows') == before) is (answer == '#dialog-cancel')
    if answer == '#dialog-ok':
        page.locator('#draft-undo').click()
        assert page.evaluate('ui().draft.rows') == before
    assert commands(page) == []


def open_templates(page):
    tab(page, 'program')
    page.locator('summary', has_text='Hazır programlar').click()


def test_the_own_program_is_kept_as_a_template(page):
    paint(page)
    page.locator('summary', has_text='Hazır programlar').click()
    page.locator('#own-new').click()
    page.locator('#own-name').fill('  Yaz tatili ')
    poll(page)
    expect(page.locator('#own-name')).to_have_value('  Yaz tatili ')  # reading the device does not disturb typing
    page.locator('#own-name').press('Enter')
    expect(page.locator('#template-own1')).to_have_attribute('aria-label', 'Uygula: Yaz tatili')
    expect(status(page)).to_have_text('Şablon kaydedildi.')
    [request] = page.evaluate("sent('templates/save')")
    assert request == {
        'type': 'cosa_local/templates/save',
        'entry_id': 'fixture-entry',
        'name': 'Yaz tatili',
        'rows': page.evaluate('ui().draft.rows'),
    }
    assert commands(page) == []  # the thermostat knows nothing of it


def test_an_own_template_is_applied_like_the_others(open_panel):
    page = open_panel(setup=OWN)
    open_templates(page)
    page.locator('#template-own7').click()
    assert page.evaluate('ui().draft.rows') == ['2' * 96] * 7
    assert commands(page) == []


def test_an_own_template_is_renamed_replaced_and_deleted(open_panel):
    page = open_panel(setup=OWN)
    open_templates(page)
    page.locator('#own-edit-own7').click()
    page.locator('#own-name').fill('Yeni ad')
    page.locator('#own-save').click()
    expect(page.locator('#template-own7')).to_have_attribute('aria-label', 'Uygula: Yeni ad')
    page.locator('#own-edit-own7').click()
    page.locator('#own-overwrite').click()
    page.locator('#dialog-ok').click()
    page.wait_for_function("sent('templates/save').length===2&&!ui().ownTemplates.isBusy")
    page.locator('#own-edit-own7').click()
    page.locator('#own-remove').click()
    page.locator('#dialog-cancel').click()
    expect(page.locator('#template-own7')).to_have_count(1)
    page.locator('#own-remove').click()
    page.locator('#dialog-ok').click()
    expect(page.locator('#template-own7')).to_have_count(0)
    renamed, replaced = page.evaluate("sent('templates/save').map(({name,rows,template_id})=>[name,rows,template_id])")
    assert renamed == ['Yeni ad', ['2' * 96] * 7, 'own7']
    assert replaced == ['Yeni ad', [DAY] * 7, 'own7']
    assert page.evaluate("sent('templates/delete').map(r=>r.template_id)") == ['own7']
    assert page.evaluate("requests.filter(r=>r.type.includes('templates')&&'id' in r).length") == 0


@pytest.mark.parametrize(
    ('name', 'sent'), [('', 0), ('   ', 0), ('a' * 41, 0), ('a' * 40, 1), ('🏠' * 40, 1), ('🏠' * 41, 0)]
)
def test_the_name_is_counted_in_characters(page, name, sent):
    page.evaluate(
        "()=>{const call=fakeHass.callWS;fakeHass.callWS=m=>m.type.endsWith('/save')?(requests.push(m),Promise.resolve({templates:[]})):call(m);}"
    )
    open_templates(page)
    page.locator('#own-new').click()
    page.locator('#own-name').fill(name)
    page.locator('#own-save').click()
    if sent:
        expect(page.locator('#own-name')).to_have_count(0)
    else:
        expect(status(page)).to_contain_text('1–40 karakterlik bir ad')
        expect(page.locator('#own-name')).to_have_value(name)
    assert page.evaluate("sent('templates/save').length") == sent


@pytest.mark.parametrize(
    ('code', 'text'),
    [
        ('limit', 'En fazla 20 şablon saklanır'),
        ('invalid', '1–40 karakterlik'),
        ('not_found', 'Bu şablon artık yok'),
        ('storage', 'dosyasına yazılamadı'),
        ('whatever', 'Home Assistant yanıt vermedi'),
    ],
)
def test_a_refused_template_says_why_and_keeps_the_name(page, code, text):
    open_templates(page)
    page.locator('#own-new').click()
    page.locator('#own-name').fill('Yaz')
    page.evaluate('code=>{refuseTemplates=code}', code)
    page.locator('#own-save').click()
    expect(status(page)).to_contain_text(text)
    expect(page.locator('#own-name')).to_have_value('Yaz')
    page.wait_for_timeout(300)
    assert page.evaluate("sent('templates/save').length") == 1


def test_the_same_name_replaces_only_after_asking(open_panel):
    page = open_panel(setup=OWN + "templates.push({...templates[0],id:'own8',name:'Yaz'});")
    open_templates(page)
    page.locator('#own-new').click()
    page.locator('#own-name').fill('Kış')
    page.locator('#own-save').click()
    page.locator('#dialog-ok').click()
    page.wait_for_function("sent('templates/save').length===1")
    assert page.evaluate("sent('templates/save')[0].template_id") == 'own7'
    page.locator('#own-edit-own8').click()
    page.locator('#own-name').fill('Kış')
    page.locator('#own-save').click()
    expect(status(page)).to_contain_text('Bu adda başka bir şablon var')
    assert page.evaluate("sent('templates/save').length") == 1


def test_a_backend_without_own_templates_shows_only_the_ready_made(open_panel):
    page = open_panel(setup='templates=null;')
    open_templates(page)
    expect(page.locator('.template')).to_have_count(4)
    expect(page.locator('#own-new')).to_have_count(0)
    expect(status(page)).to_have_count(0)


def test_templates_that_cannot_be_read_are_not_hidden(open_panel):
    page = open_panel(setup="refuseTemplates='storage';")
    open_templates(page)
    expect(status(page)).to_contain_text('dosyasına yazılamadı ya da okunamadı')


# ---- the program changed on the thermostat meanwhile


def test_a_change_elsewhere_is_combined_without_a_question(page):
    paint(page)
    page.evaluate("rows=rows.map((row,day)=>day===5?'4'.repeat(96):row);rev='c'.repeat(64)")
    poll(page)
    expect(page.locator('#outdated')).to_contain_text('Termostattaki program bu sırada değişti')
    expect(page.locator('#draft-save')).to_be_disabled()
    page.locator('#draft-compare').click()
    expect(page.locator('#dialog')).to_have_count(0)  # nothing is lost and nothing is sent
    assert day_row(page, 5) == '4' * 96
    assert day_row(page, 2)[8] == '4'
    assert commands(page) == []
    expect(page.locator('#draft-save')).to_be_enabled()


@pytest.mark.parametrize(('button', 'kept'), [('#conflict-mine', '4'), ('#conflict-device', '2')])
def test_the_user_decides_where_both_changed(page, button, kept):
    paint(page)  # Wednesday 02:00 to away
    page.evaluate("rows=rows.map((row,day)=>day===2?row.slice(0,8)+'22'+row.slice(10):row);rev='c'.repeat(64)")
    poll(page)
    expect(page.locator('#conflict')).to_contain_text('Çar 02:00–02:15')
    expect(page.locator('#conflict-mine')).to_have_text('Benimki kalsın')
    page.locator(button).click()
    assert day_row(page, 2)[8:10] == kept + '2'
    expect(page.locator('#conflict')).to_have_count(0)
    assert commands(page) == []


def test_one_message_at_a_time(page):
    """An unconfirmed setting, a changed program and a restored draft must not pile up."""
    paint(page)
    page.evaluate('losesReply=true')
    save(page)
    expect(status(page)).to_have_class('status error')
    page.evaluate("rows=rows.map((row,day)=>day===5?'4'.repeat(96):row);rev='c'.repeat(64)")
    poll(page)
    shown = page.evaluate(
        "[...ui().shadowRoot.querySelectorAll('.status.error,.notice,.surface.warn')].filter(e=>e.offsetHeight).length"
    )
    assert shown == 1


# ---- the shown day


BEFORE_MIDNIGHT, AFTER_MIDNIGHT = '2026-12-23T20:58:00Z', '2026-12-23T21:02:00Z'  # Wednesday, Thursday in Istanbul


def midnight(page):
    page.clock.set_fixed_time(AFTER_MIDNIGHT)
    poll(page)


@pytest.mark.parametrize('use', ['block', 'range', 'copy', 'change'])
def test_the_day_in_use_stays_after_midnight(open_panel, use):
    page = open_panel(now=BEFORE_MIDNIGHT)
    tab(page, 'program')
    expect(page.locator('#day-heading')).to_have_text('Çarşamba')
    if use == 'block':
        page.locator('#block-1').click()
        midnight(page)
        page.locator('#block-profile-custom').click()
    elif use == 'range':
        page.locator('summary', has_text='Aralık ekle').click()
        midnight(page)
        page.locator('#range-profile-custom').click()
        page.locator('#range-apply').click()
    elif use == 'copy':
        page.evaluate("rows[2]='5'.repeat(96)")
        poll(page)
        page.locator('summary', has_text='başka günlere').click()
        page.locator('#copy-day-6').click()
        midnight(page)
        page.locator('#copy-apply').click()
    else:
        page.locator('[data-cell="200"]').dispatch_event('click')
        page.locator('[data-paint="away"]').click()
        midnight(page)
    expect(page.locator('#day-heading')).to_have_text('Çarşamba')
    changed = page.evaluate('ui().draft.changes().flatMap(c=>c.days)')
    assert set(changed) == ({6} if use == 'copy' else {2})
    page.locator('#draft-discard').click()
    page.locator('#dialog-ok').click()


def test_the_unused_list_follows_the_day(open_panel):
    page = open_panel(now=BEFORE_MIDNIGHT)
    tab(page, 'program')
    page.locator('#block-1').click()
    page.locator('#block-1').click()  # looked at and closed again
    midnight(page)
    expect(page.locator('#day-heading')).to_have_text('Perşembe')


def test_discarding_keeps_the_day_that_was_opened(page):
    monday(page)
    page.locator('#block-1').click()
    page.locator('#block-profile-custom').click()
    page.locator('#draft-discard').click()
    page.locator('#dialog-ok').click()
    expect(page.locator('#day-heading')).to_have_text('Pazartesi')


# ---- the open range


def test_a_range_that_becomes_like_its_neighbour_stays_open(page):
    monday(page)
    page.locator('#block-2').click()
    page.locator('#block-profile-home').focus()
    page.keyboard.press('Enter')
    assert day_row(page) == '3' * 24 + '2' * 64 + '3' * 8
    assert page.evaluate('ui().shadowRoot.activeElement.id') == 'block-profile-home'
    expect(page.locator('.blockRow')).to_have_count(5)
    expect(page.locator('#block-2')).to_contain_text('09:00 – 17:00')
    expect(page.locator('#block-remove')).to_be_visible()
    page.locator('#block-profile-away').click()  # and back again
    assert day_row(page) == DAY
    page.locator('#block-profile-home').click()
    page.locator('#block-2').click()
    expect(page.locator('.blockEditor')).to_have_count(0)
    expect(page.locator('.blockRow')).to_have_count(3)  # joined once the editor is closed


def test_the_row_shows_the_times_of_the_editor(page):
    monday(page)
    page.locator('#block-1').click()
    page.locator('#block-end').select_option('72')  # into the next range at home
    expect(page.locator('#block-1')).to_contain_text('06:00 – 18:00')
    expect(page.locator('#block-1')).to_have_attribute('aria-expanded', 'true')
    expect(page.locator('#block-2')).to_contain_text('18:00 – 22:00')
    expect(page.locator('#block-end')).to_have_value('72')


def test_deleting_a_range_like_its_neighbour_only_closes_it(page):
    monday(page)
    page.locator('#block-2').click()
    page.locator('#block-profile-home').click()
    page.locator('#block-remove').click()
    expect(page.locator('.blockEditor')).to_have_count(0)
    expect(status(page)).to_have_count(0)
    assert day_row(page) == '3' * 24 + '2' * 64 + '3' * 8


# ---- the program changed just before saving


def test_only_the_button_that_helps_is_offered_after_a_refused_save(page):
    paint(page)
    page.locator('#draft-save').click()
    page.evaluate("rows[1]='5'.repeat(96);rev='c'.repeat(64)")
    page.locator('#dialog-ok').click()
    expect(status(page)).to_have_class('status error')
    expect(page.locator('#status-retry')).to_have_count(0)
    page.locator('#draft-compare').click()
    expect(status(page)).to_have_count(0)
    save(page)
    page.wait_for_function("rows[1]==='5'.repeat(96)&&rows[2][8]==='4'")


# ---- messages go when they are no longer true, and stand where the user looks


def test_a_mistake_in_a_range_is_forgotten_once_it_is_corrected(page):
    monday(page)
    page.locator('summary', has_text='Aralık ekle').click()
    page.locator('#range-day-0').click()
    page.locator('#range-apply').click()
    expect(status(page)).to_have_class('status error')
    page.locator('#range-day-3').click()
    expect(status(page)).to_have_count(0)
    page.locator('#range-start').select_option('80')
    page.locator('#range-apply').click()
    expect(status(page)).to_have_class('status error')
    page.locator('#range-end').select_option('90')
    expect(status(page)).to_have_count(0)


def test_missing_days_to_copy_to_are_forgotten_once_chosen(page):
    monday(page)
    page.locator('summary', has_text='başka günlere').click()
    page.locator('#copy-apply').click()
    expect(status(page)).to_have_class('status error')
    page.locator('#copy-day-4').click()
    expect(status(page)).to_have_count(0)


@pytest.mark.parametrize('then', ['undo', 'select', 'block'])
def test_nothing_changed_goes_with_the_next_action(page, then):
    paint(page)
    page.locator('[data-cell="200"]').dispatch_event('click')
    page.locator('[data-paint="away"]').click()
    expect(status(page)).to_have_class('status ok')
    if then == 'undo':
        page.locator('#draft-undo').click()
    elif then == 'select':
        page.locator('[data-cell="300"]').dispatch_event('click')
    else:
        page.locator('#block-0').click()
    expect(status(page)).to_have_count(0, timeout=500)


def below(page, first, second):
    """How far ``second`` begins below the end of ``first``."""
    upper, lower = page.locator(first).bounding_box(), page.locator(second).bounding_box()
    return lower['y'] - upper['y'] - upper['height']


def test_messages_about_a_template_stand_beside_it(open_panel):
    page = open_panel(setup=OWN)
    open_templates(page)
    page.locator('#own-new').click()
    page.locator('#own-save').click()
    expect(status(page)).to_contain_text('1–40 karakterlik')
    assert 0 <= below(page, '#own-name', '#panelStatus') < 24
    page.locator('#own-name').fill('Yaz')
    expect(status(page)).to_have_count(0)
    page.locator('#own-save').click()
    expect(status(page)).to_have_text('Şablon kaydedildi.')
    assert abs(below(page, '#own-new', '#panelStatus')) < 60
    page.locator('#template-office').click()
    page.wait_for_timeout(100)
    page.locator('#template-office').click()  # it is there already
    expect(status(page)).to_have_class('status ok')
    assert 0 <= below(page, '#template-office', '#panelStatus') < 90


def test_a_template_deleted_elsewhere_leaves_the_list(open_panel):
    page = open_panel(setup=OWN)
    open_templates(page)
    page.locator('#own-edit-own7').click()
    page.evaluate('templates=[]')
    page.locator('#own-save').click()
    expect(status(page)).to_contain_text('Bu şablon artık yok')
    expect(page.locator('#template-own7')).to_have_count(0)
    expect(status(page)).to_contain_text('Bu şablon artık yok')


# ---- the keyboard keeps a place when a button is gone


@pytest.mark.parametrize('button', ['#draft-save', '#draft-undo'])
def test_the_focus_goes_to_the_tab_when_the_save_bar_leaves(page, button):
    paint(page)
    page.locator(button).focus()
    page.keyboard.press('Enter')
    if button == '#draft-save':
        page.keyboard.press('Enter')  # yes
        expect(status(page)).to_have_text('Program kaydedildi.')
    expect(page.locator('.saveBar')).to_have_count(0)
    assert page.evaluate('ui().shadowRoot.activeElement?.id') == 'tab-program'


# ---- a refused command


def test_the_click_after_a_refused_command_works(page):
    """The state is read again at once, not with the next poll."""
    page.evaluate("option='away';rev='c'.repeat(64)")
    page.locator('#profile-sleep').click()
    expect(status(page)).to_contain_text('Durum bu sırada değişti')
    page.locator('#profile-sleep').click()
    expect(page.locator('#profile-sleep')).to_have_attribute('aria-checked', 'true')
    assert commands(page) == ['manual', 'manual']
