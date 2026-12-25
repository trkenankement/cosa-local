"""HA-local statistics storage; collection is independent of control."""

import asyncio
import logging
from time import monotonic, time

from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .statistics import LocalStatistics, kept_days, numeric
from .const import DOMAIN
from . import demo, statistics_archive

_LOGGER = logging.getLogger(__name__)
SETTLE_AFTER = 15 * 60  # s of steady clock before a gap is taken as time switched off
SETTLE_MAX_GAP = 62 * 86400  # longer gaps need the thermostat's clock or the user
CLOCKS_AGREE = 5 * 60  # s between this clock and the thermostat's


async def attach(hass, entry, runtime):
    runtime.statistics_hass = hass
    runtime.statistics_entry = entry
    runtime.statistics_lock = asyncio.Lock()
    runtime.statistics_months = {}
    if runtime.simulation:
        await _simulate(hass, runtime)
    else:
        await _load(runtime)


async def _simulate(hass, runtime):
    """A made-up history in memory; from here on the flat lives in real time."""
    peer = runtime.backend
    house, stats, cold = await hass.async_add_executor_job(
        demo.past, dict(peer.profiles), time(), dt_util.DEFAULT_TIME_ZONE
    )
    peer.live(house, dt_util.now)
    runtime.statistics, runtime.statistics_store = stats, demo.NoStore()
    runtime.statistics_saved_at = monotonic()
    runtime.simulated_cold = cold


async def load_again(runtime):
    """The panel asks for statistics that could not be read earlier."""
    lock = runtime.statistics_lock
    if lock is None:
        return
    async with lock:
        if runtime.statistics is None and not runtime.closed and not runtime.statistics_closing:
            await _load(runtime)


def _storage_issue(runtime, failed):
    hass = runtime.statistics_hass
    issue_id = 'statistics_storage_' + runtime.statistics_entry.entry_id
    runtime.statistics_failed = failed
    if failed:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key='statistics_storage',
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


async def _load(runtime):
    """Read the saved history. A failure is reported; control never depends on it."""
    hass, entry = runtime.statistics_hass, runtime.statistics_entry
    try:
        store = Store(hass, 1, f'cosa_local_stats.{entry.entry_id}', private=True, atomic_writes=True)
        data = await store.async_load()
        archived, runtime.statistics_months = await statistics_archive.load(hass, entry.entry_id)
        since = data.get('since') if isinstance(data, dict) else None
        # Without the boundary every month is compared once more, so that a damaged row leaves its file.
        whole = archived and all(runtime.statistics_months.values())
        runtime.statistics_sealed = since if whole and numeric(since, 0, 253402300799) else 0
        if archived:
            data = data if isinstance(data, dict) else {'version': 2}
            recent = data.get('hours')
            data = {**data, 'hours': {**archived, **(recent if isinstance(recent, dict) else {})}}
        now, elapsed = time(), monotonic()
        watermark = data.get('through') if isinstance(data, dict) else None
        if not numeric(watermark, 0, 253402300799):
            rows = data.get('hours') if isinstance(data, dict) else None
            watermark = (
                max(
                    (int(k) for k in rows if isinstance(k, str) and len(k) <= 12 and k.isascii() and k.isdecimal()),
                    default=now,
                )
                if isinstance(rows, dict)
                else now
            )
        # Keep the original file untouched during a suspicious cold start.
        # Even LocalStatistics construction can discard old buckets.
        uncertain = now - watermark > 86400 or watermark - now > 3600
        runtime.statistics_shadow = None
        runtime.statistics_clock_issue = False
        runtime.statistics_boot = data if uncertain else None
        runtime.statistics_offset = (watermark if uncertain else now) - elapsed
        runtime.statistics_jump = (now - elapsed, elapsed) if uncertain else None
        runtime.statistics = LocalStatistics(data, watermark if uncertain else now)
        runtime.statistics_store = store
        runtime.statistics_saved_at = monotonic()
        runtime.history_outdoor = entry.options.get('history_outdoor', True)
        runtime.statistics_gap = (now - watermark, elapsed) if now - watermark > 86400 else None
        if uncertain:
            _hold(runtime, now, elapsed)
        else:
            _prune(runtime, runtime.statistics, now, entry.options)
        _storage_issue(runtime, failed=False)
    except Exception as error:
        _LOGGER.warning('Cosa Local statistics storage unavailable (%s); control continues', type(error).__name__)
        runtime.statistics = None
        _storage_issue(runtime, failed=True)


def _prune(runtime, stats, now, options):
    shorter = stats.retention > kept_days(options) * 86400
    count = len(stats.hours)
    stats.prune(now, kept_days(options))
    if shorter and len(stats.hours) < count:
        runtime.statistics_sealed = 0  # also the files of the months have to forget


def _save(runtime, delay=1):
    """Write the main file: the hours that are not yet in a file of their month."""
    stats = runtime.statistics
    runtime.statistics_pending = True
    runtime.statistics_store.async_delay_save(lambda: stats.data(runtime.statistics_sealed), delay)


async def _archive(runtime):
    runtime.statistics_archiving = True
    try:
        await statistics_archive.write(runtime, _save)
    finally:
        runtime.statistics_archiving = False


def _outdoor(runtime, now):
    """The flow advisor's smoothed outdoor temperature if it is current."""
    average = runtime.flow_advisor.recorded_outdoor if runtime.flow_advisor is not None else None
    at = None if average is None else average.at
    return average.value if at is not None and 0 <= now - at <= 600 else None


def _thermostat_agrees(runtime):
    """True/False from the thermostat's own clock, None when it says nothing.

    Only ``boot`` is an independent clock: ``nuvia`` may be the time this Home
    Assistant handed out itself.
    """
    source, offset = runtime.device_clock()
    return abs(offset) <= CLOCKS_AGREE if source == 'boot' and offset is not None else None


def _settles_itself(runtime):
    """A gap that is believable as "Home Assistant was off" and loses no history."""
    gap = runtime.statistics_gap
    if gap is None or _thermostat_agrees(runtime) is False:
        return False
    kept = kept_days(runtime.statistics_entry.options) * 86400
    return gap[0] <= min(SETTLE_MAX_GAP, kept)


def _settle(runtime, elapsed):
    """Accept the date after a long time switched off without asking the user."""
    gap = runtime.statistics_gap
    if gap is None:
        return
    if _thermostat_agrees(runtime) or (_settles_itself(runtime) and elapsed - gap[1] >= SETTLE_AFTER):
        confirm_clock(runtime, runtime.shadow_offset)


def _hold(runtime, now, elapsed):
    """Keep a suspect timeline separate, even after a long stable offset."""
    if runtime.statistics_shadow is None or abs(now - elapsed - runtime.shadow_offset) > 30:
        if runtime.statistics_shadow is not None:
            runtime.statistics_gap = None  # the clock moved again: not just time switched off
        runtime.statistics_shadow = LocalStatistics(now=now)
        runtime.shadow_offset = now - elapsed
    if not runtime.statistics_clock_issue and not _settles_itself(runtime):
        key = runtime.statistics_entry.entry_id
        ir.async_create_issue(
            runtime.statistics_store.hass,
            DOMAIN,
            'statistics_clock_' + key,
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key='statistics_clock',
            data={'entry_id': key},
        )
        runtime.statistics_clock_issue = True


def _release(runtime):
    if runtime.statistics_clock_issue:
        ir.async_delete_issue(
            runtime.statistics_store.hass, DOMAIN, 'statistics_clock_' + runtime.statistics_entry.entry_id
        )
    runtime.statistics_clock_issue = False
    runtime.statistics_shadow = runtime.statistics_gap = None


def confirm_clock(runtime, offset):
    """Only merge the timeline actually reviewed by the user."""
    now, elapsed = time(), monotonic()
    shadow = runtime.statistics_shadow
    if (
        shadow is None
        or runtime.closed
        or runtime.statistics_closing
        or runtime.clearing
        or abs(offset - runtime.shadow_offset) > 30
        or abs(now - elapsed - offset) > 30
    ):
        return False
    stats = runtime.statistics
    # Confirmation permits normal retention and dropping future-dated rows.
    stats.hours = {k: v for k, v in stats.hours.items() if k <= now}
    if stats.through and stats.through > now:
        stats.through = None
    for hour, row in shadow.hours.items():
        if hour <= now:
            stats.hours.setdefault(hour, row)
    stats.through = max(stats.through or 0, shadow.through or 0, now)
    stats.last = stats.cycle_start = None
    _prune(runtime, stats, now, runtime.statistics_entry.options)
    stats.dirty = True
    runtime.statistics_sealed = 0  # hours were added to or taken from finished days
    runtime.statistics_offset = offset
    runtime.statistics_boot = runtime.statistics_jump = None
    _release(runtime)
    return True


def _clock_ready(runtime, stats, now, elapsed):
    # Compare elapsed time, not successive wall readings. A bad future
    # timestamp must never trigger retention or advance the watermark.
    offset = now - elapsed
    reference = runtime.statistics_offset
    last = stats.through if stats.through is not None else max(stats.hours, default=None)
    if (
        reference is not None
        and last is not None
        and (offset - reference > 86400 or reference - offset > 3600 or runtime.statistics_shadow is not None)
        and (now - last > 86400 or last - now > 3600)
    ):
        stats.last = stats.cycle_start = None
        _hold(runtime, now, elapsed)
        return False
    if reference is None or (not stats.hours and not stats.through) or abs(offset - reference) <= 300:
        runtime.statistics_offset = offset
        runtime.statistics_jump = None
        return True
    if stats.through is not None and abs(now - stats.through) <= 300:
        # The RTC caught up with a known good saved interval.
        runtime.statistics_offset = offset
        runtime.statistics_jump = None
        return True
    stats.last = stats.cycle_start = None
    pending = runtime.statistics_jump
    if pending is None or abs(offset - pending[0]) > 30:
        runtime.statistics_jump = (offset, elapsed)
        return False
    if elapsed - pending[1] < 300:
        return False
    # A full retention window normally has an expired first bucket
    # after a clock correction. Its presence cannot veto recovery.
    runtime.statistics_offset = offset
    runtime.statistics_jump = None
    return True


def tick(runtime):
    stats = runtime.statistics
    if stats is None or runtime.closed or runtime.statistics_closing or runtime.clearing:
        return
    try:
        snap = runtime.snapshot()
        heat = runtime.controller.live.health.get('combiState')
        sample = (
            None
            if snap is None or heat not in ('on', 'off')
            else (
                runtime.sensor('temperature'),
                snap.target,
                heat == 'on',
                snap.mode,
                snap.option,
                snap.open_window_state,
            )
        )
        now = time()
        options = runtime.statistics_entry.options
        # A made-up history has no saved file that a wrong clock could spoil.
        ready = runtime.simulation or _clock_ready(runtime, stats, now, monotonic())
        if ready and runtime.statistics_shadow is not None:
            _release(runtime)
        if ready and runtime.statistics_boot is not None:
            stats = runtime.statistics = LocalStatistics(runtime.statistics_boot, now)
            runtime.statistics_boot = None
        if ready and (stats.pruned_hour != int(now // 3600) or stats.retention != kept_days(options) * 86400):
            _prune(runtime, stats, now, options)
        enabled = options.get('history_enabled', True)
        outdoor = options.get('history_outdoor', True)
        if runtime.history_outdoor and not outdoor:
            # Drop any sample spanning the opt-out boundary.
            stats.last = stats.cycle_start = None
            advisor = runtime.flow_advisor
            if advisor is not None:
                advisor.stop_recording()
        runtime.history_outdoor = outdoor
        if not ready:
            shadow = runtime.statistics_shadow
            if shadow is not None and abs(now - monotonic() - runtime.shadow_offset) < 30:
                shadow.observe(now, sample if enabled else None, _outdoor(runtime, now) if outdoor else None)
                _settle(runtime, monotonic())
            return
        stats.observe(now, sample if enabled else None, _outdoor(runtime, now) if outdoor else None)
        clock = monotonic()
        if stats.dirty and clock - runtime.statistics_saved_at >= options.get('history_minutes', 15) * 60:
            runtime.statistics_saved_at = clock
            stats.dirty = False
            _save(runtime)
            if statistics_archive.is_due(runtime, now):
                runtime.statistics_hass.async_create_task(_archive(runtime))
    except Exception as err:
        _LOGGER.warning('Cosa Local statistics observation skipped (%s)', type(err).__name__)
        stats.last = stats.cycle_start = None


async def clear(runtime):
    async with runtime.statistics_lock:
        if runtime.closed or runtime.statistics_closing:
            raise RuntimeError('Entry closing')
        runtime.clearing = True
        try:
            await runtime.statistics_store.async_remove()
            await statistics_archive.remove(runtime.statistics_hass, runtime.statistics_entry.entry_id)
            runtime.statistics_months, runtime.statistics_sealed = {}, 0
            _release(runtime)
            runtime.statistics_boot = runtime.statistics_jump = runtime.statistics_offset = None
            runtime.statistics = LocalStatistics()
            runtime.statistics_pending = False
            runtime.statistics_saved_at = monotonic()
        finally:
            runtime.clearing = False


async def close(runtime):
    # Flush on the original Store so HA cancels its delayed write before removal.
    runtime.statistics_closing = True
    _release(runtime)
    if runtime.statistics_failed:
        _storage_issue(runtime, failed=False)
    control = runtime.local_control
    if control is not None:
        await control.close()
    async with runtime.statistics_lock or asyncio.Lock():
        await _flush(runtime)


async def _flush(runtime):
    stats = runtime.statistics
    if stats is not None and runtime.statistics_boot is None and (stats.dirty or runtime.statistics_pending):
        try:
            await runtime.statistics_store.async_save(stats.data(runtime.statistics_sealed))
        except Exception as err:
            _LOGGER.warning('Cosa Local statistics could not be saved (%s)', type(err).__name__)
    advisor = runtime.flow_advisor
    if advisor is not None and advisor.save_pending:
        async with advisor._lock:
            if advisor.mode_uncertain or not advisor.save_pending:
                return
            try:
                await advisor.store.async_save(advisor.storage_data())
            except Exception as err:
                _LOGGER.warning('Cosa Local flow settings could not be saved (%s)', type(err).__name__)
