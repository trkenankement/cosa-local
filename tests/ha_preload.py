"""Let pytest-homeassistant-custom-component 0.13.375 run on Home Assistant 2026.12.

pytest.ini loads this module with ``-p``, so it runs before the entry-point
plugins. Without Home Assistant (the unit-test environment) it does nothing.

The harness release is built for Home Assistant 2026.10.4; no release for
2026.12 exists yet. Two things in it break on 2026.12:

* Home Assistant now makes ``import httpx`` resolve to httpx2 in its package
  ``__init__`` and refuses to start if httpx was imported first. The harness
  imports respx, and with it httpx, before homeassistant. Importing the bare
  ``homeassistant`` package here fixes the order; it imports nothing else of
  Home Assistant, so the harness still patches json, the recorder and the clock
  before any other Home Assistant module loads.
* The harness imports the private ``_clear_logger_overwrites`` from
  ``homeassistant.components.logger``, which 2026.12 keeps only in
  ``logger.helpers``. It is put back on the package when the package loads.

Remove this module once a harness release for 2026.12 is out.
"""

import importlib.abc
import importlib.util
import sys

try:
    import homeassistant  # noqa: F401
except ImportError:
    homeassistant = None

_LOGGER_PACKAGE = 'homeassistant.components.logger'


class _LoggerLoader(importlib.abc.Loader):
    def __init__(self, loader):
        self._loader = loader

    def create_module(self, spec):
        return self._loader.create_module(spec)

    def exec_module(self, module):
        self._loader.exec_module(module)
        if not hasattr(module, '_clear_logger_overwrites'):
            from homeassistant.components.logger import helpers

            if hasattr(helpers, '_clear_logger_overwrites'):
                module._clear_logger_overwrites = helpers._clear_logger_overwrites


class _LoggerFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname != _LOGGER_PACKAGE:
            return None
        sys.meta_path.remove(self)
        spec = importlib.util.find_spec(fullname)
        if spec is not None and spec.loader is not None:
            spec.loader = _LoggerLoader(spec.loader)
        return spec


if homeassistant is not None and _LOGGER_PACKAGE not in sys.modules:
    sys.meta_path.insert(0, _LoggerFinder())
