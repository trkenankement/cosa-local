"""Fixtures for the tests that open the panel through panel_page."""

import os

import pytest


@pytest.fixture(scope='module')
def chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get('COSA_TEST_CHROMIUM') or None, args=['--no-sandbox']
        )
        yield browser
        browser.close()


@pytest.fixture
def open_panel(chromium):
    """Opens the panel; ``setup`` is JavaScript that runs before it, on every load, ``now`` a time that stands still."""
    import panel_page  # needs playwright, which other tests run without
    import test_weekly_panel as base

    contexts, errors = [], []

    def open_page(options=panel_page.DESKTOP, setup='', language='tr', now=None):
        context = chromium.new_context(**options)
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(4000)
        if now:
            page.clock.set_fixed_time(now)
        page.on('pageerror', lambda error: errors.append(str(error)))
        script = f"{panel_page.BACKEND}\nfakeHass.language='{language}';\n{setup}"
        base.serve(page, panel_page.PAGE % (base.FIXTURE, script))
        page.goto(base.ORIGIN)
        page.wait_for_selector('#tab-general')
        page.wait_for_function('!ui().busy')
        return page

    yield open_page
    for context in contexts:
        context.close()
    assert errors == []


@pytest.fixture
def page(open_panel):
    return open_panel()
