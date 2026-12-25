"""The Statistics tab: the period, the chart and its numbers, the comparison and the file."""

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from panel_page import DESKTOP, FULL, PHONE, tab  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

THREE_DAYS = (
    FULL
    + """Object.assign(stats,{valid:259200,heat:54000,ratio:0.208,coverage:1,series:[
  {label:'2026-12-01',seconds:3600,valid:86400,room:20.5,target:21},
  {label:'2026-12-03',seconds:7200,valid:86400,room:1.23456,target:21},
  {label:'2026-12-04',seconds:43200,valid:86400,room:21.5,target:22}]});"""
)


def statistics(open_panel, setup=FULL, size=DESKTOP, language='tr', period=None):
    page = open_panel(size, setup=setup, language=language)
    tab(page, 'statistics')
    if period:
        page.locator('#stats-' + period).click()
    page.wait_for_function('ui().stats.current&&!ui().stats.isReading')
    return page


# ---- the chart


@pytest.mark.parametrize(
    ('language', 'described'),
    [
        ('tr', ['1 Ara, 1 sa 0 dk, oda 20,5 °C, hedef 21,0 °C', '2 Ara, kayıt yok']),
        ('en', ['1 Dec, 1 h 0 min, room 20.5 °C, target 21.0 °C', '2 Dec, no records']),
    ],
)
def test_the_chart_can_be_read_with_the_keyboard(open_panel, language, described):
    page = statistics(open_panel, THREE_DAYS, language=language)
    if language == 'en':
        described = [
            text.replace(
                '1 Dec', page.evaluate("ui().format.date('2026-12-01',{day:'numeric',month:'short'})")
            ).replace('2 Dec', page.evaluate("ui().format.date('2026-12-02',{day:'numeric',month:'short'})"))
            for text in described
        ]
    chart = page.get_by_role('listbox')
    chart.focus()
    for key, column in (('ArrowRight', 0), ('ArrowRight', 1), ('End', 3), ('ArrowRight', 3), ('Home', 0)):
        page.keyboard.press(key)
        picked = page.locator('.column[aria-selected=true]')
        expect(picked).to_have_count(1)
        assert picked.evaluate('e=>[...e.parentElement.children].indexOf(e)') == column
        assert chart.get_attribute('aria-activedescendant') == picked.get_attribute('id')
    assert (
        page.locator('.column').evaluate_all("list=>list.slice(0,2).map(e=>e.getAttribute('aria-label'))") == described
    )
    expect(page.locator('.chartTip b')).to_have_text(described[0].split(', ')[1])
    page.keyboard.press('Escape')
    expect(page.locator('.chartTip')).to_have_count(0)


def test_a_mouse_and_a_finger_show_the_same_numbers(open_panel):
    page = statistics(open_panel, THREE_DAYS)
    page.locator('.column').nth(2).hover()
    expect(page.locator('.chartTip')).to_contain_text('2 sa 0 dk')
    page.mouse.move(5, 5)
    expect(page.locator('.chartTip')).to_have_count(0)
    phone = statistics(open_panel, THREE_DAYS, PHONE)
    phone.locator('.column').nth(2).tap()
    expect(phone.locator('.chartTip')).to_contain_text('2 sa 0 dk')
    expect(phone.locator('.chartTip')).to_contain_text('3 Ara')


def test_a_day_without_records_keeps_its_place(open_panel):
    page = statistics(open_panel, THREE_DAYS)
    heights = page.locator('.column i').evaluate_all('list=>list.map(e=>Math.round(e.getBoundingClientRect().height))')
    assert len(heights) == 4 and heights[1] == 0 and heights[2] == pytest.approx(2 * heights[0], abs=1)


def test_the_numbers_are_also_a_table(open_panel):
    page = statistics(open_panel, THREE_DAYS)
    page.locator('#stats-table').click()
    assert page.locator('#stats-values tbody tr').all_inner_texts() == [
        '1 Ara\t1 sa 0 dk\t20,5 °C\t21,0 °C',
        '2 Ara\tkayıt yok\t—\t—',
        '3 Ara\t2 sa 0 dk\t1,2 °C\t21,0 °C',
        '4 Ara\t12 sa 0 dk\t21,5 °C\t22,0 °C',
    ]


def test_a_year_is_shown_by_month(open_panel):
    page = statistics(
        open_panel,
        FULL
        + """stats.series=Array.from({length:120},(_,i)=>({
      label:new Date(Date.UTC(2026,7,1+i)).toISOString().slice(0,10),seconds:3600,valid:86400,room:21,target:21}));""",
    )
    assert page.locator('.column').count() == 4
    page.locator('#stats-table').click()
    expect(page.locator('#stats-values tbody tr').first).to_have_text('Ağustos 202631 sa 0 dk21,0 °C21,0 °C')


# ---- the numbers beside it


def test_the_daily_mean_stands_first_and_the_sum_below(open_panel):
    page = statistics(open_panel, THREE_DAYS)
    expect(page.locator('.statHero .big')).to_have_text('5 sa 0 dk')
    expect(page.locator('.statHero')).to_contain_text('günde ortalama · toplam 15 sa 0 dk')


@pytest.mark.parametrize(
    ('period', 'part', 'language', 'text'),
    [
        (
            'year',
            {'heat': 666000 + 7200, 'coverage': 1},
            'tr',
            'Geçen yıl aynı güne kadar: 187 sa 0 dk. Bu yıl 2 sa 0 dk daha az.',
        ),
        (
            'year',
            {'heat': 666000 - 3600, 'coverage': 1},
            'en',
            'Last year up to the same day: 184 h 0 min. This year is 1 h 0 min more.',
        ),
        ('1', {'heat': 666000 + 30, 'coverage': 1}, 'tr', 'Dün bu saate kadar: 185 sa 0 dk. Bugün hemen hemen aynı.'),
        (
            '1',
            {'heat': 3600, 'coverage': 0.5},
            'tr',
            'Dün bu saate kadar: 1 sa 0 dk. Kayıtlar eksik olduğu için fark hesaplanmadı.',
        ),
        ('year', None, 'tr', None),
    ],
)
def test_only_equally_long_parts_are_compared(open_panel, period, part, language, text):
    page = statistics(open_panel, FULL, language=language)
    page.evaluate('part=>{stats.comparison={heat:999999,coverage:1,same_part:part}}', part)
    page.evaluate('year=>{stats.years=year?[]:undefined}', period == 'year')
    page.locator('#stats-' + period).click()
    page.wait_for_function('ui().stats.current&&!ui().stats.isReading')
    line = page.locator('#stats-comparison')
    if text is None:
        expect(line).to_have_count(0)
        expect(page.locator('main')).not_to_contain_text('277 sa')  # the whole year before
    else:
        expect(line).to_have_text(text)


def test_an_answer_of_the_previous_version_has_no_comparison(open_panel):
    page = statistics(open_panel, FULL + 'stats.comparison={heat:3600,coverage:1};', period='year')
    expect(page.locator('#stats-comparison')).to_have_count(0)


def test_the_tolerance_is_a_choice_and_keeps_the_page(open_panel):
    page = statistics(open_panel)
    page.evaluate(
        '()=>{const call=fakeHass.callWS;fakeHass.callWS=async m=>{const a=await call(m);if(m.tolerance===1){await pause(400);a.comfort=0.99;}return a;};}'
    )
    page.locator('#tolerance-1').click()
    expect(page.locator('.comfort')).to_contain_text(
        'en çok 0,5 °C altında'
    )  # still the numbers of the previous choice, and named so
    expect(page.locator('.chart')).to_have_count(1)
    expect(page.locator('.comfort')).to_contain_text(
        'Sürenin %99 kadarında oda yeterince sıcaktı: hedefte, üstünde ya da en çok 1,0 °C altında.'
    )
    assert page.evaluate("sent('statistics').at(-1).tolerance") == 1


def test_a_warm_day_without_heating(open_panel):
    page = statistics(
        open_panel,
        FULL + "Object.assign(stats,{heat:0,comfort:1,above:0.9,efficiency:{available:false,reason:'no_heating'}});",
    )
    expect(page.locator('.comfort .statVal')).to_have_text('%100')
    expect(page.locator('#comfort-above')).to_have_text(
        'Sürenin %90 kadarında oda hedeften 0,5 °C ve daha fazla sıcaktı.'
    )
    expect(page.locator('#stats-efficiency')).to_contain_text('neredeyse hiç ısıtma gerekmedi')


# ---- the period


def test_the_period_is_a_list_on_a_phone(open_panel):
    page = statistics(open_panel, size=PHONE)
    page.locator('#stats-period').select_option('year')
    page.wait_for_function("sent('statistics').at(-1).days==='year'")
    page.locator('#stats-period').select_option('custom')
    page.locator('#stats-start').fill('2025-11-01')
    page.locator('#stats-end').fill('2025-11-03')
    page.locator('#stats-custom').click()
    expect(page.locator('#shown-range')).to_have_text('1 Kasım 2025 – 3 Kasım 2025')
    expect(page.locator('#stats-period')).to_have_value('custom')
    page.locator('#stats-period').select_option('7')
    page.wait_for_function("sent('statistics').at(-1).days===7")
    expect(page.locator('#stats-start')).to_have_count(0)


# ---- the file


@pytest.mark.parametrize(
    ('language', 'lines'),
    [
        (
            'tr',
            [
                'Dönem;Isıtma (sn);Kayıtlı süre (sn);Ortalama oda (°C);Ortalama hedef (°C)',
                '2026-12-01;3600;86400;20,5;21',
                '2026-12-02;kayıt yok;0;;',
                '2026-12-03;7200;86400;1,23;21',
                '2026-12-04;43200;86400;21,5;22',
            ],
        ),
        (
            'en',
            [
                'Period,Heating (s),Recorded time (s),Mean room (°C),Mean target (°C)',
                '2026-12-01,3600,86400,20.5,21',
                '2026-12-02,no records,0,,',
                '2026-12-03,7200,86400,1.23,21',
                '2026-12-04,43200,86400,21.5,22',
            ],
        ),
    ],
)
def test_the_file_opens_in_the_users_spreadsheet(open_panel, language, lines):
    page = statistics(open_panel, THREE_DAYS, language=language)
    page.locator('summary', has_text='Kayıtları indir' if language == 'tr' else 'Download or delete').click()
    with page.expect_download() as download:
        page.locator('#stats-csv').click()
    assert download.value.suggested_filename == 'cosa-2026-12-01_2026-12-04.csv'
    content = download.value.path().read_bytes()
    assert content.startswith(b'\xef\xbb\xbf')  # Excel takes it for another encoding without this mark
    assert content.decode('utf-8-sig').split('\r\n') == lines


def test_deleting_asks_and_says_when_it_failed(open_panel):
    page = statistics(
        open_panel,
        FULL
        + """const other=fakeHass.callWS;window.clears=0;
      fakeHass.callWS=m=>m.type.endsWith('/clear')?(clears++,Promise.reject({code:'storage'})):other(m);""",
    )
    page.locator('summary', has_text='Kayıtları indir').click()
    page.locator('#stats-clear').click()
    expect(page.locator('#dialog-text')).to_contain_text('Bu işlem geri alınamaz.')
    page.locator('#dialog-ok').click()
    expect(page.locator('#panelStatus')).to_contain_text('İstatistikler silinemedi.')
    assert page.evaluate('clears') == 1


# ---- what is missing or still running


NOW = '2026-12-04T09:00:00Z'  # 12:00 in Istanbul


def test_a_question_about_the_clock_is_told_with_the_way_to_answer(open_panel):
    page = statistics(open_panel, FULL + 'stats.clock_question=true;')
    expect(page.locator('#clock-question')).to_contain_text('saat')
    expect(page.locator('#clock-question a')).to_have_attribute('href', '/config/repairs')
    page.evaluate('stats.clock_question=false')
    page.locator('#stats-refresh').click()
    expect(page.locator('#clock-question')).to_have_count(0)


@pytest.mark.parametrize(('missing', 'columns'), [(['2026-12-02'], 4), (['2026-12-02', '2026-12-05', '2026-12-06'], 6)])
def test_only_today_is_called_unfinished(open_panel, missing, columns):
    page = open_panel(setup=THREE_DAYS, now='2026-12-06T09:00:00Z')
    page.evaluate('missing=>{stats.without_records=missing}', missing)
    tab(page, 'statistics')
    expect(page.locator('.column')).to_have_count(columns)
    expect(page.locator('.column.running')).to_have_count(int(columns == 6))
    expect(page.get_by_text('Son sütun henüz bitmedi.')).to_have_count(int(columns == 6))


def test_a_partly_recorded_day_is_marked(open_panel):
    page = statistics(open_panel, THREE_DAYS + 'Object.assign(stats.series[0],{recorded_hours:6,expected_hours:24});')
    page.locator('.column').first.hover()
    expect(page.locator('.chartTip')).to_contain_text('24 saatin 6,0 saati kayıtlı')
    page.locator('#stats-table').click()
    expect(page.locator('#stats-values tbody tr').first).to_contain_text('24 saatin 6,0 saati kayıtlı')
    expect(page.locator('#stats-values tbody tr').last).not_to_contain_text('kayıtlı')


def choose_dates(page, start, end):
    page.locator('#stats-dates').click()
    page.locator('#stats-start').fill(start)
    page.locator('#stats-end').fill(end)
    page.locator('#stats-custom').click()
    page.wait_for_function("ui().stats.period==='custom'&&ui().stats.current&&!ui().stats.isReading")


@pytest.mark.parametrize(('day', 'asked'), [('2026-12-04', 1), ('2026-12-03', 'yesterday'), ('2026-12-01', 'custom')])
def test_one_chosen_day_has_no_daily_mean(open_panel, day, asked):
    page = open_panel(setup=THREE_DAYS, now=NOW)
    tab(page, 'statistics')
    choose_dates(page, day, day)
    assert page.evaluate("sent('statistics').at(-1).days") == asked
    expect(page.locator('.statHero')).not_to_contain_text('günde ortalama')
    expect(page.locator('.statHero .big')).to_have_text('15 sa 0 dk')


def test_chosen_dates_are_there_at_the_next_visit(open_panel):
    page = open_panel(setup=THREE_DAYS, now=NOW)
    tab(page, 'statistics')
    choose_dates(page, '2026-12-01', '2026-12-03')
    page.evaluate('ui().remove();mount()')
    tab(page, 'statistics')
    expect(page.locator('#shown-range')).to_have_text('1 Aralık 2026 – 3 Aralık 2026')
    expect(page.locator('#stats-start')).to_have_value('2026-12-01')


def test_deleting_says_that_it_is_done(open_panel):
    page = statistics(
        open_panel,
        FULL + "const other=fakeHass.callWS;fakeHass.callWS=m=>m.type.endsWith('/clear')?Promise.resolve({}):other(m);",
    )
    page.locator('summary', has_text='Kayıtları indir').click()
    page.locator('#stats-clear').click()
    page.locator('#dialog-ok').click()
    expect(page.locator('#panelStatus')).to_have_text('Kayıtlar silindi.')


@pytest.mark.parametrize('size', [PHONE, DESKTOP])
@pytest.mark.parametrize('font', [16, 32])
def test_the_names_stand_below_their_columns_without_touching(open_panel, size, font):
    page = open_panel(size, setup=FULL)
    page.evaluate("font=>{document.documentElement.style.fontSize=font+'px'}", font)
    tab(page, 'statistics')
    page.locator('.columnName').first.wait_for()
    boxes = page.locator('.columnName').evaluate_all(
        """list=>list.map(e=>{const a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();
        return [a.left,a.right,a.left+a.width/2-b.left-b.width/2];})"""
    )
    assert all(abs(offset) < 1 for *_, offset in boxes)
    assert all(left[1] < right[0] for left, right in zip(boxes, boxes[1:], strict=False))
    assert boxes[-1][1] <= size['viewport']['width']


# ---- this year and the last one


YEARS = (
    FULL
    + """stats.years=[
  {month:1,now:{heat_per_day:21600,room:21.5,outdoor:4.2},before:{heat_per_day:25200,room:22,outdoor:3.1}},
  {month:2,now:{heat_per_day:18000,room:21.4,outdoor:null},before:null}];"""
)


def test_two_years_stand_side_by_side(open_panel):
    page = statistics(open_panel, YEARS)
    table = page.locator('#stats-years table')
    year = page.evaluate('()=>Number(ui().stats.today().slice(0,4))')
    assert table.locator('th[scope=col]').all_inner_texts() == ['Ay', str(year), str(year - 1)]
    assert [' '.join(row.split()) for row in table.locator('tbody tr').all_inner_texts()] == [
        'Ocak 6 sa 0 dk dışarısı 4,2 °C · oda 21,5 °C 7 sa 0 dk dışarısı 3,1 °C · oda 22,0 °C',
        'Şubat 5 sa 0 dk oda 21,4 °C kayıt yok',
    ]


def test_the_first_year_says_what_will_come(open_panel):
    page = statistics(open_panel, YEARS + 'stats.years.forEach(month=>{month.before=null});', language='en')
    expect(page.locator('#stats-years')).to_contain_text('No records of these months last year.')
    expect(page.locator('#stats-years table')).to_have_count(0)


def test_other_periods_have_no_table_of_years(open_panel):
    expect(statistics(open_panel, FULL).locator('#stats-years')).to_have_count(0)


@pytest.mark.parametrize('screen', [None, PHONE], ids=['desktop', 'phone'])
def test_three_years_of_months_fit(open_panel, screen):
    page = statistics(
        open_panel,
        FULL
        + """stats.series=Array.from({length:1090},(_,i)=>({
      label:new Date(Date.UTC(2024,0,1+i)).toISOString().slice(0,10),seconds:3600,valid:86400,room:21,target:21}));""",
        *([screen] if screen else []),
    )
    assert page.locator('.column').count() == 36
    boxes = [name.bounding_box() for name in page.locator('.columnName').all()]
    assert all(left['x'] + left['width'] <= right['x'] for left, right in zip(boxes, boxes[1:]))
    assert page.locator('.columnName').first.inner_text() == 'Oca 24'


def test_the_periods_do_not_repeat_each_other(open_panel):
    names = statistics(open_panel, FULL).locator('[id^=stats-][aria-pressed]').all_inner_texts()
    assert names == ['Bugün', 'Dün', '7 gün', '30 gün', '365 gün', 'Bu yıl']


def test_choosing_another_period_keeps_the_page(open_panel):
    """The numbers of this year stay until the new ones arrive; so do the words beside them."""
    page = statistics(
        open_panel, YEARS + 'stats.comparison={heat:1,coverage:1,same_part:{heat:3600,coverage:1}};', period='year'
    )
    line = page.locator('#stats-comparison')
    expect(line).to_contain_text('Geçen yıl aynı güne kadar')
    page.evaluate('()=>{ui().stats.period=30;ui().render()}')
    expect(page.locator('main')).to_be_visible()
    expect(page.locator('#stats-30')).to_have_attribute('aria-pressed', 'true')
