"""The panel's modules load in a real Home Assistant, also after an update of the integration."""

import json

import pytest

from .harness import start_instance

ASSETS = '/cosa_local_assets/'
OLD_TITLE, NEW_TITLE = 'Nasıl ısıtsın?', 'Nasıl ısıtsın? (yeni)'


@pytest.fixture
def ha():
    """Its own instance: the test changes the installed files."""
    with start_instance(device=False) as instance:
        instance.add_simulation()
        yield instance


def requested_modules(browser, reload=True):
    """Addresses of the panel's modules in one visit, with their status."""
    seen = {}
    browser.page.on(
        'response', lambda answer: seen.update({answer.url: answer.status}) if ASSETS in answer.url else None
    )
    if reload:
        browser.page.reload()
    browser.wait_panel()
    return seen


def update_integration(ha, version):
    """What an update does: a new version number and changed modules."""
    folder = ha.config_dir / 'custom_components' / 'cosa_local'
    manifest = json.loads((folder / 'manifest.json').read_text('utf-8'))
    (folder / 'manifest.json').write_text(json.dumps({**manifest, 'version': version}), 'utf-8')
    texts = folder / 'frontend' / 'texts.js'
    source = texts.read_text('utf-8')
    assert OLD_TITLE in source
    texts.write_text(source.replace(f"'{OLD_TITLE}'", f"'{NEW_TITLE}'"), 'utf-8')


def folders(addresses):
    return {address.split(ASSETS)[1].split('/')[0] for address in addresses}


def test_modules_load_before_and_after_an_update(ha):
    browser = ha.open_browser()
    before = requested_modules(browser)
    modules = {path.name for path in (ha.config_dir / 'custom_components/cosa_local/frontend').iterdir()}
    assert {address.rsplit('/', 1)[1] for address in before} == modules
    assert set(before.values()) <= {200, 304}
    assert len(folders(before)) == 1
    assert OLD_TITLE in browser.text()

    update_integration(ha, '99.0.0')
    ha.restart_home_assistant()
    after = requested_modules(browser)
    assert set(after.values()) <= {200, 304}
    assert len(folders(after)) == 1
    assert folders(after).pop().startswith('99.0.0-')
    assert {address.rsplit('/', 1)[1] for address in after} == modules
    browser.wait_text(NEW_TITLE)
    assert 'v99.0.0' in browser.text()
    assert browser.panel_errors == []


def test_page_that_stays_open_during_an_update_keeps_working(ha):
    browser = ha.open_browser()
    update_integration(ha, '99.0.1')
    ha.restart_home_assistant()
    # Home Assistant replaces the panel while reconnecting; a locator looks for the current one again each time.
    browser.panel.locator('main', has_text='v99.0.1').wait_for(timeout=60000)
    browser.click('#profile-away')
    assert browser.page.locator('#profile-away').get_attribute('aria-checked') == 'true'
    assert browser.panel_errors == []
    browser.page.reload()
    browser.wait_panel()
    browser.wait_text(NEW_TITLE)
