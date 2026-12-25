"""Feed the flow temperature model from HA and optionally drive a boiler entity."""

from __future__ import annotations

import asyncio
import logging
import math
from collections import deque
from dataclasses import dataclass
from time import monotonic, time

from homeassistant.helpers import entity_registry
from homeassistant.helpers.storage import Store

from . import flow, outdoor
from .demo import NoStore
from .verified_storage import blocked, report, save_checked

_LOGGER = logging.getLogger(__name__)
WRITE_INTERVAL = 600
TICK = 60  # s between two ticks (__init__.py)
WRITE_STEP = 1.0
COLD_SPAN = 7 * 24 * 3600  # hand setting covers the coldest hour of a week
TARGET_HOLD = 1800  # a target counts for the hand setting once it was kept this long
ADVICE_K = 2.0  # raise only when the week needs this much more
SET_STEP = 5  # hand values in round steps: 40, 45, 50, ...
LOWER_MARGIN = 6.0  # lower only when the value is this much too high
ADVICE_LOWER_AFTER = 24 * 3600  # a lower setting is suggested after it held a day
MAX_WEATHER_AGE = 3 * 3600
MAX_SENSOR_AGE = 12 * 3600
LOWER_COVERAGE = 3 * 24 * 3600  # 'lower' needs this much weather history
EVIDENCE_SPAN = 3 * 3600  # adequacy is judged on the last three hours
SHORT_DUTY, SHORT_GAP = 0.95, 0.5  # heat nearly always on, room clearly cold
AMPLE_DUTY, AMPLE_GAP = 0.5, 0.2  # heat on half the time or less, room warm


def outdoor_observation(hass, entry, now):
    """Current outdoor temperature in C, or None. Never a forecast or a default."""
    wanted = entry.options.get('outdoor_entity')
    state = outdoor.pick_source(wanted, hass.states.get, [] if wanted else hass.states.async_all('weather'))
    if state is None or state.state in ('unknown', 'unavailable'):
        return None
    # Weather entities refresh regularly; many sensors (template, MQTT, Zigbee)
    # report only on change, so a steady night is not a missing sensor.
    max_age = MAX_WEATHER_AGE if state.domain == 'weather' else MAX_SENSOR_AGE
    if not 0 <= now - state.last_reported.timestamp() <= max_age:
        return None
    return outdoor.read_state(
        state.domain, state.state, state.attributes, default_unit=None, ha_unit=hass.config.units.temperature_unit
    )


def _number(hass, entity_id):
    state = hass.states.get(entity_id) if entity_id else None
    try:
        value = None if state is None else float(state.state)
        return value if value is None or math.isfinite(value) else None  # 'nan'/'inf'
    except ValueError:
        return None


def _hours(stored):
    """Validated hourly history from storage; anything odd is dropped."""
    out = []
    for item in stored if isinstance(stored, list) else []:
        if (
            isinstance(item, list)
            and len(item) == 3
            and all(flow.stored_number(v) for v in item)
            and -50 <= item[1] <= 45
            and 5 <= item[2] <= 35
        ):
            out.append(tuple(float(v) for v in item))
    return sorted(out)[-(7 * 24 + 2) :]


def _disturbed(snap) -> bool:
    """Same blockers as the panel, the program editor and local control: an unfinished
    ventilation rollback is still ventilation even when the mode has already switched back."""
    return bool(snap.open_window_state or snap.mode == 'ventilation' or snap.rollback or snap.rollback_at)


def _hand_value(cfg, need, applied):
    """What to set by hand: as few changes as possible for the most benefit.

    Keep the current value while it covers the week's need and is not far
    above it (the relay cuts any surplus; condensing loses ~1 %); otherwise
    jump to a round step that will hold for weeks, not to the exact need.
    """
    limits = flow.hand_limits(cfg)
    if not limits:
        return None
    low, high = limits
    step = min(high, max(low, SET_STEP * math.ceil(need / SET_STEP)))
    if applied is None:
        return flow.clamp(int(step), low, high)
    if need > applied + ADVICE_K or need <= applied - LOWER_MARGIN:
        return flow.clamp(int(step), low, high)
    return flow.clamp(int(round(applied)), low, high)


@dataclass(frozen=True)
class _Moment:
    """What one tick of the advisor sees."""

    now: float
    cfg: dict
    target: float
    outdoor: float
    learn: bool
    room: float | None
    heating: bool | None
    modulation: float | None
    disturbed: bool  # window open or ventilation: teaches nothing
    automatic: bool  # a boiler entity is set by Home Assistant
    fixed: bool  # the user keeps the boiler on their own value on purpose
    out: tuple | None  # (value, low, high, step) of that entity
    applied: float | None  # value set by hand on the boiler
    water: float | None  # the boiler's one known value, if it has one


class FlowAdvisor:
    def __init__(self, hass, entry, runtime, store, stored=None):
        self.hass, self.entry, self.runtime, self.store = hass, entry, runtime, store
        self.registry = None
        self._config = dict(self.entry.options)
        self._source = self._config.get('outdoor_entity')
        self.mode_uncertain = False
        self.save_pending = False
        self.outdoor = flow.OutdoorAverage()
        stored = stored if isinstance(stored, dict) else {}
        if isinstance(stored.get('flow_config'), dict):
            self._config = stored['flow_config']
            self._source = stored.get('source')
        self.trim = flow.Trim(stored.get('trim', 0.0))
        # Hand-set boiler (relay only): offset learned from the value set by hand.
        self.bound = flow.BoundTrim(stored.get('bound'))
        self.steady = flow.Steady()
        # Hourly (hour start, coldest smoothed outdoor, highest target) of the
        # last week; stored, so a restart does not forget the cold nights.
        self.cold = deque(_hours(stored.get('cold')) if entry.options.get('history_outdoor', True) else [])
        self._target = None  # (target, since, last seen)
        self._kept_target = self.cold[-1][2] if self.cold else None
        # The live recommendation can use private samples. Neither its hourly
        # minima nor its exponential average may feed the persistent history.
        self.recorded_cold = self.cold.copy()
        self.recorded_outdoor = flow.OutdoorAverage()
        # Kept here too, so a disabled or unrestored select does not fall back
        # to 'follow' (which would write to an output entity again).
        self.has_stored_mode = stored.get('mode') in ('follow', 'fixed')
        if self.has_stored_mode:
            runtime.boiler_mode = stored['mode']
        self._saved_mode = runtime.boiler_mode
        self.last_report = None  # (time, report) shown stale during a weather gap
        self._lock = asyncio.Lock()
        self._history_dirty = False
        self._saved_at = monotonic()
        self._learned_at = None
        self.advice_since = None  # when the hand value first differed by >= 2 K
        self.advice_sign = 0
        advice = stored.get('advice')
        if (
            isinstance(advice, list)
            and len(advice) == 2
            and advice[0] in (-1, 1)
            and type(advice[0]) is int
            and flow.stored_number(advice[1])
        ):
            # The 'lower' wait survives a restart instead of starting over.
            self.advice_sign, self.advice_since = int(advice[0]), float(advice[1])
        self.evidence = deque()  # (time, heating, target - room), undisturbed only
        self.evidence_target = self.evidence_water = None
        self.written_at = None
        self.ticked_at = None
        last_sample = stored.get('advice_checked')
        self._last_advice_sample = last_sample if flow.stored_number(last_sample) else None
        self.limit = None
        self.last_flow = None
        self.written_value = None

    def _check_config(self):
        options = self.entry.options
        source = options.get('outdoor_entity')
        if not source and hasattr(self.hass.states, 'async_all'):
            weather = self.hass.states.async_all('weather')
            if len(weather) == 1:
                source = weather[0].entity_id
        previous = self._config
        self._config = dict(options)
        changed = source and self._source and source != self._source
        changed = changed or options.get('outdoor_entity') != previous.get('outdoor_entity')
        self._source = source or self._source
        if not changed and not any(
            previous.get(k) != options.get(k) for k in set(previous) | set(options) if k.startswith('flow_')
        ):
            return
        self.last_report = self.last_flow = self.written_value = self.limit = None
        self.evidence.clear()
        self.trim, self.bound, self.steady = flow.Trim(), flow.BoundTrim(), flow.Steady()
        self.advice_sign, self.advice_since = 0, None
        self._learned_at = self._last_advice_sample = None
        if changed:
            self.outdoor = flow.OutdoorAverage()
            self.recorded_outdoor = flow.OutdoorAverage()
            self.cold.clear()
            self.recorded_cold.clear()
            stats = self.runtime.statistics
            if stats is not None:
                stats.last = stats.cycle_start = None
        self._save()

    def _output(self):
        """(current, low, high, step) of the boiler entity, or None if it cannot take a value."""
        entity_id = self.entry.options.get('flow_output_entity')
        if not entity_id or not entity_id.startswith('number.'):
            return None
        if self.registry is not None:
            registered = self.registry.async_get(entity_id)
            if registered is not None and registered.platform == 'cosa_local':
                return None
        current = _number(self.hass, entity_id)
        if current is None:
            return None
        attrs = self.hass.states.get(entity_id).attributes
        limits = flow.output_limits(flow.settings(self.entry.options), attrs)
        return (current, *limits, attrs.get('step')) if limits else None

    async def tick(self, now=None, write=True) -> None:
        """Minute tick; ``write=False`` only refreshes the report (hand value
        or mode just changed), without touching a boiler entity."""
        async with self._lock:
            if write:
                self.ticked_at = monotonic()
            await self._tick(time() if now is None else now, write)

    async def _tick(self, now, write=True) -> None:
        runtime = self.runtime
        if runtime.statistics_closing:
            return
        self._check_config()
        learn = self._begin(now)
        runtime.flow_report = None
        if runtime.closed:
            return
        mode = runtime.boiler_mode
        if mode != self._saved_mode:
            self._saved_mode = mode
            self._save()
        snap = runtime.snapshot()
        sample = runtime.backend.outdoor() if runtime.simulation else outdoor_observation(self.hass, self.entry, now)
        if snap is None or sample is None or snap.operation_mode != 'heating':
            self._pause(now, snap, mode)
            return
        m = self._measure(now, snap, self._record_weather(now, sample, snap.target), learn)
        adequacy = self._adequacy(now, m.target, m.room, m.heating, m.disturbed, learn, m.water)
        offset = self._learn(m)
        report = flow.calculate(m.cfg, m.target, m.outdoor, m.room, offset)
        if not m.automatic:
            report.update(self._by_hand(m, offset))
        report.update({'boiler_mode': 'fixed' if m.fixed else 'follow', 'adequacy': adequacy})
        # Fixed: only measured evidence speaks, never the curve.
        if m.fixed and adequacy == 'short' and not report.get('hand_blocked'):
            self._ask_for_more(m, report)
        if self.mode_uncertain:
            report['mode_uncertain'] = True
        if m.automatic and m.out is None:
            report['output_blocked'] = True
        # The one value to show: by hand it must do for days, so it is not the one of this moment.
        by_hand = report.get('manual')
        report['recommended'] = report['flow'] if by_hand is None else by_hand
        runtime.flow_report = report
        self.last_report = (now, report)
        self.last_flow = report['flow']
        # The boiler entity may have a narrower range than the curve limits.
        bounded = report['flow'] if m.out is None else self._bounded(report['flow'], m.out)
        self.limit = report['limit'] or (
            'high' if bounded < report['flow'] else 'low' if bounded > report['flow'] else None
        )
        if write and not m.disturbed and not m.fixed:
            await self._write(report['flow'])

    def _begin(self, now) -> bool:
        """Periodic save and a clock set back; True when this minute may teach."""
        if not self.entry.options.get('history_outdoor', True):
            self.stop_recording()
        if self._history_dirty and monotonic() - self._saved_at >= self.entry.options.get('history_minutes', 15) * 60:
            self._save()
        if self._learned_at is not None and now < self._learned_at:
            self._learned_at = self.last_report = None
            self.evidence.clear()
            self.trim.reset()
            self.bound.reset()
        if self.advice_since is not None and self.advice_since > now:
            self.advice_sign, self.advice_since = 0, None
        # A recompute between minute ticks refreshes the report but must not
        # feed the learners a second sample for the same minute.
        learn = self._learned_at is None or now - self._learned_at >= 50
        if learn:
            self._learned_at = now
        return learn

    def _pause(self, now, snap, mode) -> None:
        """No weather or no heating: nothing to compute, nothing to learn."""
        self.trim.reset()
        self.bound.reset()
        if (
            snap is not None
            and snap.operation_mode == 'heating'
            and self.last_report is not None
            and 0 <= now - self.last_report[0] <= MAX_WEATHER_AGE
        ):
            # Weather briefly missing: keep the last result, marked stale.
            blocked = bool(self.entry.options.get('flow_output_entity')) and self._output() is None
            report = {**self.last_report[1], 'stale': True, 'boiler_mode': mode, 'advice': None, 'adequacy': None}
            report.pop('raise_to', None)
            report.update(mode_uncertain=self.mode_uncertain, output_blocked=blocked)
            if 'manual' in report:
                report.update(boiler_set=self.runtime.boiler_set, manual_delta=None)
            self.runtime.flow_report = report
            return
        self.last_report = None
        self.advice_since, self.advice_sign = None, 0
        self.evidence.clear()

    def _settled_target(self, now, target) -> float:
        """The target without short raises: a week's hand setting must not follow a minute at 25 C."""
        held, since, seen = self._target or (None, now, now)
        if held != target or not 0 <= now - seen <= 600:
            since = now
        self._target = (target, since, now)
        if self._kept_target is None or target <= self._kept_target or now - since >= TARGET_HOLD:
            self._kept_target = target
        return self._kept_target

    def _record_weather(self, now, sample, target) -> float:
        """Smoothed outdoor temperature; remembers the coldest hours of the week."""
        outdoor = self.outdoor.update(now, sample)
        target = self._settled_target(now, target)
        self._observe_hour(self.cold, now, outdoor, target)
        if self.entry.options.get('history_outdoor', True):
            recorded = self.recorded_outdoor.update(now, sample)
            if self._observe_hour(self.recorded_cold, now, recorded, target) and not self.mode_uncertain:
                # Keep the current minimum in memory. A clean shutdown flushes
                # this even if the periodic save is not yet due.
                self._history_dirty = self.save_pending = True
        return outdoor

    def _measure(self, now, snap, outdoor, learn) -> _Moment:
        """Everything this tick looks at, read once."""
        runtime, options = self.runtime, self.entry.options
        heat = runtime.controller.live.health.get('combiState')
        automatic = bool(options.get('flow_output_entity'))
        fixed = runtime.boiler_mode == 'fixed'
        out = self._output() if automatic else None
        applied = None if automatic else runtime.boiler_set
        return _Moment(
            now=now,
            cfg=flow.settings(options),
            target=snap.target,
            outdoor=outdoor,
            learn=learn,
            room=runtime.sensor('temperature'),
            heating=heat == 'on' if heat in ('on', 'off') else None,
            modulation=_number(self.hass, options.get('flow_modulation_entity')),
            disturbed=_disturbed(snap),
            automatic=automatic,
            fixed=fixed,
            out=out,
            applied=applied,
            # A value kept on purpose is judged on the time since it was set. In
            # follow mode it moves with the weather, so there is no single value.
            water=applied if not automatic else out[0] if fixed and out is not None else None,
        )

    def _learn(self, m) -> float:
        """Feed the learners; the correction (K) of the curve that applies now.

        The trim corrects the water temperature the boiler really gets, so it
        is used only with an output entity, and it learns only while that
        entity still holds what was written (not unavailable, not overridden).
        """
        uses_trim = m.cfg['learn'] and m.automatic and not m.fixed
        uses_bound = m.cfg['learn'] and m.applied is not None
        if not (uses_trim and self._following(m.out)):
            self.trim.reset()
        elif m.learn and self.trim.observe(
            m.now, None if m.disturbed else m.target, m.room, m.heating, m.modulation, self.limit
        ):
            self._save()
        if not uses_bound or m.disturbed:
            self.bound.reset()
        elif m.learn and self.bound.observe(
            m.now, m.target, m.room, m.heating, m.applied, flow.curve(m.cfg, m.target, m.outdoor), m.modulation
        ):
            self._save()
        return self.trim.value if uses_trim else self.bound.value if uses_bound else 0.0

    def _following(self, out) -> bool:
        """The boiler holds what was written, or (written or not, e.g. after a
        hand change converged back) sits on the recommendation."""
        if out is None:
            return False
        return (self.written_value is not None and abs(out[0] - self.written_value) <= 0.5) or (
            self.last_flow is not None and abs(out[0] - self._bounded(self.last_flow, out)) < WRITE_STEP
        )

    def _by_hand(self, m, offset) -> dict:
        """What to set on the boiler by hand. That happens now and then, not
        daily: cover the coldest hour and the comfort target of the last week."""
        cold = min(x for _t, x, _g in self.cold)
        comfort = max(g for _t, _x, g in self.cold)
        need = self.steady.update(flow.manual_setting(m.cfg, comfort, cold, offset))
        manual = _hand_value(m.cfg, need, m.applied)
        delta = None if m.applied is None or manual is None else round(manual - m.applied, 1)
        advice = None
        if m.fixed:
            self.advice_since, self.advice_sign = None, 0
        else:
            advice = self._advice(m.now, delta)
        report = {
            'manual': manual,
            'need': need,
            'boiler_set': m.applied,
            'manual_delta': delta,
            'advice': advice,
            'cold_outdoor': round(cold, 1),
        }
        return {'hand_blocked': True, **report} if manual is None else report

    def _ask_for_more(self, m, report) -> None:
        """The kept value measurably does not warm the room: name a higher one."""
        applied = m.applied
        if applied is None and m.automatic:
            applied = m.out[0] if m.out else None  # what the boiler entity really holds
        base = applied if applied is not None else report['flow']
        top = math.floor(min(flow._limits(m.cfg)[1], 80))
        raise_to = round(min(top, max(report.get('manual', report['flow']), base + 3)))
        if raise_to > base:  # else already at the top of the range
            report['raise_to'] = raise_to

    def _advice(self, now, delta):
        """'raise' at once, 'lower' after it held for hours; None below 2 K."""
        sign = 0 if delta is None or abs(delta) < 1 else (1 if delta > 0 else -1)
        # A long absence is not evidence that the boiler stayed too hot.
        previous = self._last_advice_sample
        self._last_advice_sample = now
        if sign == -1 and self.advice_sign == -1 and (previous is None or not 0 <= now - previous <= 3600):
            self.advice_since = now
        if sign != self.advice_sign:
            self.advice_sign = sign
            self.advice_since = now if sign else None
            self._save()
        if not sign:
            return None
        if sign > 0:
            return 'raise'
        # A fresh restart knows only a few hours of weather: never lower on that.
        hour = now - now % 3600
        covered = 3600 * len(
            {stamp for stamp, _, _ in self.cold if hour - COLD_SPAN <= stamp < hour and stamp % 3600 == 0}
        )
        if now - self.advice_since < ADVICE_LOWER_AFTER or covered < LOWER_COVERAGE:
            return None
        return 'lower'

    def _adequacy(self, now, target, room, heating, disturbed, learn=True, water=None):
        """'short' | 'ok' | 'ample' from the last 3 h, or None without enough data.

        Measured, not modelled: heat demanded nearly all the time while the
        room stays clearly under target means the water is not warm enough.
        ``water``: the boiler setting, if known; a new one starts a new judgement.
        """
        if water is not None and water != self.evidence_water:
            self.evidence_water = water
            self.evidence.clear()
        if disturbed or None in (target, room, heating) or target != self.evidence_target:
            self.evidence.clear()
            self.evidence_target = None if disturbed else target
            return None
        if self.evidence and (now - self.evidence[-1][0] > 600 or now < self.evidence[-1][0]):
            self.evidence.clear()  # a gap: start over
        if not self.evidence or (learn and now > self.evidence[-1][0]):
            self.evidence.append((now, heating, target - room, None, None, 0.0))
        while now - self.evidence[0][0] > EVIDENCE_SPAN:
            self.evidence.popleft()
        if self.evidence[-1][0] - self.evidence[0][0] < EVIDENCE_SPAN - 600:
            return None
        gap, duty, *_ = flow.time_means(self.evidence)
        if duty >= SHORT_DUTY and gap >= SHORT_GAP:
            return 'short'
        if duty <= AMPLE_DUTY and gap <= AMPLE_GAP:
            return 'ample'
        return 'ok'

    def stop_recording(self):
        if self.recorded_cold or self.recorded_outdoor.at is not None:
            self.recorded_outdoor = flow.OutdoorAverage()
            self.recorded_cold.clear()
            self._save()

    @staticmethod
    def _observe_hour(hours, now, outdoor, target):
        hour = now - now % 3600
        changed = False
        while hours and hours[-1][0] > hour:
            hours.pop()
            changed = True
        while hours and now - hours[0][0] > COLD_SPAN + 3600:
            hours.popleft()
            changed = True
        if not hours or hours[-1][0] != hour:
            hours.append((hour, outdoor, target))
            return True
        _, low, high = hours[-1]
        if outdoor < low or target > high:
            hours[-1] = (hour, min(low, outdoor), max(high, target))
            changed = True
        return changed

    async def confirm_mode(self, option):
        """Require a durable user choice after failed restoration."""
        async with self._lock:
            if self.runtime.closed or self.runtime.statistics_closing:
                raise RuntimeError('Entry closing')
            try:
                if not self.runtime.simulation:
                    await save_checked(self.store, 'flow_storage', {**self.storage_data(), 'mode': option})
            except Exception:
                self.runtime.boiler_mode = 'fixed'
                self.mode_uncertain = True
                self.save_pending = False
                self.last_report = self.runtime.flow_report = None
                raise
            self.mode_uncertain = False
            self._saved_mode = self.runtime.boiler_mode = option
            self.has_stored_mode = True

    def _save(self):
        if self.mode_uncertain or self.runtime.statistics_closing:
            return
        self.save_pending = True
        self.store.async_delay_save(self.storage_data, 1)
        self._history_dirty = False
        self._saved_at = monotonic()

    def storage_data(self):
        return {
            'flow_config': {k: v for k, v in self._config.items() if k.startswith('flow_') or k == 'outdoor_entity'},
            'source': self._source,
            'trim': self.trim.value,
            'bound': self.bound.to_json(),
            'cold': [list(h) for h in self.recorded_cold] if self.entry.options.get('history_outdoor', True) else [],
            'mode': self.runtime.boiler_mode,
            'advice_checked': self._last_advice_sample if self.advice_sign == -1 else None,
            'advice': (
                [self.advice_sign, self.advice_since] if self.advice_sign and self.advice_since is not None else None
            ),
        }

    @staticmethod
    def _bounded(value, out):
        _current, low, high, step = out
        if step:
            value = round(low + step * round((value - low) / step), 8)
        return flow.clamp(value, low, high)

    def boiler_plan(self, now=None) -> dict:
        """What the boiler entity holds and when it is written next, for the panel.

        No time while nothing is to be written: the value is right, it is kept on
        purpose, a window is open, or the weather is missing.
        """
        out = self._output()
        plan = {'boiler_now': None if out is None else out[0], 'next_write_at': None}
        report, snap = self.runtime.flow_report, self.runtime.snapshot()
        if (
            out is None
            or snap is None
            or report is None
            or report.get('stale')
            or self.mode_uncertain
            or self.runtime.boiler_mode == 'fixed'
            or _disturbed(snap)
            or self.ticked_at is None
            or abs(self._bounded(report['flow'], out) - out[0]) < WRITE_STEP
        ):
            return plan
        allowed = self.ticked_at if self.written_at is None else self.written_at + WRITE_INTERVAL
        ticks = max(1, math.ceil((allowed - self.ticked_at) / TICK))
        wait = self.ticked_at + ticks * TICK - monotonic()
        return {**plan, 'next_write_at': round((time() if now is None else now) + max(0, wait))}

    async def _write(self, value) -> None:
        """Optional: set a boiler ``number`` entity (OpenTherm, eBUS, ESPHome...)."""
        out = self._output()
        # Wall clock corrections must neither bypass nor prolong the cooldown.
        now = monotonic()
        if (
            self.mode_uncertain
            or out is None
            or (self.written_at is not None and now - self.written_at < WRITE_INTERVAL)
        ):
            return
        value = self._bounded(value, out)
        if abs(value - out[0]) < WRITE_STEP:
            return
        self.written_at = now
        try:
            # A hung boiler integration must not stall the next minute's tick.
            async with asyncio.timeout(30):
                await self.hass.services.async_call(
                    'number',
                    'set_value',
                    {'entity_id': self.entry.options.get('flow_output_entity'), 'value': value},
                    blocking=True,
                )
            self.written_value = value
        except Exception as err:  # the boiler integration may be offline
            _LOGGER.warning('Cosa Local: boiler setpoint not written (%s)', type(err).__name__)


async def attach(hass, entry, runtime):
    if runtime.simulation:
        advisor = FlowAdvisor(hass, entry, runtime, NoStore(), {'cold': runtime.simulated_cold})
        await advisor.tick(write=False)
        return advisor
    store = Store(hass, 1, f'cosa_local_flow.{entry.entry_id}', private=True, atomic_writes=True)
    try:
        stored = await store.async_load()
        # HA can move malformed JSON aside and return None. An existing
        # actuator without a saved mode must not silently start following.
        if stored is None:
            uncertain = bool(entry.options.get('flow_output_entity'))
        else:
            uncertain = not isinstance(stored, dict) or stored.get('mode') not in ('fixed', 'follow')
    except Exception as err:
        _LOGGER.warning('Cosa Local flow settings could not be loaded (%s)', type(err).__name__)
        stored, uncertain = None, True
    uncertain = uncertain or blocked(store, 'flow_storage')
    if uncertain:
        runtime.boiler_mode = 'fixed'
        report(store, 'flow_storage', True)
    advisor = FlowAdvisor(hass, entry, runtime, store, stored)
    if uncertain:
        runtime.boiler_mode = advisor._saved_mode = 'fixed'
    advisor.mode_uncertain = uncertain
    advisor.has_stored_mode |= uncertain
    # No additional SD writes. A fresh process cannot know the last send time.
    advisor.written_at = monotonic()
    advisor.registry = entity_registry.async_get(hass)
    return advisor
