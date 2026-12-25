"""Fixtures of the end-to-end tests; everything is skipped unless COSA_E2E=1."""

from pathlib import Path
import os

import pytest

from .harness import missing_prerequisite, start_instance


def skip_reason(config) -> str | None:
    if os.environ.get('COSA_E2E') != '1':
        return 'end-to-end tests run only with COSA_E2E=1'
    if config.pluginmanager.hasplugin('homeassistant'):
        return 'pytest-homeassistant-custom-component blocks sockets; use an environment without it'
    return missing_prerequisite()


def pytest_collection_modifyitems(config, items):
    here = Path(__file__).parent
    own = [item for item in items if here in item.path.parents]
    if own and (reason := skip_reason(config)):
        for item in own:
            item.add_marker(pytest.mark.skip(reason=reason))


@pytest.fixture(scope='module')
def ha():
    """One Home Assistant with a connected device for all tests of a module."""
    with start_instance() as instance:
        yield instance


@pytest.fixture
def browser(ha):
    """A fresh desktop page with the Cosa panel."""
    page = ha.open_browser()
    yield page
    page.close()
