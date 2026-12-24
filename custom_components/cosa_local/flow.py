"""Boiler flow temperature: weather curve, room correction and slow self-trim.

Pure arithmetic, no Home Assistant imports. Sources and reasoning:
docs/petek-suyu-sicakligi.md
"""

from __future__ import annotations

import math

from math import exp

METHODS = ('radiator', 'viessmann', 'linear', 'sat')
EMITTERS = ('radiator', 'underfloor')
EXPONENT = {'radiator': 1.3, 'underfloor': 1.1}
UNDERFLOOR_MAX = 45.0
CONDENSING_RETURN = 54.0

DEFAULTS = {
    'method': 'radiator',
    'emitter': 'radiator',
    'design_outdoor': -3.0,
    'design_flow': 60.0,
    'design_return': 45.0,
    'slope': 1.4,
    'level': 0.0,
    'min_flow': 38.0,
    'max_flow': 65.0,
    'room_gain': 2.0,
    'gains': 0.0,
    'learn': True,
}


def clamp(value, low, high):
    return max(low, min(high, value))


def settings(options) -> dict:
    """Merge ``flow_*`` entry options over the defaults."""
    return {key: options.get('flow_' + key, default) for key, default in DEFAULTS.items()}


def load_ratio(room_target, outdoor, design_outdoor, gains=0.0) -> float:
    """Share of the design heat load (1.0 at the design outdoor temperature).

    ``gains`` are free heat (sun, people, appliances) expressed in kelvin of
    indoor-outdoor difference, so heating stops at ``room_target - gains``.
    Above 1.0 the law still holds; the flow limits cap the result.
    """
    span = 20.0 - gains - design_outdoor
    return clamp((room_target - gains - outdoor) / span, 0.0, 1.5) if span > 0 else 0.0


def curve(cfg, room_target, outdoor) -> float:
    """Flow temperature from the selected weather curve, before limits."""
    method = cfg['method']
    if method == 'radiator':
        # Emitter law Q = K * dT^n, solved for the water temperature.
        load = load_ratio(room_target, outdoor, cfg['design_outdoor'], cfg['gains'])
        excess = (cfg['design_flow'] + cfg['design_return']) / 2 - 20.0
        spread = cfg['design_flow'] - cfg['design_return']
        exponent = EXPONENT[cfg['emitter']]
        return room_target + excess * load ** (1 / exponent) + spread * load / 2 + cfg['level']
    if method == 'viessmann':
        diff = outdoor - room_target
        poly = 1.4347 + 0.021 * diff + 247.9e-6 * diff * diff
        return room_target + cfg['level'] - cfg['slope'] * diff * poly
    if method == 'linear':
        return room_target + cfg['slope'] * max(0.0, room_target - outdoor) + cfg['level']
    if method == 'sat':
        base = 20.0 if cfg['emitter'] == 'underfloor' else 27.2
        shape = 4 * (room_target - 20) + 0.03 * (outdoor - 20) ** 2 - 0.4 * (outdoor - 20)
        return base + cfg['slope'] / 4 * shape + cfg['level']
    raise ValueError('unknown curve method')


def _limits(cfg):
    low, high = cfg['min_flow'], cfg['max_flow']
    if cfg['emitter'] == 'underfloor':
        high = min(high, UNDERFLOOR_MAX)
        low = min(low, high)
    return low, high


def hand_limits(cfg):
    low, high = _limits(cfg)
    low, high = math.ceil(max(30, low)), math.floor(min(80, high))
    if cfg['min_flow'] <= high and low <= high:
        return low, high
    return None


def output_limits(cfg, attrs):
    """Intersect both sets of limits. An incompatible actuator cannot be used."""
    low, high = _limits(cfg)
    if cfg['min_flow'] > high or attrs.get('unit_of_measurement') != '°C':
        return None
    lower, upper = attrs.get('min'), attrs.get('max')
    if not stored_number(lower) or not stored_number(upper):
        return None
    low, high = max(low, lower), min(high, upper)
    step = attrs.get('step')
    if step is not None:
        if not stored_number(step) or step < 1e-6:
            return None
        low = round(lower + step * math.ceil((low - lower) / step - 1e-9), 8)
        high = round(lower + step * math.floor((high - lower) / step + 1e-9), 8)
    return (low, high) if low <= high else None


def calculate(cfg, room_target, outdoor, room=None, trim=0.0) -> dict:
    """Recommended flow temperature and every term that produced it."""
    if not all(math.isfinite(x) for x in (room_target, outdoor, trim)):
        raise ValueError('non-finite input')
    if room is not None and not math.isfinite(room):
        room = None  # a NaN room reading must not become a +8 K correction
    base = curve(cfg, room_target, outdoor)
    correction = 0.0 if room is None else clamp(cfg['room_gain'] * (room_target - room), -8.0, 8.0)
    low, high = _limits(cfg)
    wanted = base + correction + trim
    flow = clamp(wanted, low, high)
    spread = (cfg['design_flow'] - cfg['design_return']) * load_ratio(
        room_target, outdoor, cfg['design_outdoor'], cfg['gains']
    )
    return {
        'flow': round(flow, 1),
        'curve': round(base, 1),
        'room_correction': round(correction, 1),
        'trim': round(trim, 1),
        'outdoor': round(outdoor, 1),
        'method': cfg['method'],
        'return_estimate': round(flow - spread, 1),
        'condensing': flow - spread < CONDENSING_RETURN,
        'limit': 'high' if wanted > high else 'low' if wanted < low else None,
    }


def stored_number(value):
    """JSON integers can be too large even for math.isfinite to convert."""
    return type(value) in (int, float) and -1e15 <= value <= 1e15


class OutdoorAverage:
    """Exponential average: the building reacts to hours, not to minutes."""

    TAU = 3 * 3600.0

    def __init__(self):
        self.value = self.at = None

    def update(self, now, sample) -> float:
        if self.value is None or not 0 <= now - self.at <= self.TAU:
            self.value = sample
        else:
            self.value += (sample - self.value) * (1 - exp(-(now - self.at) / self.TAU))
        self.at = now
        return self.value


class Trim:
    """Move the curve by 2 K when six steady hours show it is wrong.

    Too low: the room stays below target although heat is demanded almost all
    the time. Too high: the room holds its target with demand under half the
    time. A boiler already near full modulation is not asked for hotter water.
    A trim that cannot reach the water (the result sits on the upper or lower
    flow limit for most of the window) is not moved further: no wind-up.
    """

    WINDOW = 6 * 3600.0
    MAX_GAP = 300.0
    STEP = 2.0
    LIMIT = 10.0

    def __init__(self, value=0.0):
        valid = stored_number(value)
        self.value = clamp(float(value), -self.LIMIT, self.LIMIT) if valid else 0.0
        self.reset()

    def reset(self):
        self.key = self.start = self.last = None
        self.samples = []

    def observe(self, now, target, room, heating, modulation=None, limit=None) -> bool:
        """Feed one sample; return True when the trim changed."""
        if target is None or room is None or heating is None:
            self.reset()
            return False
        if self.key != target or not 0 < now - self.last <= self.MAX_GAP:
            self.reset()
            self.key, self.start = target, now
        self.last = now
        self.samples.append((target - room, bool(heating), modulation, limit))
        if now - self.start < self.WINDOW:
            return False
        count = len(self.samples)
        gap = sum(s[0] for s in self.samples) / count
        duty = sum(s[1] for s in self.samples) / count
        burning = [s[2] for s in self.samples if s[1] and s[2] is not None]
        saturated = bool(burning) and sum(burning) / len(burning) >= 90
        at_high = sum(s[3] == 'high' for s in self.samples) * 2 >= count
        at_low = sum(s[3] == 'low' for s in self.samples) * 2 >= count
        old = self.value
        if gap > 0.5 and duty >= 0.85 and not saturated and not at_high:
            self.value = min(self.LIMIT, old + self.STEP)
        elif gap <= 0.1 and duty < 0.5 and not at_low:
            self.value = max(-self.LIMIT, old - self.STEP)
        self.reset()
        return self.value != old


def manual_setting(cfg, room_target, cold_outdoor, trim=0.0) -> float:
    """Value to set by hand on a boiler that is only switched by a relay.

    A hand setting stays for days, so it must cover the coldest hours (the
    relay cuts any surplus, too little water costs comfort). No room
    correction: on a relay boiler the thermostat already does that job, and
    its +/-0.15 K cycling would only make the advice flicker.
    """
    low, high = _limits(cfg)
    return clamp(curve(cfg, room_target, cold_outdoor) + trim, low, high)


class Steady:
    """Integer display with hysteresis: moves only when off by >= 0.75 K."""

    BAND = 0.75

    def __init__(self):
        self.value = None

    def update(self, raw: float) -> int:
        if self.value is None or abs(raw - self.value) >= self.BAND:
            self.value = int(round(raw))
        return self.value


class BoundTrim:
    """Curve offset learned from the boiler value the user set by hand.

    With a relay the thermostat holds the room whenever the water is warm
    enough, so the room error says nothing then; the share of time heat was
    demanded (duty) does. Duty falls as the water gets hotter, so each steady
    six-hour window gives a bound on the offset instead of a point estimate
    (set-membership, robust to the model's bias):

    - duty >= 95 % and room on average > 0.2 K under target: the set value A
      was too low, the curve needs at least ``A + 1 - curve``;
    - duty <= 50 %: A was more than enough, at most ``A - 1 - curve``.

    The offset moves at most 1 K per window towards the allowed interval and
    the bounds widen 0.25 K per window, so a changed house is relearned.
    Windows start after the hand value and target stayed unchanged, and the
    first three hours after a target increase or a restart (warm-up) are skipped.
    """

    WINDOW = 6 * 3600.0
    WARMUP = 3 * 3600.0
    MAX_GAP = 300.0
    STEP = 1.0
    LIMIT = 10.0
    DRIFT = 0.25

    def __init__(self, stored=None):
        stored = stored if isinstance(stored, dict) else {}

        def num(key, default):
            v = stored.get(key)
            ok = stored_number(v)
            return float(v) if ok else default

        self.value = clamp(num('value', 0.0), -self.LIMIT, self.LIMIT)
        self.low = num('low', -math.inf)
        self.high = num('high', math.inf)
        if self.low > self.high:
            self.low, self.high = -math.inf, math.inf
        self.key = None
        self.reset()

    def to_json(self) -> dict:
        return {
            'value': self.value,
            'low': self.low if math.isfinite(self.low) else None,
            'high': self.high if math.isfinite(self.high) else None,
        }

    def reset(self):
        self.start = self.last = None
        self.samples = []

    def observe(self, now, target, room, heating, applied, curve_value, modulation=None) -> bool:
        """Feed one sample; return True when value or bounds changed."""
        if None in (target, room, heating, applied, curve_value):
            self.reset()
            return False
        key = (target, applied)
        if key != self.key:
            # After a restart the previous target is unknown: skip a warm-up too.
            warm_up = self.key is None or target > self.key[0]
            self.key = key
            self.reset()
            self.start = now + (self.WARMUP if warm_up else 0.0)
        elif self.last is not None and not 0 < now - self.last <= self.MAX_GAP:
            self.reset()
            self.start = now
        if self.start is None:
            self.start = now
        self.last = now
        if now < self.start:
            return False  # warm-up after a higher target: not representative
        self.samples.append((target - room, bool(heating), curve_value, modulation))
        if now - self.start < self.WINDOW:
            return False
        count = len(self.samples)
        gap = sum(s[0] for s in self.samples) / count
        duty = sum(s[1] for s in self.samples) / count
        c = sum(s[2] for s in self.samples) / count
        burning = [s[3] for s in self.samples if s[1] and s[3] is not None]
        saturated = bool(burning) and sum(burning) / len(burning) >= 90
        before = (self.value, self.low, self.high)
        if duty >= 0.95 and gap > 0.2 and not saturated:
            self.low = max(self.low, applied + 1.0 - c)
        elif duty <= 0.5:
            self.high = min(self.high, applied - 1.0 - c)
        if self.low > self.high:  # contradicting evidence: the house changed
            self.low, self.high = -math.inf, math.inf
        goal = clamp(self.value, self.low, self.high)
        self.value = clamp(self.value + clamp(goal - self.value, -self.STEP, self.STEP), -self.LIMIT, self.LIMIT)
        self.low -= self.DRIFT
        self.high += self.DRIFT
        self.reset()
        self.start = now
        return (self.value, self.low, self.high) != before
