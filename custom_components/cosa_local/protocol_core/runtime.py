"""In-process controller for the future Home Assistant custom integration.

Transport is a trusted local MQTT/TLS adapter; it MUST bind publish to the
specified authenticated connection, reject stale sessions, and deliver only
non-retained device-originated messages. No network or filesystem I/O here.
The journal interface stores only a durable boolean; no raw packets or IDs.
All methods run on the same asyncio event loop (HA's loop).
"""
from __future__ import annotations

import asyncio
from collections import deque
from time import time
import hashlib
import json
import logging
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from time import monotonic
from typing import Any, Mapping, Protocol, Callable
from uuid import uuid4

from . import protocol as p

_LOGGER = logging.getLogger(__name__)


class LocalTransport(Protocol):
    async def publish(self, session: str, topic: str, payload: bytes) -> None:
        """Send only on this still-authenticated connection; no reconnect/retry."""
        ...


class PendingStore(Protocol):
    async def load_pending(self) -> bool:
        """Return False for a genuinely new store; raise on corrupt storage."""
        ...

    async def save_pending(self, pending: bool) -> None:
        """Atomically and durably save before returning. Raise on failure."""
        ...


class Unavailable(RuntimeError):
    pass


def _lockless(snap):
    """childLock comes from the thermostat on its own; it never invalidates a write."""
    return None if snap is None else replace(snap, child_lock=None)


class UncertainWrite(RuntimeError):
    pass


@dataclass(frozen=True)
class Result:
    result: str
    timer_delta_seconds: float | None = None


class LiveState:
    def __init__(self, identity: p.DeviceIdentity):
        self.identity = identity
        self.control: dict[str, Any] = {}
        self.settings: dict[str, Any] = {}
        self.health: dict[str, Any] = {}
        self.sensors: dict[str, Any] = {}
        self.profiles: dict[str, float] | None = None
        self.program: p.WeeklyProgram | None = None
        self.combi: dict[str, Any] | None = None  # this session's combiSettings
        self.node_confirmed = False
        self.partial_control = False
        self._cached_snapshot: p.Snapshot | None = None
        self._snapshot_dirty = True

    def _child_lock_evidence(self, action: str, d: Mapping[str, Any]) -> None:
        """Log once per HA run where a childLock report came from and its type.

        Debug only. Verified on hardware (2026-12-10): the thermostat reports
        {endpoint, childLock} when P04 changes. Identity values and the lock
        value itself are never logged, only their categories.
        """
        ident = self.identity

        def role(value):
            return ('absent' if value is None else 'receiver' if value == ident.receiver
                    else 'node' if value == ident.node else 'other')
        accepted = (action == 'telemetries' and ident.node_or_receiver(d)
                    and (d.get('node') == ident.node or ident.receiver_echo(d))
                    and type(d['childLock']) is bool)
        _LOGGER.debug(
            'Cosa Local: childLock report %s (action=%s, type=%s, device=%s, node=%s, master=%s, endpoint=%s)',
            'accepted' if accepted else 'ignored', action if action.isalnum() else '?',
            type(d['childLock']).__name__, role(d.get('device')), role(d.get('node')),
            role(d.get('currentMaster')), 'own' if d.get('endpoint') == ident.endpoint else 'absent/other')

    def ingest(self, event: p.Telemetry) -> bool:
        """True only for a recognized, identity-scoped message."""
        if event.topic != self.identity.telemetry_topic:
            return False
        d = event.data
        if isinstance(d, Mapping) and 'childLock' in d:
            self._child_lock_evidence(event.action, d)
        if event.action == 'deviceSetTemp':
            if ('endpoint' in d and d['endpoint'] != self.identity.endpoint
                or 'node' in d or d.get('device', self.identity.receiver) != self.identity.receiver
                or d.get('currentMaster', self.identity.receiver) != self.identity.receiver):
                return False
            q = d.get('targetTemperatures')
            self._snapshot_dirty = True
            self.profiles = ({k: q[k] for k in p.PROFILES}
                             if isinstance(q, Mapping) and all(p.number(q.get(k), p.MIN_TEMP, p.MAX_TEMP) for k in p.PROFILES)
                             else None)
            return True
        if event.action != 'telemetries' or not self.identity.node_or_receiver(d):
            return False
        is_node = d.get('node') == self.identity.node
        # Classify the origin before mutating any state. A device-only node
        # identity without the observed node field is not a receiver echo.
        if not is_node and not self.identity.receiver_echo(d):
            return False
        self._snapshot_dirty = True
        projected = p.sensor_projection(self.identity, event)
        if not is_node:
            # The room measurements are from the paired thermostat, not the receiver.
            projected.pop('temperature', None)
            projected.pop('humidity', None)
        self.sensors.update(projected)
        if 'childLock' in d and type(d['childLock']) is not bool:
            self.sensors.pop('childLock', None)
        if is_node:
            if p.number(d.get('temperature'), -30, 60) and p.number(d.get('humidity'), 0, 100):
                self.node_confirmed = True
            return True
        if p.CONTROL_FIELDS <= d.keys():
            self.control = {k: d[k] for k in p.CONTROL_FIELDS}
            self.partial_control = False
        elif any(k in d and d[k] != self.control.get(k) for k in p.CONTROL_FIELDS):
            self.partial_control = True
        for k in ('pairState', 'failState', 'combiState'):
            if k in d:
                self.health[k] = d[k]
        for k in ('openWindowEnable', 'openWindowDuration', 'openWindowState', 'rollback', 'rollbackAt'):
            if k in d:
                self.settings[k] = deepcopy(d[k])
        if isinstance(d.get('combiSettings'), Mapping):
            merged = dict(self.combi or {})
            for k in ('heating', 'cooling', 'pidWindowLow', 'pidWindowHigh'):
                if k not in d['combiSettings']:
                    continue
                v = d['combiSettings'][k]
                if (type(v) is bool) if k in ('heating', 'cooling') else p.number(v, 0, 5):
                    merged[k] = v
                else:  # present but unusable: forget, never keep an older value
                    merged.pop(k, None)
            self.combi = merged
        if 'schedule' in d or 'schedulePresetType' in d:
            try:
                if type(d.get('schedulePresetType')) is not int or d['schedulePresetType'] != 4:
                    raise ValueError('schedule type')
                self.program = p.WeeklyProgram.decode(d.get('schedule'))
            except (ValueError, TypeError):
                self.program = None
        return True

    def snapshot(self) -> p.Snapshot | None:
        """Reuse the immutable current-session snapshot until accepted telemetry.

        Controller.snapshot still checks route readiness and all freshness
        deadlines on every read. This cache never extends those deadlines.
        """
        if self._snapshot_dirty:
            self._cached_snapshot = self._build_snapshot()
            self._snapshot_dirty = False
        return self._cached_snapshot

    def _build_snapshot(self) -> p.Snapshot | None:
        """Never fill missing live state with cached or default settings."""
        if (not self.node_confirmed or self.partial_control or self.program is None
            or self.profiles is None or not p.CONTROL_FIELDS <= self.control.keys()
            or self.health.get('pairState') != 'connected'
            or not (self.health.get('failState') is False or self.health.get('failState') == 'false')
            or self.health.get('combiState') not in ('on', 'off')):
            return None
        s, c = self.settings, self.control
        if not {'rollback', 'rollbackAt', 'openWindowEnable', 'openWindowDuration', 'openWindowState'} <= s.keys():
            return None
        rollback, at = s['rollback'], s['rollbackAt']
        if rollback not in (None, {}) and (not isinstance(rollback, dict) or set(rollback) != {'mode','option'}
            or rollback.get('mode') not in p.TESTED_MODES or rollback.get('option') not in p.PROFILES):
            return None
        if at not in (None, ''):
            try:
                p.parse_timestamp(at)
            except (ValueError, TypeError):
                return None
        try:
            return p.Snapshot(c['mode'], c['option'], c['operationMode'], c['targetTemperature'],
                self.profiles, self.program, s['openWindowEnable'], s['openWindowDuration'],
                s['openWindowState'], self.sensors.get('childLock'), rollback or None, at or None)
        except (ValueError, TypeError, KeyError):
            return None


def matches(s: p.Snapshot, command: p.Command, combi: Mapping[str, Any] | None = None) -> bool:
    """Check latest coherent state, not just any matching historical echo."""
    e = command.expectation()
    if command.kind == 'combi':
        return p.combi_matches(combi, e)
    if command.kind in ('mode', 'profiles'):
        return (s.mode == e['mode'] and (e['option'] is None or s.option == e['option'])
                and all(p.same_temp(s.profiles[k], e['profiles'][k]) for k in p.PROFILES)
                and not s.open_window_state and not s.rollback and not s.rollback_at)
    if command.kind == 'program':
        return s.program.encode() == e['schedule']
    if command.kind == 'setting':
        return all({'openWindowEnable': s.open_window_enabled, 'openWindowDuration': s.open_window_duration}[k] == v for k, v in e.items())
    if command.kind == 'ventilation_on':
        return s.mode == 'ventilation' and s.option == e['option'] and s.rollback == e['rollback'] and bool(s.rollback_at)
    if command.kind == 'ventilation_off':
        return (s.mode == e['mode'] and p.ventilation_return_matches(e, s.option, s.target)
                and all(p.same_temp(s.profiles[k], e['profiles'][k]) for k in p.PROFILES)
                and s.program.encode() == e['schedule']
                and not s.open_window_state and not s.rollback and not s.rollback_at)
    return False


class Controller:
    """HA-owned session/state runtime; no raw publish service or extra HTTP API."""
    def __init__(self, identity: p.DeviceIdentity, transport: LocalTransport, store: PendingStore,
                 *, timeout: float = 8, stale_after: float = 120,
                 telemetry_stale_after: float = 21600,
                 ready_check: Callable[[], bool] = lambda: True,
                 clock: Callable[[], float] = monotonic,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 auto_reconcile: bool = False):
        if timeout <= 0 or stale_after <= 0 or telemetry_stale_after <= 0:
            raise ValueError('invalid timing')
        self.identity, self.transport, self.store = identity, transport, store
        self.timeout, self.stale_after, self.clock, self.now = timeout, stale_after, clock, now
        self.telemetry_stale_after, self.ready_check = telemetry_stale_after, ready_check
        # Automatic mode: an unconfirmed write is never retried, but the next
        # command is accepted once a fresh coherent device state is available.
        self.auto_reconcile = auto_reconcile
        self.combi_fallback = None  # () -> startup combiSettings (HA layer)
        self.session: str | None = None
        self.connected_at = self.connected_clock = None
        self.last_confirmed_at = self.last_latency_ms = None
        self.last_problem = self.problem_at = None
        self.disconnects = deque(maxlen=86400)
        self.live = LiveState(identity)
        self.sequence = 0
        self.last_seen: float | None = None
        self.last_control_seen: float | None = None
        self.last_receiver_seen: float | None = None
        self.last_temperature_seen: float | None = None
        self.last_humidity_seen: float | None = None
        self.loaded = False
        self.pending = True
        self._lock = asyncio.Lock()
        self._changed = asyncio.Event()
        self._confirmation: p.Confirmation | None = None
        self._wire_sent = False
        self._permit = None
        self._wire_base: p.Snapshot | None = None
        # (session, clock) of the last write left unconfirmed in this run; None
        # when the pending marker came from disk (any new session is fresh).
        self._uncertain_mark: tuple[str | None, float] | None = None

    async def initialize(self) -> None:
        if self.loaded:
            raise RuntimeError('already initialized')
        pending = await self.store.load_pending()
        if type(pending) is not bool:
            raise ValueError('invalid pending marker')
        self.pending, self.loaded = pending, True

    def connected(self) -> str:
        """Called only by a transport after authenticating the peer."""
        self.connected_at, self.connected_clock = int(time()), self.clock()
        self.session = uuid4().hex
        self.live = LiveState(self.identity)
        self.sequence = 0
        self.last_seen = self.clock()
        self.last_control_seen = self.last_receiver_seen = self.last_temperature_seen = self.last_humidity_seen = None
        self._changed.set()
        return self.session

    def disconnected(self, session: str) -> None:
        if self.session == session:
            self.disconnects.append(self.clock())
            self.last_problem, self.problem_at = 'disconnected', int(time())
            self.session = None
            self.last_seen = None
            self.last_control_seen = self.last_receiver_seen = self.last_temperature_seen = self.last_humidity_seen = None
            self.live = LiveState(self.identity)
            self._changed.set()

    def health_summary(self):
        """Current runtime only. No device identifiers or raw exceptions."""
        now = self.clock()
        while self.disconnects and now - self.disconnects[0] >= 86400:
            self.disconnects.popleft()
        return dict(connected_at=self.connected_at,
                    uptime=int(max(0, now-self.connected_clock)) if self.session else None,
                    disconnects=len(self.disconnects), last_confirmed_at=self.last_confirmed_at,
                    latency_ms=self.last_latency_ms, problem=self.last_problem, problem_at=self.problem_at)

    def touch(self, session: str) -> None:
        """Authenticated transport heartbeat, not a source of control data."""
        if self.session == session:
            self.last_seen = self.clock()

    def receive(self, session: str, topic: str, action: str, data: Mapping[str, Any], *, retained: bool = False) -> bool:
        if session != self.session or self.session is None or retained or not isinstance(data, Mapping):
            return False
        self.sequence += 1
        event = p.Telemetry(session, self.sequence, topic, action, data)
        if not self.live.ingest(event):
            return False
        self.touch(session)
        if action == 'telemetries':
            if self.identity.receiver_echo(data):
                if data.keys() - {'endpoint', 'device'}:
                    self.last_receiver_seen = self.clock()
                if p.CONTROL_FIELDS <= data.keys():
                    self.last_control_seen = self.clock()
            if data.get('node') == self.identity.node:
                for key, lo, hi in (('temperature', -30, 60), ('humidity', 0, 100)):
                    if key in data:
                        setattr(self, 'last_'+key+'_seen', self.clock() if p.number(data[key], lo, hi) else None)
                        if not p.number(data[key], lo, hi):
                            self.live.sensors.pop(key, None)
        if self._confirmation is not None:
            self._confirmation.observe(event)
        self._changed.set()
        return True

    def prepare_wire_send(self, session: str, topic: str, payload: bytes) -> None:
        """Transport gate: call synchronously immediately before socket write.

        Only the current pending typed command can be sent, exactly once. Clear
        any echoes collected while the transport awaited its send lock.
        """
        c = self._confirmation
        if ((self._permit is not None and not self._permit())
            or c is None or not self.pending or self._wire_sent or self.session != session
            or c.session != session or topic != self.identity.control_topic
            or payload != c.command.payload or _lockless(self.snapshot()) != _lockless(self._wire_base)
            or not self._combi_flags_current(c.command)):
            raise UncertainWrite('outbound command or state no longer matches')
        self._confirmation = p.Confirmation(self.identity,c.command,session,self.sequence)
        self._wire_sent = True

    def _combi_flags_current(self, command: p.Command) -> bool:
        """A band write still carries the heating/cooling the device reports now."""
        if command.kind != 'combi':
            return True
        sent = command.updates()['combiSettings']
        live = self.live.combi or {}
        return all(live.get(k) == sent[k] for k in ('heating', 'cooling') if type(live.get(k)) is bool)             and type(live.get('heating')) is bool

    def session_alive(self) -> bool:
        """Authenticated session with a recent packet or MQTT keepalive ping."""
        return (self.session is not None and self.ready_check() and self.last_seen is not None
                and self.clock()-self.last_seen <= self.stale_after)

    def snapshot(self) -> p.Snapshot | None:
        """Coherent control state for the current live session.

        The receiver sends its full control state when it connects and then
        reports only changes; the battery thermostat reports room readings
        sparsely (hours apart at night when the room is stable). Control state
        therefore stays valid while the authenticated session is alive, as
        proven by MQTT keepalive pings. A full control echo and one room
        reading must have been seen in this session. A disconnect or silent
        session clears everything.
        """
        if (not self.session_alive() or self.last_control_seen is None
                or self.last_temperature_seen is None or self.last_humidity_seen is None):
            return None
        return self.live.snapshot()

    def reading(self, key: str) -> float | None:
        """Room reading, only while the session is alive and the value is recent."""
        bounds = {'temperature': (-30, 60), 'humidity': (0, 100)}.get(key)
        if bounds is None or not self.session_alive():
            return None
        seen, value = getattr(self, 'last_'+key+'_seen'), self.live.sensors.get(key)
        if seen is None or self.clock()-seen > self.telemetry_stale_after or not p.number(value, *bounds):
            return None
        return value

    def _state_fresh_since_uncertain(self) -> bool:
        """Live state is newer than the last unconfirmed write: a new session
        (the receiver resends its full state) or a later receiver state report."""
        if self._uncertain_mark is None:
            return True
        session, at = self._uncertain_mark
        return self.session != session or (self.last_receiver_seen is not None and self.last_receiver_seen > at)

    def _can_auto_clear(self) -> bool:
        return (self.loaded and self.pending and self.auto_reconcile and self.snapshot() is not None
                and self._state_fresh_since_uncertain())

    async def _auto_clear(self) -> None:
        if self._can_auto_clear():
            await self.store.save_pending(False)
            self.pending = False
            self._uncertain_mark = None

    @property
    def review_required(self) -> bool:
        """A pending marker needs user review unless automatic mode can clear it
        from live state that is newer than the unconfirmed write."""
        return self.pending and not self._can_auto_clear()

    @property
    def unconfirmed_write(self) -> bool:
        """The journal still records a write without device confirmation."""
        return self.pending

    @property
    def writable(self) -> bool:
        return self.loaded and not self.review_required

    def diagnostics(self) -> dict[str, bool]:
        """Deliberately excludes schedules, occupancy, IPs, IDs, tokens, temperatures."""
        return {'initialized': self.loaded, 'connected': self.session is not None,
                'live_ready': self.snapshot() is not None, 'pending_write': self.review_required}

    async def mark_startup_pending(self, session: str) -> None:
        """State-bearing bootstrap is also a write, not a connection heartbeat."""
        async with self._lock:
            if not self.loaded or self.session != session:
                raise Unavailable('startup session unavailable')
            self.pending = True
            await self.store.save_pending(True)
            if self.session != session:
                raise Unavailable('startup session changed')

    async def reconcile(self) -> None:
        """Explicit recovery after user review; reads only, never resends a write."""
        async with self._lock:
            before, session = self.snapshot(), self.session
            if not self.loaded or before is None:
                raise Unavailable('fresh live state required')
            if not self.pending:
                return
            async def finish_review():
                await self.store.save_pending(False)
                if self.session != session or self.snapshot() != before:
                    # Fail closed: memory stays pending even if restoring the disk marker fails.
                    try:
                        await self.store.save_pending(True)
                    except Exception:
                        _LOGGER.error('Cosa Local: could not restore the pending marker after a failed review')
                    raise Unavailable('state changed during review; review again')
                self.pending = False
                self._uncertain_mark = None

            # Once the reviewed clear begins, do not abandon the disk update
            # halfway through if the HA options request is cancelled.
            task = asyncio.create_task(finish_review())
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                await asyncio.gather(task, return_exceptions=True)
                raise

    def _build(self, s: p.Snapshot, operation: str, parameters: dict[str, Any]) -> p.Command:
        # Explicit public actions; there is no way to inject a raw topic/payload.
        if operation == 'manual' and set(parameters) == {'profile'}:
            return p.mode_command(s, 'manual', parameters['profile'])
        if operation == 'schedule' and not parameters:
            return p.mode_command(s, 'schedule')
        if operation == 'temperature' and set(parameters) == {'profile','value'}:
            return p.temperature_command(s, parameters['profile'], parameters['value'], self.now())
        if operation == 'program_slot' and set(parameters) == {'day','slot','profile'}:
            return p.program_command(s, s.program.edit_slot(**parameters))
        if operation == 'program' and set(parameters) == {'schedule'}:
            return p.program_command(s, p.WeeklyProgram.decode(parameters['schedule']), bulk=True)
        if operation == 'window_detection' and set(parameters) == {'enabled'}:
            return p.detection_command(s, parameters['enabled'])
        if operation == 'window_duration' and set(parameters) == {'minutes'}:
            return p.duration_command(s, parameters['minutes'])
        if operation == 'ventilation_on' and not parameters:
            return p.ventilation_start(s, self.now())
        if operation == 'ventilation_off' and not parameters:
            return p.ventilation_stop(s)
        if operation == 'pid_window' and set(parameters) == {'low', 'high'}:
            fallback = self.combi_fallback() if self.combi_fallback else None
            return p.pid_command(s, self.live.combi, parameters['low'], parameters['high'], fallback)
        raise ValueError('unsupported action or parameters')

    def program_revision(self) -> str | None:
        """Opaque revision binds a draft to a confirmed session and state."""
        snap = self.snapshot()
        if snap is None or self.session is None:
            return None
        value = [self.session, snap.program.encode(), snap.mode, snap.option,
                 dict(snap.profiles), snap.target, snap.open_window_enabled,
                 snap.open_window_duration, snap.open_window_state,
                 dict(snap.rollback or {}), snap.rollback_at,
                 (self.live.combi or {}).get('pidWindowLow'), (self.live.combi or {}).get('pidWindowHigh')]
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    async def apply_program_range(self, revision: str, day: int, start: int,
                                  end: int, profile: str) -> dict[str, Any]:
        """Apply one day's range as individually confirmed one-slot writes.

        No stale drafts, no automatic mode changes, no retry or compensation.
        A partial result is explicit; a pending marker requires reconciliation.
        """
        p.WeeklyProgram._index(day, start)
        if type(end) is not int or not start < end <= 96:
            raise ValueError('invalid exclusive end slot')
        if not isinstance(profile, str) or profile not in p.PROFILES:
            raise ValueError('unsupported profile')
        if not isinstance(revision, str) or len(revision) != 64:
            raise ValueError('invalid revision')
        return await self._apply_program_changes(revision, lambda program: [(day, i, profile) for i in range(start, end) if program.profile_at(day, i) != profile])

    async def apply_program_draft(self, revision: str, rows: list[str]) -> dict[str, Any]:
        """Validate a complete draft, then send only individually confirmed changes."""
        if type(rows) is not list or len(rows) != 7:
            raise ValueError('expected seven draft rows')
        draft = p.WeeklyProgram(tuple(rows))
        if set(draft.encode().replace(',', '')) - set(p.CODE_PROFILES):
            raise ValueError('unsupported draft code')
        # Re-use the same serialized, revision-checked, 30s bounded writer.
        # No direct program overwrite, blind retry or mode switch.
        return await self._apply_program_changes(revision, lambda program: [
            (day, slot, draft.profile_at(day, slot))
            for day in range(7) for slot in range(96)
            if program.rows[day][slot] != draft.rows[day][slot]
        ])

    async def copy_program_day(self, revision: str, source: int, destination: int) -> dict[str, Any]:
        p.WeeklyProgram._index(source, 0)
        p.WeeklyProgram._index(destination, 0)
        if source == destination:
            raise ValueError('source and destination must differ')
        return await self._apply_program_changes(revision, lambda program: [(destination, i, program.profile_at(source, i)) for i in range(96) if program.rows[source][i] != program.rows[destination][i]])

    async def _apply_program_changes(self, revision, changes) -> dict[str, Any]:
        if not isinstance(revision, str) or len(revision) != 64:
            raise ValueError('invalid revision')
        async with self._lock:
            initial = self.snapshot()
            await self._auto_clear()
            if (not self.loaded or self.pending or initial is None or
                    self.session is None or self.program_revision() != revision):
                raise Unavailable('stale or unavailable program; reload before editing')
            initial.require_normal()
            expected = initial.program
            # Validate unknown codes even when the requested range is unchanged.
            if set(expected.encode().replace(',', '')) - set(p.CODE_PROFILES):
                raise ValueError('unsupported program code')
            slots = changes(expected)
            session = self.session
            confirmed = 0
            # Bounded batches keep other HA controls from being queued behind a
            # very slow device. Finish any in-flight write; never cancel it just
            # because the batch budget expires.
            deadline = self.clock() + 30.0
            for day, slot, profile in slots:
                # External changes/reconnect must not turn a partial edit into an overwrite.
                current = self.snapshot()
                baseline = replace(initial, program=expected,
                                   child_lock=current.child_lock if current else None)
                if (self.pending or self.session != session or current != baseline
                        or self.clock() >= deadline):
                    return {'result': 'interrupted', 'confirmed': confirmed,
                            'requested': len(slots), 'pending': self.pending}
                try:
                    result = await self._execute_locked('program_slot', day=day,
                                                        slot=slot, profile=profile)
                except (Unavailable, UncertainWrite, ValueError, OSError):
                    return {'result': 'interrupted', 'confirmed': confirmed,
                            'requested': len(slots), 'pending': self.pending}
                if result.result != 'confirmed':
                    return {'result': 'interrupted', 'confirmed': confirmed,
                            'requested': len(slots), 'pending': self.pending}
                expected = expected.edit_slot(day, slot, profile)
                confirmed += 1
                current = self.snapshot()
                if (current is None or self.session != session or
                        current != replace(initial, program=expected, child_lock=current.child_lock)):
                    return {'result': 'interrupted', 'confirmed': confirmed,
                            'requested': len(slots), 'pending': self.pending}
            return {'result': 'confirmed' if slots else 'already_set',
                    'confirmed': confirmed, 'requested': len(slots), 'pending': self.pending}

    async def execute(self, operation: str, **parameters: Any) -> Result:
        async with self._lock:
            return await self._execute_locked(operation, **parameters)

    async def execute_if_revision(self, revision: str, operation: str, *, _permit=None, **parameters: Any) -> Result:
        """Reject stale panel drafts inside the command serialization lock."""
        async with self._lock:
            if not isinstance(revision, str) or len(revision) != 64 or self.program_revision() != revision:
                raise Unavailable('stale control state; read before writing')
            await self._auto_clear()
            if self.program_revision() != revision or (_permit is not None and not _permit()):
                raise Unavailable('control changed while waiting')
            if operation == 'pid_window':
                self._permit = lambda: self.program_revision() == revision and (_permit is None or _permit())
            else:
                self._permit = _permit
            try:
                return await self._execute_locked(operation, **parameters)
            finally:
                self._permit = None

    async def _manual_target_locked(self, base: p.Snapshot, session: str,
                                    parameters: dict[str, Any]) -> Result:
        """Set unused Custom, confirm it, then enter manual without changing the program."""
        if set(parameters) != {'value'} or not p.can_adjust_manual_target(base):
            raise ValueError('Custom must be unused by the weekly program in normal heating')
        update = p.temperature_command(base, 'custom', parameters['value'], self.now())
        profiles = update.expectation()['profiles']
        target = profiles['custom']
        if p.same_temp(base.target, target):
            return Result('already_set')
        updated = await self._execute_locked('temperature', profile='custom', value=target)
        current = self.snapshot()
        expected = replace(base, profiles=profiles, target=target if base.option == 'custom' else base.target,
                           child_lock=current.child_lock if current else None)
        if self.session != session or current != expected:
            raise UncertainWrite('Custom saved but state changed; no automatic mode switch')
        if base.mode == 'manual' and base.option == 'custom':
            return updated
        await self._execute_locked('manual', profile='custom')
        current = self.snapshot()
        expected = replace(expected, mode='manual', option='custom', target=target,
                           child_lock=current.child_lock if current else None)
        if self.session != session or current != expected:
            raise UncertainWrite('Manual Custom outcome changed; review current state')
        return Result('confirmed')

    async def _execute_locked(self, operation: str, **parameters: Any) -> Result:
        await self._auto_clear()
        if not self.loaded or self.pending:
            raise Unavailable('pending or uninitialized; no automatic retry')
        base, session = self.snapshot(), self.session
        if base is None or session is None:
            raise Unavailable('fresh coherent live state required')
        if operation == 'manual_target':
            return await self._manual_target_locked(base, session, parameters)
        command = self._build(base, operation, parameters)
        if matches(base, command, self.live.combi) and command.kind != 'ventilation_on':
            return Result('already_set')
        # Mark in memory before awaiting durable persistence. Any failure or
        # cancellation is fail-closed, including a failure before publish.
        self.pending = True
        try:
            await self.store.save_pending(True)
            if ((self._permit is not None and not self._permit()) or session != self.session
                    or _lockless(self.snapshot()) != _lockless(base) or not self._combi_flags_current(command)):
                raise UncertainWrite('state changed before send; review current state')
            self._confirmation = p.Confirmation(self.identity, command, session, self.sequence)
            self._wire_sent = False
            self._wire_base = base
            self._changed.clear()
            async with asyncio.timeout(self.timeout):
                sent = self.clock()
                await self.transport.publish(session, self.identity.control_topic, command.payload)
                while True:
                    if self.session != session:
                        raise UncertainWrite('connection changed; no retry')
                    current = self.snapshot()
                    if self._confirmation.complete and current is not None and matches(current, command, self.live.combi):
                        self.last_latency_ms = round((self.clock() - sent) * 1000)
                        self.last_confirmed_at = int(time())
                        result = Result('confirmed', self._confirmation.timer_delta_seconds if command.kind == 'ventilation_on' else None)
                        break
                    await self._changed.wait()
                    self._changed.clear()
            await self.store.save_pending(False)
            self.pending = False
            self._uncertain_mark = None
            return result
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.last_problem, self.problem_at = "unconfirmed", int(time())
            # No raw exception payload (may contain transport secrets).
            if isinstance(exc, UncertainWrite):
                raise
            raise UncertainWrite('write not confirmed or journal failed; no retry') from None
        finally:
            if self.pending:
                self._uncertain_mark = (session, self.clock())
            self._confirmation = None
            self._wire_sent = False
            self._wire_base = None
            if command.kind == 'combi' and self.pending and self.live.combi:
                # Unconfirmed: the device may run either band. Forget it so a
                # set-back is sent instead of answering already_set.
                self.live.combi.pop('pidWindowLow', None)
                self.live.combi.pop('pidWindowHigh', None)
