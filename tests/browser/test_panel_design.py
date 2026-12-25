"""What every screen of the panel must keep: nothing sticks out, controls are large enough for a finger, texts are large
and dark enough to read, every control has a name. Checked on the real panel, not on pictures."""

import json

import pytest

pytest.importorskip('playwright', reason='needs playwright and Chromium (CI "browser" job)')
from playwright.sync_api import expect  # noqa: E402

from panel_page import BY_HA, DESKTOP, FULL, PHONE, TABS, THEME, tab  # noqa: E402

# Problems of what is shown now. Colours are mixed on a canvas, so transparent layers and color-mix() are included.
PROBLEMS = r"""() => {
  const root = ui().shadowRoot, found = new Set();
  const report = (what, element) => found.add(`${what}: ${element.id || element.className?.baseVal || element.className || element.tagName} "${(element.textContent || '').trim().slice(0, 40)}"`);
  const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
  const mix = colours => {
    canvas.clearRect(0, 0, 1, 1);
    for (const colour of ['#fff', ...colours]) { canvas.fillStyle = colour; canvas.fillRect(0, 0, 1, 1); }
    return [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const light = rgb => rgb.map(v => v / 255).map(v => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [low, high] = [light(a), light(b)].sort((x, y) => x - y); return (high + 0.05) / (low + 0.05); };
  if (document.documentElement.scrollWidth > innerWidth) found.add('page is wider than the screen: ' + document.documentElement.scrollWidth);
  for (const element of root.querySelectorAll('*')) {
    const box = element.getBoundingClientRect(), style = getComputedStyle(element);
    if (!box.width || !box.height || element.closest('.sr-only, svg, option, style') || style.visibility === 'hidden') continue;
    if (box.right > innerWidth + 0.5) report(`ends at ${Math.round(box.right)} px, beyond the screen`, element);
    if (element.outerHTML.includes('undefined') && !element.children.length) report('undefined', element);
    if (element.matches('button:not(.cell), select, input, summary, a, .dialHandle') && box.height < 43.5) report(`only ${Math.round(box.height)} px high`, element);
    if (element.matches('button:not(.cell), .dialHandle') && box.width < 36) report(`only ${Math.round(box.width)} px wide`, element);
    if (element.matches('button, select, input, [role=slider], [role=listbox]')) {
      const name = element.getAttribute('aria-label') || element.labels?.[0]?.textContent || element.textContent;
      if (!name.trim()) report('has no name', element);
    }
    const hasText = [...element.childNodes].some(node => node.nodeType === 3 && node.data.trim());
    if (!hasText) continue;
    if (parseFloat(style.fontSize) < 12) report('text of ' + style.fontSize, element);
    if (element.scrollWidth > element.clientWidth + 1 && !style.display.startsWith('inline') && style.overflow !== 'hidden') report('text sticks out', element);
    if (element.closest(':disabled')) continue;
    const layers = [];
    for (let at = element; at; at = at.parentElement ?? at.getRootNode().host) layers.unshift(getComputedStyle(at).backgroundColor);
    if (element.closest('.blockNames')) layers.push(getComputedStyle(element).getPropertyValue('--fill').trim());
    const contrast = ratio(mix(layers), mix([...layers, style.color]));
    if (contrast < 4.5) report('contrast ' + contrast.toFixed(2), element);
  }
  return [...found];
}"""


def problems(page):
    return page.evaluate(PROBLEMS)


def open_everything(page):
    """Every folded part and the editors, so that they are checked as well."""
    page.evaluate("""() => {
      const panel = ui();
      panel.open = {range: true, copy: true, templates: true, statistics: true, storage: true, efficiency: true, dates: true,
        statsTable: true, technical: true};
      panel.render();
    }""")
    for selector in ('#pid-edit', '#legend-home', '#block-1', '#own-edit-own0'):
        button = page.locator(selector)
        if button.count() and button.is_enabled() and button.get_attribute('aria-expanded') == 'false':
            button.click()


STATES = {
    'normal': '',
    'schedule': "mode='schedule';",
    'pending': 'pending=true;',
    'offline': 'online=false;',
    'program by Home Assistant': BY_HA,
    'ventilation': "mode='ventilation';",
}


@pytest.mark.parametrize('state', STATES)
@pytest.mark.parametrize('language', ['tr', 'en'])
@pytest.mark.parametrize('theme', THEME)
@pytest.mark.parametrize('size', [PHONE, DESKTOP], ids=['phone', 'desktop'])
def test_every_tab_is_readable_and_usable(open_panel, size, theme, language, state):
    page = open_panel(size, setup=THEME[theme] + FULL + STATES[state], language=language)
    found = {}
    for name in TABS:
        tab(page, name)
        page.wait_for_function('!ui().busy && !ui().stats.isReading && !ui().ownTemplates.isBusy')
        found[name] = problems(page)
        open_everything(page)
        found[name + ', all open'] = problems(page)
    assert {name: list_ for name, list_ in found.items() if list_} == {}, json.dumps(
        found, ensure_ascii=False, indent=1
    )


@pytest.mark.parametrize('width', [320, 390, 768, 1024, 1600])
@pytest.mark.parametrize('language', ['tr', 'en'])
def test_no_width_and_no_font_size_breaks_the_layout(open_panel, width, language):
    """Also with a font twice as large, which is what a large system font setting does."""
    page = open_panel({'viewport': {'width': width, 'height': 800}}, setup=FULL, language=language)
    for font in ('100%', '200%'):
        page.evaluate('size => { document.documentElement.style.fontSize = size; }', font)
        for name in TABS:
            tab(page, name)
            open_everything(page)
            assert problems(page) == [], (font, name)


@pytest.mark.parametrize('language', ['tr', 'en'])
@pytest.mark.parametrize('font', ['100%', '200%'])
def test_a_long_device_name_does_not_break_the_header(open_panel, language, font):
    name = 'Üst kattaki çocuk odası termostatı (yedek, taşınınca salona alınacak)'
    setup = (
        FULL
        + f"entries=[{{entry_id:'fixture-entry',simulation:false,title:{json.dumps(name)}}},{{entry_id:'second',simulation:false,title:'Salon'}}];"
    )
    for devices in ('', 'entries=entries.slice(0,1);'):
        page = open_panel(PHONE, setup=setup + devices, language=language)
        page.evaluate('size => { document.documentElement.style.fontSize = size; }', font)
        header = page.locator('.top').bounding_box()
        assert header['width'] <= 390
        for part in ('#refresh', '.localStatus', '#tab-general', '#tab-device'):
            box = page.locator(part).bounding_box()
            assert box['x'] >= 0 and box['x'] + box['width'] <= 390, part
        shown = page.locator('#device-select' if not devices else 'h1')
        assert shown.bounding_box()['width'] >= 60, 'the name must stay recognisable'
        assert problems(page) == []


def test_the_save_bar_fits_in_the_longest_case(open_panel):
    page = open_panel(PHONE, setup=FULL, language='en')
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    tab(page, 'program')
    page.locator('#grid-day-2').click()
    page.locator('#block-1').click()
    page.locator('#block-profile-custom').click()
    expect(page.locator('.saveBar')).to_be_visible()
    for button in ('#draft-undo', '#draft-discard', '#draft-save'):
        box = page.locator(button).bounding_box()
        assert box['x'] >= 0 and box['x'] + box['width'] <= 390, button
    assert problems(page) == []


def test_reduced_motion_stops_every_animation(open_panel):
    page = open_panel({**DESKTOP, 'reduced_motion': 'reduce'}, setup=FULL + 'slow=1500;')
    page.locator('#profile-away').click()
    expect(page.locator('#profile-away')).to_have_attribute('aria-busy', 'true')
    moving = page.evaluate("""() => [...ui().shadowRoot.querySelectorAll('*')].filter(element =>
      ['', '::before', '::after'].some(part => getComputedStyle(element, part || null).animationName !== 'none')).length""")
    assert moving == 0
    page.wait_for_function('!ui().busy')
