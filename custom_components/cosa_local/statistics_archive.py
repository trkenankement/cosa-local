"""Finished days, in one file for each month. The main file holds only the last day or two.

A finished hour never changes, so it is not written again and again: the running month's file is
written once a day, a finished month once. The main file lets go of hours only after their month was
read back from the disk.
"""

from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import logging
from pathlib import Path
import re
from time import time

from homeassistant.helpers.storage import STORAGE_DIR, Store

from .verified_storage import save_verified

_LOGGER = logging.getLogger(__name__)
DAY = 86400


def _store(hass, entry_id, month) -> Store:
    return Store(hass, 1, f'cosa_local_stats.{entry_id}.{month}', private=True, atomic_writes=True)


def paths(hass, entry_id) -> dict[str, Path]:
    """{'2027-01': file}; runs in the executor."""
    start = f'cosa_local_stats.{entry_id}.'
    found = {}
    for path in Path(hass.config.path(STORAGE_DIR)).glob(start + '*'):
        month = path.name[len(start) :]
        if re.fullmatch(r'\d{4}-\d{2}', month):
            found[month] = path
    return dict(sorted(found.items()))


@lru_cache(maxsize=8192)
def _month_of_day(day: int) -> str:
    return datetime.fromtimestamp(day * DAY, timezone.utc).strftime('%Y-%m')


def month_of(hour: float) -> str:
    """UTC, like the hours themselves: a change of the time zone moves nothing between files."""
    return _month_of_day(int(hour // DAY))


def sealed_until(now: float) -> int:
    """Hours before this are finished: also a clock that is a little off does not change them any more."""
    return (int(now // DAY) - 1) * DAY


def _rows(hours, until) -> dict[str, dict[str, list]]:
    months: dict[str, dict[str, list]] = {}
    for hour, row in hours.items():
        if hour < until:
            months.setdefault(month_of(hour), {})[str(hour)] = [round(x, 2) for x in row]
    return months


def _mark(rows) -> int:
    return hash(tuple((hour, *row) for hour, row in sorted(rows.items())))


async def load(hass, entry_id) -> tuple[dict[str, list], dict[str, int]]:
    """(all archived hours as stored, what each month's file holds)"""
    hours: dict[str, list] = {}
    marks: dict[str, int] = {}
    for month in await hass.async_add_executor_job(paths, hass, entry_id):
        data = await _store(hass, entry_id, month).async_load()
        rows = data.get('hours') if isinstance(data, dict) else None
        if not isinstance(rows, dict):
            _LOGGER.warning('Cosa Local statistics of %s could not be used', month)
            continue
        rows = {key: row for key, row in rows.items() if isinstance(row, list)}
        try:
            marks[month] = _mark(rows)
        except TypeError:
            marks[month] = 0  # a damaged row; LocalStatistics leaves it out and the file is written anew
        hours.update(rows)
    return hours, marks


async def remove(hass, entry_id) -> None:
    for month in await hass.async_add_executor_job(paths, hass, entry_id):
        await _store(hass, entry_id, month).async_remove()


def size(main: str, hass, entry_id) -> int:
    """Bytes of all files; runs in the executor."""
    total = 0
    for path in (Path(main), *paths(hass, entry_id).values()):
        try:
            total += path.stat().st_size
        except OSError:
            pass
    return total


def is_due(runtime, now) -> bool:
    return (
        not runtime.simulation and not runtime.statistics_archiving and runtime.statistics_sealed != sealed_until(now)
    )


async def write(runtime, save) -> None:
    """Move finished days out of the main file; ``save`` then writes the short main file."""
    async with runtime.statistics_lock:
        stats, hass, entry = runtime.statistics, runtime.statistics_hass, runtime.statistics_entry

        def is_over():
            return (
                runtime.closed
                or runtime.statistics_closing
                or runtime.clearing
                or runtime.statistics is not stats
                or runtime.statistics_boot is not None
            )

        if stats is None or is_over():
            return
        try:
            until = sealed_until(time())
            # Without a known boundary every month is compared, otherwise only those that can have changed:
            # the running one, and the oldest while a shorter retention eats it up.
            known = month_of(runtime.statistics_sealed) if 0 < runtime.statistics_sealed <= until else ''
            oldest = month_of(min(stats.hours, default=0))
            changing = {hour: row for hour, row in stats.hours.items() if (m := month_of(hour)) >= known or m == oldest}
            present = {month_of(hour) for hour in stats.hours if hour < until}
            for month, rows in _rows(changing, until).items():
                mark = _mark(rows)
                if runtime.statistics_months.get(month) == mark:
                    continue
                await save_verified(_store(hass, entry.entry_id, month), {'version': 2, 'hours': rows})
                runtime.statistics_months[month] = mark
                if is_over():
                    return
            for month in [month for month in runtime.statistics_months if month not in present]:
                await _store(hass, entry.entry_id, month).async_remove()
                del runtime.statistics_months[month]
                if is_over():
                    return
        except Exception as err:
            # Nothing is lost: the main file keeps every hour that is not in a month's file.
            _LOGGER.warning('Cosa Local statistics of finished days not moved (%s)', type(err).__name__)
            return
        runtime.statistics_sealed = until
        save(runtime)
