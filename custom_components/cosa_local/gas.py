"""Gas use from Home Assistant's Energy page: bills or a meter, in m³ or kWh. Pure arithmetic.

An owner who types in bills gives one jump a month; a meter gives a little every day. Both become
periods with a first day, the day after the last one, the gas and its cost.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median
from typing import NamedTuple

# Heating value of the gas that Turkish bills count with, 9155 kcal/m³ (EPDK decision 4416). A bill counts with
# the upper heating value of its own month, so this can be changed in the settings.
KWH_PER_M3 = 10.64
FACTOR_LIMITS = (5.0, 35.0)  # also other gases
BILL_GAP = 5  # days; entries further apart than this are bills, not a meter
LONGEST_BILL = 130  # days; a longer pause is a missing bill, not one long period
DATES = ('auto', 'end', 'start')


class Period(NamedTuple):
    first: date
    end: date  # the first day that no longer belongs to it
    m3: float
    kwh: float
    cost: float | None

    @property
    def days(self) -> int:
        return (self.end - self.first).days


def is_billed(days) -> bool:
    """Whether ``days`` (sorted, with gas) are single entries, one for each bill."""
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    return not gaps or median(gaps) >= BILL_GAP


def _month_after(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def _month_before(day: date) -> date:
    last = day.replace(day=1) - timedelta(days=1)
    return last.replace(day=min(day.day, last.day))


def bill_spans(days, dates='auto') -> list[tuple[date, date]]:
    """First day and end of each bill. ``dates``: what the entry's date is, the end or the start of the period.

    Entries that all stand on the first of a month mean that month: the Energy page shows them there.
    """
    by_month = dates == 'auto' and len(days) > 1 and all(day.day == 1 for day in days)
    if by_month:
        return [(day, _month_after(day)) for day in days]
    spans = []
    for i, day in enumerate(days):
        if dates == 'start':
            end = days[i + 1] if i + 1 < len(days) else day + timedelta(days=30)
            spans.append((day, end if (end - day).days <= LONGEST_BILL else day + timedelta(days=30)))
        else:
            first = days[i - 1] if i else _month_before(day)
            spans.append((first if (day - first).days <= LONGEST_BILL else _month_before(day), day))
    return spans


def periods(daily, costs, is_volume: bool, factor: float, today: date, dates='auto') -> list[Period]:
    """``daily``: {day: gas in m³ or kWh}, ``costs``: {day: money}; both hold what was added on that day."""
    used = {day: amount for day, amount in sorted(daily.items()) if amount > 0}
    if not used:
        return []

    def period(first, end, amount, cost):
        m3, kwh = (amount, amount * factor) if is_volume else (amount / factor, amount)
        return Period(first, end, m3, kwh, cost if cost else None)

    days = list(used)
    if is_billed(days):
        # The cost may have been entered on another day than the gas.
        paid = dict.fromkeys(days, 0.0)
        for day, cost in costs.items():
            nearest = min(days, key=lambda known: abs((known - day).days))
            if abs((nearest - day).days) <= 10:
                paid[nearest] += cost
        spans = bill_spans(days, dates)
        return [period(*span, used[day], paid[day]) for span, day in zip(spans, days) if span[1] <= today]
    months: dict[date, list[float]] = {}
    for day, amount in used.items():
        if day >= today:
            continue
        months.setdefault(day.replace(day=1), [0.0, 0.0])[0] += amount
    for day, cost in costs.items():
        if days[0] <= day < today and day.replace(day=1) in months:
            months[day.replace(day=1)][1] += cost
    begin = days[0]  # the meter may have been added in the middle of a month
    return [
        period(max(month, begin), min(_month_after(month), today), amount, cost)
        for month, (amount, cost) in months.items()
        if max(month, begin) < min(_month_after(month), today)
    ]
