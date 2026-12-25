"""Estimated boiler efficiency and savings. Pure arithmetic, no HA imports.

Every result is an estimate from a physical model plus this home's own
measurements; nothing here is metered gas. Formulas and sources:
docs/verim-ve-tasarruf.md
"""

from __future__ import annotations

from . import flow
from .combustion import HHV, LHV, boiler_efficiency, dew_point as dew_point
from .flow import Emitters, emitted_load as emitted_load, emitters, return_temperature


# --- Heat demand: degree-hours and energy signature -------------------------


def degree_hours(hours, gains: float) -> float:
    """Sum of (room - gains - outdoor)+ over (room, outdoor, seconds) hours, K h."""
    return sum(max(0.0, room - gains - out) * s / 3600 for room, out, s in hours)


def signature(days, minimum: int = 7) -> dict | None:
    """PRISM-style energy signature on daily data (Fels 1986).

    ``days``: (mean room - outdoor in K, heat demand share 0..1). Least
    squares fit ``duty = slope * (dT - gains)``; returns the slope (duty per
    K), the free-heat ``gains`` (K) and R^2, or None without a usable fit.
    Days with no heating are left out: the model is linear only above the
    balance point.
    """
    pts = [(x, y) for x, y in days if 0.02 <= y <= 0.98]
    if len(pts) < minimum:
        return None
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    if sxx < 4.0 * n:  # under ~2 K spread: the slope is noise
        return None
    slope = sum((x - mx) * (y - my) for x, y in pts) / sxx
    if slope <= 0:
        return None
    intercept = my - slope * mx
    ss = sum((y - my) ** 2 for _, y in pts)
    res = sum((y - intercept - slope * x) ** 2 for x, y in pts)
    return {'slope': slope, 'gains': -intercept / slope, 'r2': 1 - res / ss if ss else 0.0, 'days': n, 'mean_duty': my}


def setpoint_saving(hours, gains: float, delta: float = 1.0) -> float | None:
    """Share of heat saved by running the room ``delta`` K cooler, same hours.

    Q ~ H * sum(Ti - g - To)+; lowering Ti by delta removes delta for every
    heating hour (and whole hours whose surplus was smaller).
    """
    base = degree_hours(hours, gains)
    if base <= 0:
        return None
    return 1 - degree_hours([(r - delta, o, s) for r, o, s in hours], gains) / base


def schedule_saving(hours, comfort: float, gains: float) -> float | None:
    """Share saved by the schedule against holding ``comfort`` all the time.

    Uses the measured room temperature, so slow cool-down and recovery of a
    heavy building are counted as they really happened (not the setpoint).
    """
    # A room above ``comfort`` was warm by itself and would have been as warm anyway.
    hours = [(min(r, comfort), o, s) for r, o, s in hours]
    held = degree_hours([(comfort, o, s) for _r, o, s in hours], gains)
    if held <= 0:
        return None
    return 1 - degree_hours(hours, gains) / held


def flow_saving(
    hours, cfg_curve, current: float | None, design: Emitters, design_span: float, gains: float, **boiler
) -> dict | None:
    """Gas saved by the recommended flow against the boiler's current setting.

    For every recorded hour: heat ~ (Ti - g - To)+, return water from each
    flow temperature, gas = heat / efficiency. ``cfg_curve(room, outdoor)``
    gives the recommended flow.
    """
    if current is None or design_span <= 0:
        return None
    gas_now = gas_rec = heat = 0.0
    for room, out, s in hours:
        need = max(0.0, room - gains - out) * s
        if need <= 0:
            continue
        rec = cfg_curve(room, out)
        gas_now += need / boiler_efficiency(return_temperature(current, room, design), **boiler)['lhv']
        gas_rec += need / boiler_efficiency(return_temperature(rec, room, design), **boiler)['lhv']
        heat += need
    if heat <= 0:
        return None
    return {'saving': 1 - gas_rec / gas_now, 'efficiency_now': heat / gas_now, 'efficiency_recommended': heat / gas_rec}


# --- Burner cycling ----------------------------------------------------------

# Orr et al. 2009 (Energy Saving Trust condensing boiler field trial, lab
# table): gross efficiency lost against burn length in seconds.
CYCLING = ((10, 11.8), (30, 6.8), (60, 4.1), (120, 2.3), (180, 1.5))


def cycling_loss(burn_seconds: float | None) -> float | None:
    """Efficiency points lost to start/stop for an average burn, interpolated.

    The thermostat's on-time is at least as long as one burner burn (the
    boiler may also cycle inside it), so with thermostat cycles this is a
    lower bound. Beyond 3 minutes the loss falls as ~1/t (purge ~2.5 s
    of full firing per start).
    """
    if burn_seconds is None or not burn_seconds > 0:
        return None
    t = burn_seconds
    if t <= CYCLING[0][0]:
        return CYCLING[0][1]
    if t >= CYCLING[-1][0]:
        return CYCLING[-1][1] * CYCLING[-1][0] / t
    for (t0, l0), (t1, l1) in zip(CYCLING, CYCLING[1:]):
        if t0 <= t <= t1:
            return l0 + (l1 - l0) * (t - t0) / (t1 - t0)
    return None


# --- One estimate for the panel -----------------------------------------------

ASSUMED_GAINS = 2.8  # K; ASHRAE Fundamentals, typical home gains ~5 F
MIN_OUTDOOR_HOURS = 12  # below this no estimate at all
PRELIMINARY_HOURS = 72  # below this the estimate is marked as preliminary
HARDLY_HEATED = 0.01  # share of the time with demand (a quarter of an hour a day); such a day needed no heat


def heated_days(rows) -> set:
    """The days that needed heat. ``rows``: (day, heating seconds, recorded seconds)."""
    days: dict = {}
    for day, heat, valid in rows:
        total = days.setdefault(day, [0.0, 0.0])
        total[0] += heat
        total[1] += valid
    return {day for day, (heat, valid) in days.items() if heat > 0 and heat >= HARDLY_HEATED * valid}


def estimate(rows, flow_cfg, curve, comfort=None, current=None, cycle=None) -> dict:
    """Savings estimate from ``LocalStatistics.hourly`` rows.

    ``curve(room_target, outdoor)``: recommended flow with its limits.
    ``comfort``: the home profile target; ``current``: the flow set by hand
    on the boiler, if known; ``cycle``: mean thermostat on-time in seconds.
    """
    hours = [(room, out, osec) for _d, room, out, osec, _h, _v, _t in rows]
    if sum(s for *_x, s in hours) < MIN_OUTDOOR_HOURS * 3600:
        return {'available': False, 'reason': 'outdoor_history'}
    if sum(r[4] for r in rows) < HARDLY_HEATED * sum(r[5] for r in rows):
        return {'available': False, 'reason': 'no_heating'}
    # In summer a warm room is above the outdoor temperature too: without this it would count as heat to save.
    heated = heated_days((r[0], r[4], r[5]) for r in rows)
    rows = [r for r in rows if r[0] in heated]
    hours = [(room, out, osec) for _d, room, out, osec, _h, _v, _t in rows]
    days = {}
    for day, room, out, osec, heat, valid, _t in rows:
        acc = days.setdefault(day, [0.0, 0.0, 0.0, 0.0])
        acc[0] += (room - out) * osec
        acc[1] += osec
        acc[2] += heat
        acc[3] += valid
    points = [(a[0] / a[1], a[2] / a[3]) for a in days.values() if a[1] >= 20 * 3600 and a[3] >= 20 * 3600]
    fit = signature(points)
    measured = fit is not None and fit['r2'] >= 0.5 and -2.0 <= fit['gains'] <= 10.0
    gains = fit['gains'] if measured else ASSUMED_GAINS
    loss = cycling_loss(cycle)
    result = {
        'available': True,
        'hours': round(sum(s for *_x, s in hours) / 3600),
        'preliminary': sum(s for *_x, s in hours) < PRELIMINARY_HOURS * 3600,
        'gains': round(gains, 1),
        'gains_source': 'measured' if measured else 'assumed',
        'signature': ({k: round(v, 3) for k, v in fit.items()} if fit else None),
        'degree_hours': round(degree_hours(hours, gains)),
        'outdoor': round(sum(o * s for _r, o, s in hours) / sum(s for *_x, s in hours), 1),
        'per_kelvin': _pct(setpoint_saving(hours, gains)),
        'schedule': _pct(schedule_saving(hours, comfort, gains)) if comfort is not None else None,
        'cycling_loss': None if loss is None else round(loss, 1),
    }
    design = emitters(flow_cfg)
    span = 20.0 - gains - flow_cfg['design_outdoor']
    recommended = flow_saving(hours, curve, current, design, span, gains)
    if recommended is None:
        # Without a hand value: the season efficiency the recommendation gives.
        recommended = flow_saving(hours, curve, 0.0, design, span, gains)
        if recommended is not None:
            recommended = {'efficiency_recommended': recommended['efficiency_recommended']}
    if recommended:
        result['flow'] = {
            k: (round(v * 100, 1) if k == 'saving' else round(v / (HHV / LHV) * 100, 1)) for k, v in recommended.items()
        }
    return result


def for_boiler(rows, options, report, hand_set, comfort=None, cycle=None) -> dict:
    """``estimate`` against what the device tab recommends, so both say the same.

    A boiler set by hand stays on one value: the comparison is that one
    recommended value (``report['manual']``), not a curve nobody can follow by
    hand. A boiler entity does follow the curve; its present value changes all
    the time, so there is no saving to state.
    """
    cfg, report = flow.settings(options), report or {}
    trim = report.get('trim')
    trim = trim if flow.stored_number(trim) else 0.0

    def curve(room, outdoor):
        return flow.calculate(cfg, room, outdoor, None, trim)['flow']

    fixed = None if options.get('flow_output_entity') else report.get('manual')
    if fixed is None:
        result = estimate(rows, cfg, curve, comfort, None, cycle)
        extra = {'basis': 'curve'}
    else:
        result = estimate(rows, cfg, lambda _room, _outdoor: fixed, comfort, hand_set, cycle)
        extra = {'basis': 'fixed', 'recommended': fixed}
    if 'flow' in result:
        result['flow'].update(extra)
    return result


def _pct(x):
    return None if x is None else round(x * 100, 1)
