"""Optional HA-side control authority (opt-in, default off).

Two behaviours, both driven from the normal confirmed, session-bound, fail-closed
command path. Nothing new is ever sent to the device: every correction is the same
``manual``/profile command a user can issue from the climate entity.

- ``manual_guard``: keep the receiver in manual. After a receiver power-on it comes
  up in ``station`` mode on its own; when a manual profile was in effect, restore it.
- ``ha_schedule``: HA, not the device firmware clock, decides the active profile.
  Each HA-clock 15-minute slot of the weekly program selects a manual profile. The
  device clock is then irrelevant to scheduling. A change is issued only at a
  scheduled transition (the slot's profile changed) or when the device has left
  manual, so a manual hold between transitions is left alone. ``ha_schedule`` implies
  ``manual_guard``.

Never acts during open-window, ventilation or rollback states.
"""
from __future__ import annotations

import logging
import time as _time

from .protocol_core import protocol as p

_LOGGER = logging.getLogger(__name__)

# Minimum seconds between corrections, so a deferred/stale attempt is not retried
# in a tight loop. Slots are 15 minutes, so this is ample.
MIN_INTERVAL = 25.0


class LocalControl:
    def __init__(self, runtime, entry, *, monotonic=_time.monotonic):
        self.runtime = runtime
        self.entry = entry
        self._monotonic = monotonic
        self._last_action: float | None = None
        self._intent: str | None = None            # manual profile to hold/restore
        self._applied: str | None = None  # last scheduled profile the device reached
        self._busy = False

    @property
    def ha_schedule(self) -> bool:
        return bool(self.entry.options.get('ha_schedule'))

    @property
    def manual_guard(self) -> bool:
        return bool(self.entry.options.get('manual_guard')) or self.ha_schedule

    @property
    def active(self) -> bool:
        return self.manual_guard or self.ha_schedule

    @staticmethod
    def _slot(local_dt) -> tuple[int, int]:
        return local_dt.weekday(), (local_dt.hour * 60 + local_dt.minute) // 15

    def desired(self, snap, local_dt) -> str | None:
        """Profile HA wants held now, or None to leave the device untouched."""
        if snap is None or snap.open_window_state or snap.rollback or snap.rollback_at:
            return None
        if snap.mode == 'ventilation':
            return None
        if snap.mode == 'manual' and snap.option in p.PROFILES:
            self._intent = snap.option
        if self.ha_schedule:
            day, slot = self._slot(local_dt)
            try:
                prof = snap.program.profile_at(day, slot)
            except (ValueError, IndexError):
                return None
            if prof not in p.PROFILES:
                return None
            if snap.mode == 'manual' and snap.option == prof:
                self._intent = self._applied = prof
                return None  # already on the scheduled profile
            if snap.mode == 'manual' and self._applied is None:
                # First look after an HA restart/reload: a manual hold that was
                # set before is kept until the next scheduled transition.
                self._applied = prof
            if snap.mode == 'manual' and self._applied == prof:
                return None  # mid-block manual hold; do not fight it
            self._intent = prof
            return prof
        # manual_guard only: restore the held profile after an autonomous revert.
        if snap.mode == 'station' and self._intent in p.PROFILES:
            return self._intent
        return None

    async def tick(self, local_dt) -> None:
        if not self.active or self._busy:
            return
        want = self.desired(self.runtime.snapshot(), local_dt)
        if want is None:
            return
        now = self._monotonic()
        if self._last_action is not None and now - self._last_action < MIN_INTERVAL:
            return
        self._busy = True
        self._last_action = now
        try:
            await self.runtime.execute('manual', profile=want)
            if self.ha_schedule:
                self._applied = want  # a failed write leaves the transition pending
            _LOGGER.info('Cosa Local: HA control set manual profile %s',
                         want if isinstance(want, str) and want.isalnum() else '?')
        except Exception as err:  # never raise into the timer
            _LOGGER.debug('Cosa Local: HA control correction deferred (%s)', type(err).__name__)
        finally:
            self._busy = False
