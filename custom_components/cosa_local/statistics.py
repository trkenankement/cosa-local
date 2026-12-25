"""Bounded local heating-demand observations; no synthetic history or network."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from array import array
import math
from zoneinfo import ZoneInfo

TOLERANCES = (0.3, 0.5, 0.7, 1.0)
BASE = 9
SIZE_V1 = BASE + 3 * len(TOLERANCES)
OUTDOOR = SIZE_V1  # outdoor C*s and its covered seconds (version 2)
SIZE = SIZE_V1 + 2
SIGNED = (4, 5, OUTDOOR)  # room, target and outdoor sums may be negative
LONGEST_RANGE = 1096  # days that one answer can cover: three years
UNLIMITED = 36500  # days; the choice without a limit, harmless for an older version that takes it literally
MAX_GAP = 90
MIN_CYCLES = 3
MIN_CYCLE_SHARE = 0.8
PREVIOUS = {1: 'yesterday', 'month': 'previous', 'year': 'last_year'}  # running period -> the complete one before it
WARM_FROM = 1.0  # C below the target from which a warm-up is timed
WARM_AT = 0.2  # C below the target that counts as warm
WARM_LONGEST = 12 * 3600
WARMUPS = 300  # the latest ones are kept
ENOUGH = 3600  # s of records, and half of the time, before a part is compared


def numeric(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def _zone(zone):
    try:
        return ZoneInfo(zone)
    except (ValueError, TypeError, KeyError):
        return timezone.utc


def _valid(sample):
    return (
        isinstance(sample, tuple)
        and len(sample) == 6
        and numeric(sample[0], -30, 60)
        and numeric(sample[1], 5, 32)
        and type(sample[2]) is bool
        and sample[3] in ('manual', 'schedule', 'ventilation', 'station', 'auto')
        and sample[4] in ('home', 'sleep', 'away', 'custom')
        and type(sample[5]) is bool
    )


def _valid_warmup(row, now):
    """[start, seconds, room at the start, room at the end, target, outdoor or None]"""
    return (
        isinstance(row, list)
        and len(row) == 6
        and numeric(row[0], 0, now + 86400)
        and numeric(row[1], 60, WARM_LONGEST + MAX_GAP)
        and all(numeric(row[i], -30, 60) for i in (2, 3, 4))
        and row[3] - row[2] >= 0.1
        and (row[5] is None or numeric(row[5], -50, 45))
    )


def _add_comfort(row, error, seconds):
    """Time within, below and above each tolerance around the target."""
    row[2] += seconds
    row[3] += abs(error) * seconds
    for i, tolerance in enumerate(TOLERANCES):
        offset = BASE + i * 3
        row[offset] += seconds if abs(error) <= tolerance + 1e-9 else 0
        row[offset + 1] += max(0, -error - tolerance) * seconds
        row[offset + 2] += max(0, error - tolerance) * seconds


def _time_above(row, offset):
    """Seconds of one hour with the room warmer than the target plus the tolerance.

    An hour stores the time within the tolerance and the degree-seconds outside it
    on either side. Only an hour with both sides, about one a day, is an estimate: divided by their size.
    """
    within, cold, hot = row[offset : offset + 3]
    return max(0.0, row[2] - within) * hot / (hot + cold) if hot > 0 else 0.0


class LocalStatistics:
    """UTC hourly aggregates. Intervals with missing data are never zero-filled."""

    def __init__(self, stored=None, now=None):
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        self.hours = {}
        self.retention = math.inf  # seconds; without a limit nothing is deleted
        self.pruned_hour = None
        self.through = None
        self._rewind_start = None
        self.last = None
        self.cycle_start = None
        self.dirty = False
        self.warmups = []
        self.warming = None  # the warm-up that goes on now
        kept = stored.get('warmups') if isinstance(stored, dict) else None
        if isinstance(kept, list):
            self.warmups = [list(row) for row in kept[-WARMUPS:] if _valid_warmup(row, now)]
        version = stored.get('version') if isinstance(stored, dict) else None
        if version in (1, 2) and isinstance(stored.get('hours'), dict):
            # A restart during a small backwards clock correction must not
            # discard the already observed part of the next UTC bucket.
            if numeric(stored.get('through'), 0, now + 86400):
                self.through = stored['through']
            # A cold boot can precede time synchronisation by days. Trust a
            # distant watermark only when its last bucket also validates.
            end = stored.get('through')
            if numeric(end, now + 86400, 253402300799):
                anchor = int((end - 0.0001) // 3600) * 3600
                if str(anchor) in stored['hours']:
                    self.through = end
            upper = max(now, self.through or now)
            for key, row in stored['hours'].items():
                if version == 1 and isinstance(row, list) and len(row) == SIZE_V1:
                    row = row + [0.0, 0.0]  # no outdoor record before version 2
                if not isinstance(key, str) or len(key) > 12 or not key.isascii() or not key.isdecimal():
                    continue
                hour = int(key)
                if (
                    hour % 3600
                    or not 0 <= hour <= upper
                    or not isinstance(row, list)
                    or len(row) != SIZE
                    or not all(numeric(x, -1e9, 1e9) for x in row)
                    or not 0 <= row[1] <= row[0] <= 3600.01
                    or not 0 <= row[2] <= row[0]
                    or not row[OUTDOOR + 1] <= row[0]
                    or any(x < 0 for i, x in enumerate(row) if i not in SIGNED)
                ):
                    continue
                self.hours[hour] = array('d', row)  # a fifth of the memory of a list
            if self.through is not None and self.through > now + 86400 and anchor not in self.hours:
                self.through = None
                self.hours = {k: v for k, v in self.hours.items() if k <= now}

    def data(self, since=0):
        """For the file; ``since``: earlier hours are kept in files of their own (statistics_archive.py)."""
        # Two decimals keep the yearly file small (~1 MB instead of ~3 MB).
        return {
            'version': 2,
            'through': self.through,
            'since': since,
            'hours': {str(k): [round(x, 2) for x in v] for k, v in self.hours.items() if k >= since},
            'warmups': [[None if x is None else round(x, 1) for x in row] for row in self.warmups],
        }

    def prune(self, now, days):
        self.retention = days * 86400
        cutoff = int(now // 3600) * 3600 - self.retention
        self.pruned_hour = int(now // 3600)
        if self.hours and min(self.hours) < cutoff:
            self.hours = {k: v for k, v in self.hours.items() if k >= cutoff}
            self.warmups = [row for row in self.warmups if row[0] >= cutoff]
            self.dirty = True

    def _hour(self, t):
        key = int(t // 3600) * 3600
        if key not in self.hours:
            self.hours = {k: v for k, v in self.hours.items() if key - self.retention <= k <= key}
            self.hours[key] = [0.0] * SIZE
        return self.hours[key]

    def observe(self, now, sample, outdoor=None):
        """Sample=(room, target, heating, mode, profile, window_detected), or None.

        ``outdoor`` (C, smoothed) is recorded alongside when known; it never
        invalidates the indoor sample.
        """
        if self.through is not None and now < self.through and not self._rewind(now):
            return
        self._rewind_start = None
        outdoor = outdoor if numeric(outdoor, -50, 45) else None
        self._time_warming(now, sample if _valid(sample) else None, outdoor)
        if not _valid(sample):
            self.last = self.cycle_start = None
            return
        if self.last is None:
            self.last = (now, sample, outdoor)
            return
        start, old, old_outdoor = self.last
        dt = now - start
        if dt <= 0 or dt > MAX_GAP:
            self.last, self.cycle_start = (now, sample, outdoor), None
            return
        # Commit every observed interval in memory. Deferring unchanged
        # samples loses up to a minute at shutdown or when the next sample
        # is missing. Disk writes remain batched by statistics_ha.tick.
        self._add(start, now, old, old_outdoor)
        if old[2] != sample[2]:
            self._switched(now, sample[2])
        self.through = now
        self.last = (now, sample, outdoor)
        self.dirty = True

    def _time_warming(self, now, sample, outdoor):
        """How long the room takes to its target: hourly means are too coarse to tell."""
        row, self.warming = self.warming, None
        if sample is None or sample[5] or sample[3] not in ('manual', 'schedule'):
            return
        room, target, heat = sample[:3]
        # Also without a target change a gap in the samples ends the timing: anything may have happened in it.
        if row is not None and 0 <= now - row['seen'] <= MAX_GAP and target == row['target']:
            passed = now - row['start']
            if room >= target - WARM_AT or passed > WARM_LONGEST:
                done = [row['start'], passed, row['room'], room, target, row['outdoor']]
                if _valid_warmup(done, now):
                    self.warmups = [*self.warmups[1 - WARMUPS :], done]
                    self.dirty = True
                return
            self.warming = {**row, 'seen': now}
        elif heat and target - room >= WARM_FROM:
            self.warming = {'start': now, 'seen': now, 'room': room, 'target': target, 'outdoor': outdoor}

    def _rewind(self, now):
        """The clock went back: never count an accounted interval twice.

        After a bad future sample, recover only on a stable timeline with
        recent evidence. A cold boot behind all history must wait. True when
        recording may go on now.
        """
        self.last = self.cycle_start = None
        hour = int(now // 3600) * 3600
        if (
            self.through - now <= 3600
            or hour + 3600 in self.hours
            or not any(hour - i * 3600 in self.hours for i in (0, 1))
        ):
            self._rewind_start = None
            return False
        if self._rewind_start is None or now < self._rewind_start:
            self._rewind_start = now
        if now - self._rewind_start < 300:
            return False
        future = [k for k in self.hours if k > now]
        if len(future) != 1:
            # A series of later observations may be genuine history from
            # before an unsynchronised reboot. Never delete that series.
            return False
        del self.hours[future[0]]
        self.through = None
        self.dirty = True
        return True

    def _add(self, start, end, sample, outdoor):
        """Spread one steady interval over the hours it covers."""
        room, target, heat, mode, profile, window = sample
        eligible = mode in ('manual', 'schedule') and profile != 'away' and not window
        while start < end:
            until = min(end, (int(start // 3600) + 1) * 3600)
            seconds = until - start
            row = self._hour(start)
            row[0] += seconds
            row[1] += seconds if heat else 0
            row[4] += room * seconds
            row[5] += target * seconds
            if outdoor is not None:
                row[OUTDOOR] += outdoor * seconds
                row[OUTDOOR + 1] += seconds
            if eligible:
                _add_comfort(row, room - target, seconds)
            start = until

    def _switched(self, now, heating):
        """Count burner starts and complete heating cycles."""
        row = self._hour(now)
        if heating:
            row[6] += 1
            self.cycle_start = now
        elif self.cycle_start is not None:
            row[7] += 1
            row[8] += now - self.cycle_start
            self.cycle_start = None

    @staticmethod
    def bounds(days, zone, now, start=None, end=None):
        tz = _zone(zone)
        today = datetime.fromtimestamp(now, tz).date()
        last = today
        if days == 'custom':
            first, last = date.fromisoformat(start), date.fromisoformat(end)
        elif days == 'month':
            first = today.replace(day=1)
        elif days == 'previous':
            last = today.replace(day=1) - timedelta(days=1)
            first = last.replace(day=1)
        elif days == 'yesterday':
            first = last = today - timedelta(days=1)
        elif days == 'year':
            first = today.replace(month=1, day=1)
        elif days == 'last_year':
            first, last = date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
        elif type(days) is int and days in (1, 7, 30, 365):
            first = today - timedelta(days=days - 1)
        else:
            raise ValueError('unsupported range')
        if last > today or first > last or (last - first).days >= LONGEST_RANGE:
            raise ValueError('invalid dates')

        def midnight(day):
            return datetime.combine(day, datetime.min.time(), tzinfo=tz).timestamp()

        return midnight(first), min(now, midnight(last + timedelta(days=1)))

    def hourly(self, days, zone, now=None, *, start=None, end=None):
        """Hours of the range with an outdoor record, for the savings estimate:
        (local day, room, outdoor, outdoor seconds, heat seconds, valid seconds, target)."""
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        tz = _zone(zone)
        first, now = self.bounds(days, zone, now, start, end)
        out = []
        for hour, r in sorted(self.hours.items()):
            if first <= hour < now and r[0] > 0 and r[OUTDOOR + 1] > 0:
                out.append(
                    (
                        datetime.fromtimestamp(hour, tz).strftime('%Y-%m-%d'),
                        r[4] / r[0],
                        r[OUTDOOR] / r[OUTDOOR + 1],
                        r[OUTDOOR + 1],
                        r[1],
                        r[0],
                        r[5] / r[0],
                    )
                )
        return out

    def summary(self, days, tolerance, zone, now=None, *, start=None, end=None):
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        if tolerance not in TOLERANCES:
            raise ValueError('unsupported statistics range')
        tz = _zone(zone)
        first, now = self.bounds(days, zone, now, start, end)
        # Exclude a partially preceding UTC bucket in fractional-offset zones.
        hours = [(h, r) for h, r in sorted(self.hours.items()) if first <= h < now]
        total = [sum(r[i] for _, r in hours) for i in range(SIZE)]
        valid, heat, eligible, error, room, target, starts, cycles, cycle_seconds = total[:BASE]
        # A restart loses the beginning of a cycle. A cycle ending in this
        # period may also include time before it. Reject unrepresentative totals,
        # but not a demand that merely ran a little over midnight.
        representative = (
            cycles >= MIN_CYCLES
            and heat > 0
            and MIN_CYCLE_SHARE * heat <= cycle_seconds
            and MIN_CYCLE_SHARE * cycle_seconds <= heat
        )
        offset = BASE + TOLERANCES.index(tolerance) * 3
        # A heating thermostat cannot cool: a home that is warm by itself is not a loss of comfort.
        above = sum(_time_above(r, offset) for _, r in hours)
        one_day = days in (1, 'yesterday') or (days == 'custom' and start == end)
        form = '%H:00' if one_day else '%Y-%m' if days in (365, 'year', 'last_year') else '%Y-%m-%d'

        def label(hour):
            return datetime.fromtimestamp(hour, tz).strftime(form)

        first_record = min((h for h, r in self.hours.items() if r[0] > 0), default=None)
        passed = {}  # seconds of each hour, day or month of the range that are over
        for hour in range(int(first), math.ceil(now), 3600):
            passed[label(hour)] = passed.get(label(hour), 0) + min(3600, now - hour)
        groups = {}
        for hour, row in hours:
            key = label(hour)
            acc = groups.setdefault(key, [0.0] * 4)
            for i, j in enumerate((0, 1, 4, 5)):
                acc[i] += row[j]
        return {
            'available': True,
            'valid': round(valid),
            'expected': max(0, round(now - first)),
            'heat': round(heat) if valid else None,
            'ratio': heat / valid if valid else None,
            'coverage': min(1, valid / (now - first)) if now > first else None,
            'comfort': min(1.0, (total[offset] + above) / eligible) if eligible else None,
            'above': min(1.0, above / eligible) if eligible else None,
            'eligible': round(eligible),
            'mae': error / eligible if eligible else None,
            'cold': total[offset + 1] / 3600 if eligible else None,
            'hot': total[offset + 2] / 3600 if eligible else None,
            'starts': int(starts) if valid else None,
            'cycle': cycle_seconds / cycles if representative else None,
            'complete_cycles': int(cycles),
            'cycle_seconds': round(cycle_seconds),
            'room': room / valid if valid else None,
            'target': target / valid if valid else None,
            'series': [
                {
                    'label': key,
                    'seconds': round(v[1]),
                    'valid': round(v[0]),
                    'recorded_hours': round(v[0] / 3600, 1),
                    'expected_hours': round(passed.get(key, 0) / 3600, 1),
                    'room': v[2] / v[0] if v[0] else None,
                    'target': v[3] / v[0] if v[0] else None,
                }
                for key, v in groups.items()
            ],
            # From the first record on: before it there was nothing to record.
            'without_records': []
            if first_record is None or first_record >= now
            else [
                key
                for key in passed
                if key >= label(max(first, first_record)) and (key not in groups or not groups[key][0])
            ],
            'first_record': first_record,
        }

    def same_part(self, days, zone, now=None):
        """The previous day, month or year up to the same local date and time as now.

        None when the period is not a running one, when the previous month has no
        such day, or when too little of that part was recorded. Records are
        hourly; of the hour in which the part ends, the share before it counts.
        """
        if days not in PREVIOUS:
            return None
        first, end = self._part_before(days, zone, now)
        if end is None or end - first < ENOUGH:
            return None
        valid = heat = room = target = 0.0
        for hour, row in self.hours.items():
            if first <= hour < end:
                share = min(1.0, (end - hour) / 3600)
                valid, heat = valid + row[0] * share, heat + row[1] * share
                room, target = room + row[4] * share, target + row[5] * share
        coverage = min(1.0, valid / (end - first))
        if valid < ENOUGH or coverage < 0.5:
            return None
        return {'heat': round(heat), 'coverage': coverage, 'room': room / valid, 'target': target / valid}

    def _part_before(self, days, zone, now=None):
        """(start of the previous period, the moment in it that matches now or None)"""
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        tz = _zone(zone)
        start, _ = self.bounds(days, zone, now)
        first, complete = self.bounds(PREVIOUS[days], zone, now)
        local = datetime.fromtimestamp(now, tz)
        if days == 'year':
            leap_day = (local.month, local.day) == (2, 29)
            day = date(local.year - 1, local.month, 28 if leap_day else local.day)
        else:
            passed = local.date() - datetime.fromtimestamp(start, tz).date()
            day = datetime.fromtimestamp(first, tz).date() + passed
        end = datetime.combine(day, local.time(), tzinfo=tz).timestamp()
        return first, None if end > complete else end

    def years(self, zone, now=None):
        """This year and the last one month by month, for days alike: [{'month', 'now', 'before'}].

        The running month is set beside the same part of last year's. Means of the recorded time, so that
        gaps do not look like a saving; None with less than a day of records.
        """
        now = datetime.now(timezone.utc).timestamp() if now is None else now
        tz = _zone(zone)
        start, _ = self.bounds('year', zone, now)
        first, end = self._part_before('year', zone, now)
        sums: dict = {}
        for hour, row in self.hours.items():
            side = 'now' if start <= hour < now else 'before' if first <= hour < end else None
            if side is None:
                continue
            share = min(1.0, (end - hour) / 3600) if side == 'before' else 1.0
            total = sums.setdefault((datetime.fromtimestamp(hour, tz).month, side), [0.0] * 5)
            for i, column in enumerate((0, 1, 4, OUTDOOR, OUTDOOR + 1)):
                total[i] += row[column] * share

        def means(month, side):
            valid, heat, room, outdoor, covered = sums.get((month, side), [0.0] * 5)
            if valid < 86400:
                return None
            return {
                'heat_per_day': heat / valid * 86400,
                'room': room / valid,
                'outdoor': outdoor / covered if covered >= valid / 2 else None,
            }

        months = range(1, datetime.fromtimestamp(now, tz).month + 1)
        return [{'month': month, 'now': means(month, 'now'), 'before': means(month, 'before')} for month in months]


def kept_days(options) -> float:
    """The chosen retention. 367 was the longest choice up to 1.3.3 and now also means without a limit."""
    days = options.get('history_days', UNLIMITED)
    return days if days < 367 else math.inf
