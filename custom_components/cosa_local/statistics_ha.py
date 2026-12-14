"""HA-local statistics storage; collection is independent of control."""
import asyncio
import logging
from time import monotonic, time

from homeassistant.helpers.storage import Store

from .statistics import LocalStatistics, numeric

_LOGGER = logging.getLogger(__name__)


async def attach(hass, entry, runtime):
    if runtime.simulation:
        return
    try:
        store = Store(hass, 1, f'cosa_local_stats.{entry.entry_id}', private=True)
        data = await store.async_load()
        now, elapsed = time(), monotonic()
        watermark = data.get('through') if isinstance(data, dict) else None
        if not numeric(watermark, 0, 253402300799):
            rows = data.get('hours') if isinstance(data, dict) else None
            watermark = max((int(k) for k in rows if isinstance(k, str) and len(k) <= 12
                             and k.isascii() and k.isdecimal()), default=now) if isinstance(rows, dict) else now
        # Keep the original file untouched during a suspicious cold start.
        # Even LocalStatistics construction can discard old buckets.
        uncertain = abs(now - watermark) > 86400
        runtime.statistics_boot = data if uncertain else None
        runtime.statistics_offset = (watermark if uncertain else now) - elapsed
        runtime.statistics_jump = (now - elapsed, elapsed) if uncertain else None
        runtime.statistics = LocalStatistics(data, watermark if uncertain else now)
        runtime.statistics_store = store
        runtime.statistics_entry = entry
        runtime.statistics_lock = asyncio.Lock()
        runtime.statistics_saved_at = monotonic()
        runtime.history_outdoor = getattr(entry, "options", {}).get("history_outdoor", True)
        if not uncertain:
            runtime.statistics.prune(now, getattr(entry, 'options', {}).get('history_days', 367))
    except Exception:
        _LOGGER.warning('Cosa Local statistics storage unavailable; control continues')


def _outdoor(runtime, now):
    """The flow advisor's smoothed outdoor temperature if it is current."""
    average = getattr(getattr(runtime, 'flow_advisor', None), 'recorded_outdoor', None)
    at = getattr(average, 'at', None)
    return average.value if at is not None and 0 <= now - at <= 600 else None


def _clock_ready(runtime, stats, now, elapsed):
    # Compare elapsed time, not successive wall readings. A bad future
    # timestamp must never trigger retention or advance the watermark.
    offset = now - elapsed
    reference = getattr(runtime, 'statistics_offset', None)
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
    pending = getattr(runtime, 'statistics_jump', None)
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
    stats = getattr(runtime, 'statistics', None)
    if stats is None or runtime.closed or getattr(runtime, 'statistics_closing', False) or getattr(runtime, 'clearing', False):
        return
    try:
        snap = runtime.snapshot()
        heat = runtime.controller.live.health.get('combiState')
        sample = None if snap is None or heat not in ('on', 'off') else (
            runtime.sensor('temperature'), snap.target, heat == 'on',
            snap.mode, snap.option, snap.open_window_state)
        now = time()
        options = getattr(getattr(runtime, 'statistics_entry', None), 'options', {})
        ready = _clock_ready(runtime, stats, now, monotonic())
        if ready and getattr(runtime, 'statistics_boot', None) is not None:
            stats = runtime.statistics = LocalStatistics(runtime.statistics_boot, now)
            runtime.statistics_boot = None
        if ready and (stats.pruned_hour != int(now // 3600) or stats.retention != options.get('history_days', 367) * 86400):
            stats.prune(now, options.get('history_days', 367))
        enabled = options.get('history_enabled', True)
        outdoor = options.get('history_outdoor', True)
        if getattr(runtime, 'history_outdoor', True) and not outdoor:
            # Drop any sample spanning the opt-out boundary.
            stats.last = stats.cycle_start = None
            advisor = getattr(runtime, 'flow_advisor', None)
            if advisor is not None:
                advisor.stop_recording()
        runtime.history_outdoor = outdoor
        if not ready:
            return
        stats.observe(now, sample if enabled else None, _outdoor(runtime, now) if outdoor else None)
        clock = monotonic()
        if stats.dirty and clock - getattr(runtime, "statistics_saved_at", 0) >= options.get("history_minutes", 15) * 60:
            runtime.statistics_saved_at = clock
            runtime.statistics_pending = True
            stats.dirty = False
            runtime.statistics_store.async_delay_save(stats.data, 1)
    except Exception:
        _LOGGER.warning('Cosa Local statistics observation skipped')
        stats.last = stats.cycle_start = None


async def clear(runtime):
    async with runtime.statistics_lock:
        if runtime.closed or getattr(runtime, 'statistics_closing', False):
            raise RuntimeError('Entry closing')
        runtime.clearing = True
        try:
            await runtime.statistics_store.async_remove()
            runtime.statistics_boot = runtime.statistics_jump = runtime.statistics_offset = None
            runtime.statistics = LocalStatistics()
            runtime.statistics_pending = False
            runtime.statistics_saved_at = monotonic()
        finally:
            runtime.clearing = False


async def close(runtime):
    # Flush on the original Store so HA cancels its delayed write before removal.
    runtime.statistics_closing = True
    async with getattr(runtime, 'statistics_lock', asyncio.Lock()):
        await _flush(runtime)


async def _flush(runtime):
    stats = getattr(runtime, 'statistics', None)
    if stats is not None and getattr(runtime, 'statistics_boot', None) is None and (stats.dirty or getattr(runtime, 'statistics_pending', False)):
        try:
            await runtime.statistics_store.async_save(stats.data())
        except Exception:
            _LOGGER.warning('Cosa Local statistics could not be saved')
    advisor = getattr(runtime, 'flow_advisor', None)
    if advisor is not None and getattr(advisor, 'save_pending', False):
        try:
            await advisor.store.async_save(advisor.storage_data())
        except Exception:
            _LOGGER.warning('Cosa Local flow settings could not be saved')
