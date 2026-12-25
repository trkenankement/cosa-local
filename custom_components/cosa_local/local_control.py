"""Optional HA-side control authority (opt-in, default off).

Two behaviours, both driven from the normal confirmed, session-bound, fail-closed
command path. Nothing new is ever sent to the device: every correction is the same
``manual``/profile command a user can issue from the climate entity.

- ``manual_guard``: keep the receiver in manual. After a receiver power-on it comes
  up in ``station`` mode on its own; when a manual profile was in effect, restore it.
- ``ha_schedule``: HA, not the device firmware clock, decides the active profile.
  Each HA-clock 15-minute slot of the weekly program selects a manual profile. The
  device clock is then irrelevant to scheduling. A change is issued only at a
  scheduled transition (the slot's profile changed), when the option is switched on
  or when the device has left manual, so a manual hold between transitions is left
  alone. "Weekly program" chosen by the user ends the hold: ``running_profile``. ``ha_schedule`` implies ``manual_guard``.
  The slot of the last change is stored, so a transition missed while HA was off is
  made up for after the start.

Never acts during open-window, ventilation or rollback states.
"""

from __future__ import annotations

import asyncio
import logging
import time as _time

from .protocol_core import protocol as p
from .protocol_core.runtime import describe

_LOGGER = logging.getLogger(__name__)

# Minimum seconds between corrections, so a deferred/stale attempt is not retried
# in a tight loop. Slots are 15 minutes, so this is ample.
MIN_INTERVAL = 25.0
WEEK = 7 * 96  # slots
CLOCK_SETTLES = 15 * 60  # s after the start in which the machine may still correct its clock


class LocalControl:
    def __init__(self, runtime, entry, *, monotonic=_time.monotonic):
        self.runtime = runtime
        self.entry = entry
        self._monotonic = monotonic
        self._started = monotonic()
        self._last_action: float | None = None
        self._intent: str | None = None  # manual profile to hold/restore
        self._applied: str | None = None  # last scheduled profile the device reached
        self._slot_seen: int | None = None  # last slot in which the device was in order
        self._mark: int | None = None  # what is stored of it: changes only when the program does something
        self._was_scheduled = self.ha_schedule  # a restart is not a switch-on
        self._apply_slot = False  # just switched on: the running slot is still to be applied
        self.last_action = None
        self.store = None
        self._saved: object = {'profile': None}
        self._busy = False
        self._closing = False
        self._lock = asyncio.Lock()

    @property
    def ha_schedule(self) -> bool:
        return bool(self.entry.options.get('ha_schedule'))

    @property
    def manual_guard(self) -> bool:
        return bool(self.entry.options.get('manual_guard')) or self.ha_schedule

    @property
    def active(self) -> bool:
        return self.manual_guard or self.ha_schedule

    def running_profile(self) -> str | None:
        """Profile of the running slot while HA runs the weekly program."""
        snap = self.runtime.snapshot()
        if not self.ha_schedule or snap is None:
            return None
        return snap.program.profile_at(*self.slot(self.runtime.local_now()))

    @staticmethod
    def slot(local_dt) -> tuple[int, int]:
        return local_dt.weekday(), (local_dt.hour * 60 + local_dt.minute) // 15

    async def attach(self, store):
        self.store = store
        if hasattr(self.entry, 'add_update_listener'):
            self.entry.async_on_unload(self.entry.add_update_listener(self._options_changed))
        if hasattr(store, 'hass'):
            from .verified_storage import blocked

            if blocked(store, 'guard_storage'):
                self._saved = object()
                await self._persist()
                return
        try:
            data = await store.async_load()
        except Exception as err:
            if hasattr(store, 'hass'):
                from .verified_storage import report

                report(store, 'guard_storage', True)
                self._saved = object()
            _LOGGER.warning('Manual profile could not be loaded (%s)', type(err).__name__)
            return
        if not isinstance(data, dict):
            return
        profile, slot = data.get('profile'), data.get('slot')
        if not isinstance(profile, str) or profile not in p.PROFILES:
            profile = None
        if type(slot) is not int:
            slot = None
        if profile is None and slot is None:
            return
        self._saved = data
        if self.ha_schedule:
            self._slot_seen = self._mark = slot
        elif self.active:
            self._intent = profile
        await self._persist()

    async def _options_changed(self, _hass, _entry):
        """Act on a changed option now instead of at the next timer tick."""
        from homeassistant.util import dt as dt_util  # this module also runs without HA

        await self.tick(dt_util.now())

    async def _persist(self):
        data: dict[str, str | int | None] = {'profile': None}
        if self.ha_schedule:
            if self._mark is not None:
                data['slot'] = self._mark
        elif self.active:
            data['profile'] = self._intent
        if self.store is None or self._saved == data:
            return
        try:
            if hasattr(self.store, 'hass') and isinstance(self.store.key, str):
                from .verified_storage import save_checked

                await save_checked(self.store, 'guard_storage', data)
            else:
                await self.store.async_save(data)
            self._saved = data
        except Exception as err:
            _LOGGER.warning('Manual profile could not be saved (%s)', type(err).__name__)

    def _absolute(self, local_dt) -> int:
        return local_dt.toordinal() * 96 + self.slot(local_dt)[1]

    def _clock_is_behind(self, current: int) -> bool:
        """The clock of a just started machine may still be late. Later on it is
        the stored slot that was wrong."""
        settling = self._monotonic() - self._started < CLOCK_SETTLES
        return settling and self._slot_seen is not None and current < self._slot_seen

    def _see(self, current: int, changed: bool) -> None:
        if not self._clock_is_behind(current):
            self._slot_seen = current
        if changed or self._mark is None:
            self._mark = self._slot_seen

    def _crossed_transition(self, program, local_dt, prof):
        day, slot = self.slot(local_dt)
        current = self._absolute(local_dt)
        if self._slot_seen is None or current <= self._slot_seen:
            return False
        # At most one full repeating week, even after a long outage.
        for offset in range(1, min(WEEK, current - self._slot_seen) + 1):
            d, index = divmod(day * 96 + slot - offset, 96)
            if program.profile_at(d % 7, index) != prof:
                return True
        return False

    def desired(self, snap, local_dt) -> str | None:
        """Profile HA wants held now, or None to leave the device untouched."""
        if self.ha_schedule != self._was_scheduled:
            self._was_scheduled = self._apply_slot = self.ha_schedule
        if self.ha_schedule:
            self._intent = None
        else:
            self._applied = self._slot_seen = self._mark = None
            if snap is not None and snap.mode in ('schedule', 'auto'):
                self._intent = None
        if snap is None or snap.open_window_state or snap.rollback or snap.rollback_at:
            return None
        if snap.mode == 'ventilation':
            return None
        if not self.ha_schedule and snap.mode == 'manual' and snap.option in p.PROFILES:
            self._intent = snap.option
        if self.ha_schedule:
            day, slot = self.slot(local_dt)
            try:
                prof = snap.program.profile_at(day, slot)
                crossed = self._crossed_transition(snap.program, local_dt, prof)
            except (ValueError, IndexError):
                return None
            if prof not in p.PROFILES:
                return None
            if snap.mode == 'manual' and snap.option == prof:
                self._see(self._absolute(local_dt), crossed or self._applied != prof)
                self._applied = prof
                self._apply_slot = False
                return None  # already on the scheduled profile
            if snap.mode == 'manual' and self._applied is None and not self._apply_slot:
                # First look after an HA restart/reload: a manual hold that was
                # set before is kept until the next scheduled transition; one that
                # was missed meanwhile counts (``crossed``).
                if self._clock_is_behind(self._absolute(local_dt)):
                    return None  # it cannot tell yet what was missed
                self._applied = prof
            if snap.mode == 'manual' and self._applied == prof and not crossed:
                self._see(self._absolute(local_dt), False)
                return None  # mid-block manual hold; do not fight it
            return prof
        # manual_guard only: restore the held profile after an autonomous revert.
        if snap.mode == 'station' and self._intent in p.PROFILES:
            return self._intent
        return None

    async def close(self):
        self._closing = True
        async with self._lock:
            snap = self.runtime.snapshot()
            if not self.active or self.ha_schedule:
                self._intent = None
                self._mark = self._slot_seen
            elif snap is not None:
                self.desired(snap, None)
            await self._persist()

    async def tick(self, local_dt) -> None:
        if self._closing or self._lock.locked():
            return
        async with self._lock:
            await self._tick(local_dt)

    async def _tick(self, local_dt):
        if self._busy:
            return
        self._busy = True
        try:
            if not self.active:
                self._intent = self._applied = self._slot_seen = self._mark = None
            else:
                await self._correct(local_dt)
            await self._persist()
        finally:
            self._busy = False

    async def _correct(self, local_dt):
        snap = self.runtime.snapshot()
        want = self.desired(snap, local_dt)
        if want is None:
            return
        now = self._monotonic()
        if self._last_action is not None and now - self._last_action < MIN_INTERVAL:
            return
        self._last_action = now
        try:
            scheduled = self.ha_schedule
            guarded = getattr(self.runtime, 'guarded_manual', None)
            if guarded is None:
                result = await self.runtime.execute('manual', profile=want)
            else:
                result = await guarded(
                    want, lambda: not self._closing and self.active and self.ha_schedule == scheduled
                )
            if getattr(result, 'result', None) == 'confirmed':
                self.last_action = dict(
                    at=local_dt.timestamp(),
                    previous=snap.option,
                    previous_mode=snap.mode,
                    profile=want,
                    scheduled=scheduled,
                )
            if scheduled:
                self._see(self._absolute(local_dt), True)
                self._applied = want  # a failed write leaves the transition pending
                self._apply_slot = False
            _LOGGER.info(
                'Cosa Local: HA control set manual profile %s',
                want if isinstance(want, str) and want.isalnum() else '?',
            )
        except Exception as err:  # never raise into the timer
            _LOGGER.debug('Cosa Local: HA control correction deferred (%s)', describe(err))
