"""Make this repository's custom_components win over the plugin's testing_config.

The test modules here skip (pytest.importorskip) when homeassistant is missing.
"""
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import custom_components  # noqa: E402,F401  (cached before the hass fixture adds testing_config)
