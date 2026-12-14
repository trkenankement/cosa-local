"""HA-local statistics storage; collection is independent of control."""
import asyncio
import logging
from time import monotonic, time

from homeassistant.helpers.storage import Store

from .statistics import LocalStatistics

_LOGGER = logging.getLogger(__name__)


async def attach(hass, entry, runtime):
    if runtime.simulation:
        return
    try:
        store = Store(hass, 1, f'cosa_local_stats.{entry.entry_id}', private=True)
        runtime.statistics = LocalStatistics(await store.async_load())
        runtime.statistics_store = store
        runtime.statistics_entry = entry
        runtime.statistics_lock = asyncio.Lock()
        runtime.statistics_saved_at = monotonic()
        runtime.history_outdoor = getattr(entry, "options", {}).get("history_outdoor", True)
        runtime.statistics.prune(time(), getattr(entry, 'options', {}).get('history_days', 367))
    except Exception:
        _LOGGER.warning('Cosa Local statistics storage unavailable; control continues')


def _outdoor(runtime, now):
    """The flow advisor's smoothed outdoor temperature if it is current."""
    average = getattr(getattr(runtime, 'flow_advisor', None), 'recorded_outdoor', None)
    at = getattr(average, 'at', None)
    return average.value if at is not None and 0 <= now - at <= 600 else None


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
        if stats.pruned_hour != int(now // 3600) or stats.retention != options.get('history_days', 367) * 86400:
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
    if stats is not None and (stats.dirty or getattr(runtime, 'statistics_pending', False)):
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
