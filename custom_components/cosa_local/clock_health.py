"""Device clock health -> HA Repairs issue (no network, no device writes).

Without internet the receiver takes its clock from the paired battery
thermostat (``hasTime: boot``). A missing clock (``na``) for a long time or a
large offset means weekly programs run at the wrong time; the user is told.
"""

from __future__ import annotations

from time import monotonic

from .const import DOMAIN

MISSING_AFTER = 10 * 60  # s of continuous ``na`` before raising
MAX_OFFSET = 5 * 60  # s absolute offset to the HA clock


class ClockHealth:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self._missing_since: float | None = None

    def problem(self, source: str | None, offset: int | None) -> str | None:
        """``missing`` / ``drift`` / None. Unknown state never raises an issue:
        an unknown offset (None, e.g. no usable device time zone) is no drift."""
        now = self.clock()
        if source == 'na':
            if self._missing_since is None:
                self._missing_since = now
            return 'missing' if now - self._missing_since >= MISSING_AFTER else None
        self._missing_since = None
        if source in ('boot', 'nuvia') and offset is not None and abs(offset) > MAX_OFFSET:
            return 'drift'
        return None


def _notice(found, offset):
    """(translation key, placeholders) for the Repairs issue; None: no issue."""
    if found is None:
        return None
    if found == 'missing':
        return 'device_clock_missing', {}
    hours, minutes = divmod(round(abs(offset) / 60), 60)
    key = 'device_clock_fast' if offset > 0 else 'device_clock_slow'
    return key, {'hours': str(hours), 'minutes': str(minutes)}


def attach(hass, entry, runtime):
    """Return a tick callback that keeps one Repairs issue up to date."""
    from homeassistant.helpers import issue_registry as ir  # the rest also runs without HA

    health, state = ClockHealth(), {'shown': None}
    issue_id = 'device_clock_' + entry.entry_id

    def tick():
        if runtime.auto is None or runtime.closed:
            return
        if not runtime.controller.session_alive():
            return  # keep the last verdict while disconnected
        source, offset = runtime.device_clock()
        notice = _notice(health.problem(source, offset), offset)
        if notice == state['shown']:
            return
        state['shown'] = notice
        if notice is None:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
        else:
            ir.async_create_issue(
                hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=notice[0],
                translation_placeholders=notice[1],
            )

    def remove():
        ir.async_delete_issue(hass, DOMAIN, issue_id)

    return tick, remove
