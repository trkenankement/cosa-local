"""HA-local statistics storage; collection is independent of control."""
import logging
from time import time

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
    except Exception:
        _LOGGER.warning('Cosa Local statistics storage unavailable; control continues')


def _outdoor(runtime, now):
    """The flow advisor's smoothed outdoor temperature if it is current."""
    average = getattr(getattr(runtime, 'flow_advisor', None), 'outdoor', None)
    at = getattr(average, 'at', None)
    return average.value if at is not None and 0 <= now - at <= 600 else None


def tick(runtime):
    stats = getattr(runtime, 'statistics', None)
    if stats is None or runtime.closed:
        return
    try:
        snap = runtime.snapshot()
        heat = runtime.controller.live.health.get('combiState')
        sample = None if snap is None or heat not in ('on', 'off') else (
            runtime.sensor('temperature'), snap.target, heat == 'on',
            snap.mode, snap.option, snap.open_window_state)
        now = time()
        stats.observe(now, sample, _outdoor(runtime, now))
        # Every 15 min (the last minutes are saved on unload): fewer SD writes.
        if stats.dirty and now - stats.last_save_request >= 900:
            stats.last_save_request = now
            stats.dirty = False
            runtime.statistics_store.async_delay_save(stats.data, 1)
    except Exception:
        _LOGGER.warning('Cosa Local statistics observation skipped')
        stats.last = stats.cycle_start = None


async def close(runtime):
    stats = getattr(runtime, 'statistics', None)
    if stats is not None and stats.dirty:
        try:
            await runtime.statistics_store.async_save(stats.data())
        except Exception:
            _LOGGER.warning('Cosa Local statistics could not be saved')
