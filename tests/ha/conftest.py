"""Make this repository's custom_components win over the plugin's testing_config.

The test modules here skip (pytest.importorskip) when homeassistant is missing.
"""
import sys
from pathlib import Path

import pytest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import custom_components  # noqa: E402,F401  (cached before the hass fixture adds testing_config)


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    """A fresh HA config folder per test.

    The plugin's default is its own package folder, shared by every test and
    every run: a startup file or .storage/cosa_local left there by one test
    (for instance one that failed before its cleanup) changed the result of
    the next.
    """
    return hass_tmp_config_dir
