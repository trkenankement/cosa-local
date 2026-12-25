"""Synthetic heating history, written before Home Assistant starts."""

from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
import time
from zoneinfo import ZoneInfo

from custom_components.cosa_local.statistics import LocalStatistics

from .device import CODE_PROFILES, DEFAULT_PROGRAM, Thermostat

MINUTE = 60


def seed_history(config_dir: Path, entry_id: str, *, days: int = 75, time_zone: str = 'Europe/Istanbul') -> int:
    """Write ``days`` of plausible data for one entry; return the number of hours.

    The samples go through the integration's own collector, so the file always
    has the current format. 36 hours are missing on purpose about 30 days ago.
    """
    now = time.time()
    statistics = LocalStatistics(now=now)
    zone, defaults = ZoneInfo(time_zone), Thermostat()
    room, heating = 20.0, False
    start = int(now) - days * 86400
    for moment in range(start, int(now) - MINUTE, MINUTE):
        local = datetime.fromtimestamp(moment, zone)
        profile = CODE_PROFILES[DEFAULT_PROGRAM[local.weekday()][local.hour * 4 + local.minute // 15]]
        target, outdoor = defaults.profiles[profile], outdoor_temperature(moment, local.hour)
        if room < target - defaults.pid_low:
            heating = True
        elif room >= target + defaults.pid_high:
            heating = False
        room += (0.045 if heating else 0.0) - 0.0012 * (room - outdoor)
        if not 30 * 86400 < now - moment < 31.5 * 86400:
            statistics.observe(moment, (round(room, 1), target, heating, 'schedule', profile, False), outdoor)
    key = f'cosa_local_stats.{entry_id}'
    path = Path(config_dir) / '.storage' / key
    path.write_text(json.dumps({'version': 1, 'minor_version': 1, 'key': key, 'data': statistics.data()}))
    path.chmod(0o600)
    return len(statistics.hours)


def outdoor_temperature(moment: float, hour: int) -> float:
    """A daily wave on top of slower weather changes, in Celsius."""
    return round(6 + 4 * math.sin((hour - 9) / 24 * math.tau) + 5 * math.sin(moment / 86400 / 9), 1)
