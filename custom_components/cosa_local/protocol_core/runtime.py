"""In-process controller of the Home Assistant integration.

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
from typing import Any, Awaitable, Callable, Collection, Mapping, Protocol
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
    """Not possible now; nothing was sent."""


class ApprovalRequired(Unavailable):
    """An older entry: a person must approve each new connection of the device."""


class StaleState(Unavailable):
    """The state changed since the request was made; nothing was sent."""


def _lockless(snap):
    """childLock comes from the thermostat on its own; it never invalidates a write."""
    return None if snap is None else replace(snap, child_lock=None)


class UncertainWrite(RuntimeError):
    """Sent, but the device did not confirm it."""


def describe(err: BaseException) -> str:
    """Reason for the log. Other exceptions may carry device data: type only."""
    name = type(err).__name__
    return f'{name}: {err}' if isinstance(err, (Unavailable, UncertainWrite)) else name


@dataclass(frozen=True)
class Result:
    result: str
    timer_delta_seconds: float | None = None


@dataclass(repr=False)
class _Request:
    """A service call that waits for its turn, and the state it expects then:
    the one it was made in plus what our own confirmed commands changed since."""

    session: str | None
    snapshot: p.Snapshot
    band: tuple[Any, Any]
    target_profile: str | None  # where a new target went when the call was made
    program_save: _ProgramSave | None = None  # the last own change, if it was one
    only_service_calls: bool = True  # nothing but other service calls went ahead
    refused: bool = False


@dataclass(frozen=True, repr=False)
class _ProgramSave:
    """Our own program save; ``conflict``: another program was reported meanwhile."""

    before: p.WeeklyProgram
    after: p.WeeklyProgram
    conflict: bool = False


def _option_follows_program(option: str, new_option: str, save: _ProgramSave) -> bool:
    """Some slot changed from ``option`` to ``new_option`` with this save."""
    old, new = p.PROFILE_CODES[option], p.PROFILE_CODES[new_option]
    return any(pair == (old, new) for pair in zip(save.before.encode(), save.after.encode()))


_CONTROL = ('mode', 'option', 'target')
_CHANGED_BY = {
    'mode': _CONTROL,
    'profiles': ('profiles', 'target'),
    'program': ('program',),
    'ventilation_on': (*_CONTROL, 'rollback', 'rollback_at'),
    'ventilation_off': (*_CONTROL, 'rollback', 'rollback_at'),
    'combi': (),  # the band is not part of the snapshot
}
_SETTINGS = {'openWindowEnable': 'open_window_enabled', 'openWindowDuration': 'open_window_duration'}


def _changed_fields(command: p.Command) -> tuple[str, ...]:
    """Snapshot fields a confirmed command changes; any other change is not ours."""
    if command.kind == 'setting':
        return tuple(_SETTINGS[name] for name in command.expectation())
    return _CHANGED_BY[command.kind]


class LiveState:
    def __init__(self, identity: p.DeviceIdentity):
        self.identity = identity
        self.control: dict[str, Any] = {}
        self.settings: dict[str, Any] = {}
        # Only a confirmed start in this session gives us an HA-clock deadline.
        # The device can echo a different, coarsely rounded rollbackAt.
        self.ventilation_estimate: str | None = None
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
            return (
                'absent'
                if value is None
                else 'receiver'
                if value == ident.receiver
                else 'node'
                if value == ident.node
                else 'other'
            )

        accepted = (
            action == 'telemetries'
            and ident.node_or_receiver(d)
            and (d.get('node') == ident.node or ident.receiver_echo(d))
            and type(d['childLock']) is bool
        )
        _LOGGER.debug(
            'Cosa Local: childLock report %s (action=%s, type=%s, device=%s, node=%s, master=%s, endpoint=%s)',
            'accepted' if accepted else 'ignored',
            action if action.isalnum() else '?',
            type(d['childLock']).__name__,
            role(d.get('device')),
            role(d.get('node')),
            role(d.get('currentMaster')),
            'own' if d.get('endpoint') == ident.endpoint else 'absent/other',
        )

    def ingest(self, event: p.Telemetry) -> bool:
        """True only for a recognized, identity-scoped message."""
        if event.topic != self.identity.telemetry_topic:
            return False
        d = event.data
        if isinstance(d, Mapping) and 'childLock' in d:
            self._child_lock_evidence(event.action, d)
        if event.action == 'deviceSetTemp':
            if (
                'endpoint' in d
                and d['endpoint'] != self.identity.endpoint
                or 'node' in d
                or d.get('device', self.identity.receiver) != self.identity.receiver
                or d.get('currentMaster', self.identity.receiver) != self.identity.receiver
            ):
                return False
            q = d.get('targetTemperatures')
            self._snapshot_dirty = True
            self.profiles = (
                {k: q[k] for k in p.PROFILES}
                if isinstance(q, Mapping) and all(p.number(q.get(k), p.MIN_TEMP, p.MAX_TEMP) for k in p.PROFILES)
                else None
            )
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
            if p.number(d.get('temperature'), -30, 60) or p.number(d.get('humidity'), 0, 100):
                self.node_confirmed = True
            return True
        if (
            d.get('mode', 'ventilation') != 'ventilation'
            or d.get('openWindowState') is True
            or any(k in d and d[k] != self.settings.get(k) for k in ('rollbackAt', 'rollback'))
        ):
            self.ventilation_estimate = None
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
        if (
            not self.node_confirmed
            or self.partial_control
            or self.program is None
            or self.profiles is None
            or not p.CONTROL_FIELDS <= self.control.keys()
            or self.health.get('pairState') != 'connected'
            or not (self.health.get('failState') is False or self.health.get('failState') == 'false')
            or self.health.get('combiState') not in ('on', 'off')
        ):
            return None
        s, c = self.settings, self.control
        if not {'rollback', 'rollbackAt', 'openWindowEnable', 'openWindowDuration', 'openWindowState'} <= s.keys():
            return None
        rollback, at = s['rollback'], s['rollbackAt']
        if rollback not in (None, {}) and (
            not isinstance(rollback, dict)
            or set(rollback) != {'mode', 'option'}
            or rollback.get('mode') not in p.ROLLBACK_MODES
            or rollback.get('option') not in p.PROFILES
        ):
            return None
        if at not in (None, ''):
            try:
                p.parse_timestamp(at)
            except (ValueError, TypeError):
                return None
        try:
            return p.Snapshot(
                c['mode'],
                c['option'],
                c['operationMode'],
                c['targetTemperature'],
                self.profiles,
                self.program,
                s['openWindowEnable'],
                s['openWindowDuration'],
                s['openWindowState'],
                self.sensors.get('childLock'),
                rollback or None,
                at or None,
            )
        except (ValueError, TypeError, KeyError):
            return None


def matches(s: p.Snapshot, command: p.Command, combi: Mapping[str, Any] | None = None) -> bool:
    """Check latest coherent state, not just any matching historical echo."""
    e = command.expectation()
    if command.kind == 'combi':
        return p.combi_matches(combi, e)
    if command.kind in ('mode', 'profiles'):
        return (
            s.mode == e['mode']
            and (e['option'] is None or s.option == e['option'])
            and all(p.same_temp(s.profiles[k], e['profiles'][k]) for k in p.PROFILES)
            and not s.open_window_state
            and not s.rollback
            and not s.rollback_at
        )
    if command.kind == 'program':
        return s.program.encode() == e['schedule']
    if command.kind == 'setting':
        return all(
            {'openWindowEnable': s.open_window_enabled, 'openWindowDuration': s.open_window_duration}[k] == v
            for k, v in e.items()
        )
    if command.kind == 'ventilation_on':
        return (
            s.mode == 'ventilation' and s.option == e['option'] and s.rollback == e['rollback'] and bool(s.rollback_at)
        )
    if command.kind == 'ventilation_off':
        return (
            s.mode == e['mode']
            and p.ventilation_return_matches(e, s.option, s.target)
            and all(p.same_temp(s.profiles[k], e['profiles'][k]) for k in p.PROFILES)
            and s.program.encode() == e['schedule']
            and not s.open_window_state
            and not s.rollback
            and not s.rollback_at
        )
    return False


class Controller:
    """HA-owned session/state runtime; no raw publish service or extra HTTP API."""

    SETTLE_SECONDS = 30.0

    def __init__(
        self,
        identity: p.DeviceIdentity,
        transport: LocalTransport,
        store: PendingStore,
        *,
        timeout: float = 8,
        stale_after: float = 120,
        telemetry_stale_after: float = 21600,
        ready_check: Callable[[], bool] = lambda: True,
        clock: Callable[[], float] = monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        auto_reconcile: bool = False,
    ):
        if timeout <= 0 or stale_after <= 0 or telemetry_stale_after <= 0:
            raise ValueError('invalid timing')
        self.identity, self.transport, self.store = identity, transport, store
        self.timeout, self.stale_after, self.clock, self.now = timeout, stale_after, clock, now
        self.telemetry_stale_after, self.ready_check = telemetry_stale_after, ready_check
        # Automatic mode: an unconfirmed write is never retried, but the next
        # command is accepted once a fresh coherent device state is available.
        self.auto_reconcile = auto_reconcile
        self.combi_fallback = None  # () -> startup combiSettings (HA layer)
        self.ventilation_offset: Callable[[datetime], int] | None = None
        self.session: str | None = None
        self.connected_at: int | None = None
        self.connected_clock = 0.0  # only meaningful while a session is open
        self.last_confirmed_at: int | None = None
        self.last_latency_ms: int | None = None
        self.last_problem: str | None = None
        self.problem_at: int | None = None
        self.disconnects: deque[float] = deque(maxlen=86400)
        self.live = LiveState(identity)
        self.sequence = 0
        self.last_seen: float | None = None
        self.last_control_seen: float | None = None
        self.last_temperature_seen: float | None = None
        self.last_humidity_seen: float | None = None
        self.loaded = False
        self.pending = True
        self._lock = asyncio.Lock()
        self._changed = asyncio.Event()
        self._confirmation: p.Confirmation | None = None
        self._wire_sent = False
        self._permit: Callable[[], Any] | None = None
        self._wire_base: p.Snapshot | None = None
        self._writing = False  # pending only because a command is being confirmed now
        # Settings the pending write may have changed and the device has not
        # reported since, and the session it was sent in. Empty when the marker
        # does not come from a command of ours (first pairing, older version).
        self._unreported: frozenset[str] = frozenset()
        self._unconfirmed_session: str | None = None
        # HA layer: durably stores these names together with the last reported
        # settings; raises OSError when that is not possible.
        self.save_unconfirmed: Callable[[frozenset[str]], Awaitable[None]] | None = None
        self._running_save: _ProgramSave | None = None
        self._waiting: list[_Request] = []  # service calls, in the order they were made
        self._serving_request = False

    async def initialize(self) -> None:
        if self.loaded:
            raise RuntimeError('already initialized')
        pending = await self.store.load_pending()
        if type(pending) is not bool:
            raise ValueError('invalid pending marker')
        self.pending, self.loaded = pending, True
        if not pending:
            self._unreported = frozenset()

    def restore_unconfirmed(self, fields: Collection[str]) -> None:
        """Before initialize(): what the write behind a stored marker may have changed."""
        self._unreported = frozenset(fields)

    def connected(self) -> str:
        """Called only by a transport after authenticating the peer."""
        self.connected_at, self.connected_clock = int(time()), self.clock()
        self.session = uuid4().hex
        self.live = LiveState(self.identity)
        self.sequence = 0
        self.last_seen = self.clock()
        self.last_control_seen = self.last_temperature_seen = self.last_humidity_seen = None
        self._changed.set()
        return self.session

    def disconnected(self, session: str) -> None:
        if self.session == session:
            self.disconnects.append(self.clock())
            self.last_problem, self.problem_at = 'disconnected', int(time())
            self.session = None
            self.last_seen = None
            self.last_control_seen = self.last_temperature_seen = self.last_humidity_seen = None
            self.live = LiveState(self.identity)
            self._changed.set()

    def health_summary(self):
        """Current runtime only. No device identifiers or raw exceptions."""
        now = self.clock()
        while self.disconnects and now - self.disconnects[0] >= 86400:
            self.disconnects.popleft()
        return dict(
            connected_at=self.connected_at,
            uptime=int(max(0, now - self.connected_clock)) if self.session else None,
            disconnects=len(self.disconnects),
            last_confirmed_at=self.last_confirmed_at,
            latency_ms=self.last_latency_ms,
            problem=self.last_problem,
            problem_at=self.problem_at,
        )

    def touch(self, session: str) -> None:
        """Authenticated transport heartbeat, not a source of control data."""
        if self.session == session:
            self.last_seen = self.clock()

    def receive(
        self, session: str, topic: str, action: str, data: Mapping[str, Any], *, retained: bool = False
    ) -> bool:
        if session != self.session or self.session is None or retained or not isinstance(data, Mapping):
            return False
        self.sequence += 1
        event = p.Telemetry(session, self.sequence, topic, action, data)
        if not self.live.ingest(event):
            return False
        self.touch(session)
        if action == 'telemetries':
            if self.identity.receiver_echo(data) and p.CONTROL_FIELDS <= data.keys():
                self.last_control_seen = self.clock()
            if data.get('node') == self.identity.node:
                for key, lo, hi in (('temperature', -30, 60), ('humidity', 0, 100)):
                    if key in data:
                        setattr(self, 'last_' + key + '_seen', self.clock() if p.number(data[key], lo, hi) else None)
                        if not p.number(data[key], lo, hi):
                            self.live.sensors.pop(key, None)
        self._note_report(action, data)
        if self._confirmation is not None:
            self._confirmation.observe(event)
        self._changed.set()
        return True

    def _note_report(self, action: str, data: Mapping[str, Any]) -> None:
        """Track what the device itself said about a write or a program save."""
        reported = p.reported_fields(self.identity, action, data)
        if self.pending and not self._writing and self._unreported:
            self._unreported -= reported | self._reported_by_target(reported)
        save, program = self._running_save, self.live.program
        if save is not None and 'schedule' in reported and program not in (None, save.before, save.after):
            self._running_save = replace(save, conflict=True)

    def _reported_by_target(self, reported: frozenset[str]) -> frozenset[str]:
        """The active target states the active profile's temperature, if both agree."""
        control, profiles = self.live.control, self.live.profiles
        option = control.get('option')
        if (
            'targetTemperature' not in reported
            or profiles is None
            or control.get('mode') not in p.TESTED_MODES
            or option not in p.PROFILES
            or not p.same_temp(control['targetTemperature'], profiles[option])
        ):
            return frozenset()
        return frozenset((p.TEMPERATURE_FIELDS[option],))

    def prepare_wire_send(self, session: str, topic: str, payload: bytes) -> None:
        """Transport gate: call synchronously immediately before socket write.

        Only the current pending typed command can be sent, exactly once. Clear
        any echoes collected while the transport awaited its send lock.
        """
        c = self._confirmation
        if (
            (self._permit is not None and not self._permit())
            or c is None
            or not self.pending
            or self._wire_sent
            or self.session != session
            or c.session != session
            or topic != self.identity.control_topic
            or payload != c.command.payload
            or _lockless(self.snapshot()) != _lockless(self._wire_base)
            or not self._combi_flags_current(c.command)
        ):
            raise UncertainWrite('outbound command or state no longer matches')
        self._confirmation = p.Confirmation(self.identity, c.command, session, self.sequence)
        self._wire_sent = True

    def _combi_flags_current(self, command: p.Command) -> bool:
        """A band write still carries the heating/cooling the device reports now."""
        if command.kind != 'combi':
            return True
        sent = command.updates()['combiSettings']
        live = self.live.combi or {}
        return (
            all(live.get(k) == sent[k] for k in ('heating', 'cooling') if type(live.get(k)) is bool)
            and type(live.get('heating')) is bool
        )

    def session_alive(self) -> bool:
        """Authenticated session with a recent packet or MQTT keepalive ping."""
        return (
            self.session is not None
            and self.ready_check()
            and self.last_seen is not None
            and self.clock() - self.last_seen <= self.stale_after
        )

    def snapshot(self) -> p.Snapshot | None:
        """Coherent control state for the current live session.

        The receiver sends its full control state when it connects and then
        reports only changes; the battery thermostat reports room readings
        sparsely (hours apart at night when the room is stable). Control state
        therefore stays valid while the authenticated session is alive, as
        proven by MQTT keepalive pings. A full control echo and one room
        reading must have been seen in this session. A disconnect or silent
        session clears everything; an impossible room reading only hides itself.
        """
        if not self.session_alive() or self.last_control_seen is None:
            return None
        return self.live.snapshot()

    def reading(self, key: str) -> float | None:
        """Room reading, only while the session is alive and the value is recent."""
        bounds = {'temperature': (-30, 60), 'humidity': (0, 100)}.get(key)
        if bounds is None or not self.session_alive():
            return None
        seen, value = getattr(self, 'last_' + key + '_seen'), self.live.sensors.get(key)
        if seen is None or self.clock() - seen > self.telemetry_stale_after or not p.number(value, *bounds):
            return None
        return value

    def _write_reported(self) -> bool:
        """The device has stated the current value of everything the pending write
        may have changed. The full state of a new session states all but the
        regulation band, which it does not have to contain."""
        return not self._unreported

    def _can_auto_clear(self) -> bool:
        return (
            self.loaded
            and self.pending
            and self.auto_reconcile
            and self.snapshot() is not None
            and self._write_reported()
        )

    async def _journal(self, fields: frozenset[str]) -> None:
        if self.save_unconfirmed is not None:
            await self.save_unconfirmed(fields)

    async def _clear_pending(self) -> None:
        # The settled settings first: without the marker the next startup
        # settings repeat what is stored, which must not be an older state.
        await self._journal(frozenset())
        await self.store.save_pending(False)
        self.pending = False
        self._unreported, self._unconfirmed_session = frozenset(), None

    async def _auto_clear(self) -> None:
        if self._can_auto_clear():
            await self._clear_pending()

    @property
    def settled(self) -> bool:
        """Only the journal still has to be cleared."""
        return self._can_auto_clear() and not self._writing

    async def settle(self) -> None:
        """Clear the durable marker as soon as the device has settled the write.

        Otherwise the next start would still treat the write as unconfirmed.
        """
        if not self._can_auto_clear():
            return
        try:
            # Never queue: a command ahead of this one settles the write itself.
            async with asyncio.timeout(0):
                await self._lock.acquire()
        except TimeoutError:
            return
        try:
            await self._auto_clear()
        except (OSError, ValueError):
            _LOGGER.error('Cosa Local: could not clear the pending marker')
        finally:
            self._lock.release()

    def startup_unknown(self, mode: str | None) -> frozenset[str]:
        """Settings whose stored value may be outdated because of the pending write.

        ``mode`` is the stored one: only in weekly mode the active profile
        follows a written program.
        """
        if not self.pending:
            return frozenset()
        if 'schedule' in self._unreported and mode == 'schedule':
            return self._unreported | {'option', 'targetTemperature'}
        return self._unreported

    def startup_repeated(self) -> None:
        """The complete stored settings were sent after an unconfirmed write.

        They replace whatever it changed, so nothing of it is unknown any more;
        the lock still waits for the device's full state.
        """
        self._unreported = frozenset()

    @property
    def needs_new_session(self) -> bool:
        """Only a new session can settle the write now. A session that began after
        the write gets time to report its full state before it is replaced too."""
        if not self.review_required or self.session is None:
            return False
        return self.session == self._unconfirmed_session or self.clock() - self.connected_clock > self.SETTLE_SECONDS

    @property
    def review_required(self) -> bool:
        """A pending marker needs user review unless automatic mode can clear it
        from what the device reported since. A command still waiting for its
        confirmation is not unconfirmed yet."""
        return self.pending and not self._writing and not self._can_auto_clear()

    @property
    def writable(self) -> bool:
        return self.loaded and not self.review_required

    def diagnostics(self) -> dict[str, bool]:
        """Deliberately excludes schedules, occupancy, IPs, IDs, tokens, temperatures."""
        return {
            'initialized': self.loaded,
            'connected': self.session is not None,
            'live_ready': self.snapshot() is not None,
            'pending_write': self.review_required,
        }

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
                await self._journal(frozenset())
                await self.store.save_pending(False)
                if self.session != session or self.snapshot() != before:
                    # Fail closed: memory stays pending even if restoring the disk marker fails.
                    try:
                        await self.store.save_pending(True)
                    except Exception:
                        _LOGGER.error('Cosa Local: could not restore the pending marker after a failed review')
                    raise Unavailable('state changed during review; review again')
                self.pending = False
                self._unreported, self._unconfirmed_session = frozenset(), None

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
        if operation == 'temperature' and set(parameters) == {'profile', 'value'}:
            return p.temperature_command(s, parameters['profile'], parameters['value'], self.now())
        if operation == 'program' and set(parameters) == {'schedule'}:
            return p.program_command(s, p.WeeklyProgram.decode(parameters['schedule']))
        if operation == 'window_detection' and set(parameters) == {'enabled'}:
            return p.detection_command(s, parameters['enabled'])
        if operation == 'window_duration' and set(parameters) == {'minutes'}:
            return p.duration_command(s, parameters['minutes'])
        if operation == 'ventilation_on' and not parameters:
            now = self.now()
            offset = self.ventilation_offset(now) if self.ventilation_offset else 0
            return p.ventilation_start(s, now, clock_offset=offset)
        if operation == 'ventilation_off' and not parameters:
            return p.ventilation_stop(s)
        if operation == 'pid_window' and set(parameters) == {'low', 'high'}:
            fallback = self.combi_fallback() if self.combi_fallback else None
            return p.pid_command(s, self.live.combi, parameters['low'], parameters['high'], fallback)
        raise ValueError('unsupported action or parameters')

    def control_revision(self) -> str | None:
        """Opaque revision binds a command to a confirmed session and state."""
        snap = self.snapshot()
        if snap is None or self.session is None:
            return None
        value = [
            self.session,
            snap.program.encode(),
            snap.mode,
            snap.option,
            dict(snap.profiles),
            snap.target,
            snap.open_window_enabled,
            snap.open_window_duration,
            snap.open_window_state,
            dict(snap.rollback or {}),
            snap.rollback_at,
            *self._band(),
        ]
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

    def program_revision(self) -> str | None:
        """Revision of the weekly program alone: other changes keep a draft valid."""
        snap = self.snapshot()
        return None if snap is None else hashlib.sha256(snap.program.encode().encode()).hexdigest()

    def _band(self) -> tuple[Any, Any]:
        combi = self.live.combi or {}
        return combi.get('pidWindowLow'), combi.get('pidWindowHigh')

    async def apply_program_draft(self, revision: str, rows: list[str]) -> dict[str, Any]:
        """Send a complete draft in one command, confirmed by the device's own program.

        ``revision`` is the program revision the draft was made from; the full
        control revision is accepted too, it includes the program. No mode
        switch and no retry.
        """
        if type(rows) is not list or len(rows) != 7:
            raise ValueError('expected seven draft rows')
        draft = p.WeeklyProgram(tuple(rows))
        if set(draft.encode().replace(',', '')) - set(p.CODE_PROFILES):
            raise ValueError('unsupported draft code')
        if not isinstance(revision, str) or len(revision) != 64:
            raise ValueError('invalid revision')
        async with self._lock:
            await self._auto_clear()
            snap = self.snapshot()
            if not self.loaded or self.pending or snap is None:
                raise Unavailable('program unavailable or a write is unconfirmed')
            if revision not in (self.program_revision(), self.control_revision()):
                raise StaleState('program changed; reload before editing')
            snap.require_normal()
            return await self._save_program_locked(snap.program, draft)

    async def _save_program_locked(self, before: p.WeeklyProgram, draft: p.WeeklyProgram) -> dict[str, Any]:
        requested = sum(a != b for a, b in zip(before.encode(), draft.encode()))
        if not requested:
            return {'result': 'already_set', 'confirmed': 0, 'requested': 0, 'pending': False, 'conflict': False}
        self._running_save = _ProgramSave(before, draft)
        try:
            await self._execute_locked('program', schedule=draft.encode())
            confirmed = True
        except UncertainWrite:
            confirmed = False
        finally:
            save, self._running_save = self._running_save, None
        if save.conflict:
            self._refuse_waiting()
        return {
            'result': 'confirmed' if confirmed else 'interrupted',
            'confirmed': requested if confirmed else 0,
            'requested': requested,
            'pending': self.pending,
            'conflict': save.conflict,
        }

    async def execute(self, operation: str, **parameters: Any) -> Result:
        async with self._lock:
            return await self._execute_locked(operation, **parameters)

    async def execute_if_revision(self, revision: str, operation: str, *, _permit=None, **parameters: Any) -> Result:
        """Reject stale panel requests inside the command serialization lock."""
        async with self._lock:
            return await self._execute_bound(revision, operation, _permit, parameters)

    async def execute_request(self, operation: str, **parameters: Any) -> Result:
        """A service call: carried out in the state it was made in.

        Calls made at the same time wait for each other and all run, in order
        and once each. Between the call and its turn only our own confirmed
        commands may have changed anything; any other change could give the
        call another meaning.
        """
        asked = self._new_request()
        if asked is not None:
            self._waiting.append(asked)
        try:
            async with self._lock:
                self._require_valid(asked, operation)
                self._serving_request = True
                try:
                    return await self._execute_bound(self.control_revision(), operation, None, parameters)
                finally:
                    self._serving_request = False
        finally:
            if asked is not None:
                self._waiting = [request for request in self._waiting if request is not asked]

    async def _execute_bound(self, revision, operation, permit, parameters) -> Result:
        if self.snapshot() is None:
            raise Unavailable('fresh coherent live state required')
        if not isinstance(revision, str) or len(revision) != 64 or self.control_revision() != revision:
            raise StaleState('stale control state; read before writing')
        await self._auto_clear()
        if self.control_revision() != revision or (permit is not None and not permit()):
            raise StaleState('control changed while waiting')
        if operation == 'pid_window':
            self._permit = lambda: self.control_revision() == revision and (permit is None or permit())
        else:
            self._permit = permit
        try:
            return await self._execute_locked(operation, **parameters)
        finally:
            self._permit = None

    def _new_request(self) -> _Request | None:
        snap = _lockless(self.snapshot())
        return None if snap is None else _Request(self.session, snap, self._band(), p.target_profile(snap))

    def _require_valid(self, asked: _Request | None, operation: str) -> None:
        now = self.snapshot()
        if asked is None or now is None:
            raise Unavailable('fresh coherent live state required')
        self._waiting.remove(asked)
        if not self._as_expected(asked) or (
            # A saved program can turn "Custom and manual" into a permanent change of
            # a profile, or point to another profile; so can the program of Home
            # Assistant. A scene that selects a preset first means the new profile.
            operation == 'manual_target'
            and not asked.only_service_calls
            and p.target_profile(now) != asked.target_profile
        ):
            raise StaleState('state changed while waiting')

    def _as_expected(self, request: _Request) -> bool:
        """Nobody but us has changed anything since the call was made."""
        now, expected = _lockless(self.snapshot()), request.snapshot
        if now is None or request.refused or (self.session, self._band()) != (request.session, request.band):
            return False
        if now == expected:
            return True
        # In weekly mode the active profile moves with the running slot, some
        # time after the thermostat confirmed the program.
        return (
            request.program_save is not None
            and expected.mode == 'schedule'
            and _option_follows_program(expected.option, now.option, request.program_save)
            and now == replace(expected, option=now.option, target=expected.profiles[now.option])
        )

    def _refuse_waiting(self) -> None:
        for request in self._waiting:
            request.refused = True

    def _check_waiting(self) -> None:
        """Before a command of ours: what others changed until now must not get
        mixed up with what the command changes."""
        now = _lockless(self.snapshot())
        for request in self._waiting:
            if self._as_expected(request):
                request.snapshot = now
            else:
                request.refused = True

    def _note_own_change(self, command: p.Command) -> None:
        """Our command is confirmed: the waiting calls expect what it changed."""
        now = _lockless(self.snapshot())
        changed: dict[str, Any] = {name: getattr(now, name) for name in _changed_fields(command)}
        for request in self._waiting:
            try:
                request.snapshot = replace(request.snapshot, **changed)
            except ValueError:  # it fits only together with a change of somebody else
                request.refused = True
            request.program_save = self._running_save if command.kind == 'program' else None
            request.only_service_calls = request.only_service_calls and self._serving_request
            if command.kind == 'combi':
                request.band = self._band()

    async def _target_locked(self, base: p.Snapshot, session: str, parameters: dict[str, Any]) -> Result:
        """A new target temperature; see protocol.target_profile."""
        if set(parameters) != {'value'} or not p.can_adjust_manual_target(base):
            raise ValueError('normal manual or weekly heating required')
        profile = p.target_profile(base)
        if profile is not None:
            return await self._execute_locked('temperature', profile=profile, value=parameters['value'])
        try:
            return await self._custom_target_locked(base, session, parameters['value'])
        except UncertainWrite:
            self._refuse_waiting()
            raise

    async def _custom_target_locked(self, base: p.Snapshot, session: str, value: Any) -> Result:
        """Set unused Custom, confirm it, then enter manual without changing the program."""
        update = p.temperature_command(base, 'custom', value, self.now())
        profiles = update.expectation()['profiles']
        target = profiles['custom']
        if p.same_temp(base.target, target):
            return Result('already_set')
        updated = await self._execute_locked('temperature', profile='custom', value=target)
        current = self.snapshot()
        expected = replace(
            base,
            profiles=profiles,
            target=target if base.option == 'custom' else base.target,
            child_lock=current.child_lock if current else None,
        )
        if self.session != session or current != expected:
            raise UncertainWrite('Custom saved but state changed; no automatic mode switch')
        if base.mode == 'manual' and base.option == 'custom':
            return updated
        try:
            await self._execute_locked('manual', profile='custom')
        except Unavailable:
            # Half of the request was sent, so this is not "nothing was sent".
            raise UncertainWrite('Custom saved but manual mode was not sent') from None
        current = self.snapshot()
        expected = replace(
            expected, mode='manual', option='custom', target=target, child_lock=current.child_lock if current else None
        )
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
            return await self._target_locked(base, session, parameters)
        command = self._build(base, operation, parameters)
        if matches(base, command, self.live.combi) and command.kind != 'ventilation_on':
            return Result('already_set')
        self._check_waiting()
        # Mark in memory before awaiting durable persistence. Any failure or
        # cancellation is fail-closed, including a failure before publish.
        self.pending = self._writing = True
        self._unreported, self._unconfirmed_session = p.written_fields(command, base), session
        self._wire_sent = False
        self._wire_base = base
        try:
            result = await self._send_and_confirm(command, base, session)
            await self._clear_pending()
            return result
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # No raw exception payload (may contain transport secrets).
            if not self._wire_sent:
                await self._forget_unsent()
                if isinstance(exc, UncertainWrite):
                    raise StaleState('state changed before send') from None
                raise Unavailable('command not sent') from None
            self.last_problem, self.problem_at = 'unconfirmed', int(time())
            if isinstance(exc, UncertainWrite):
                raise
            raise UncertainWrite('write not confirmed or journal failed; no retry') from None
        finally:
            if not self._wire_sent:
                self._unreported = frozenset()
            elif self.pending:
                self._refuse_waiting()  # nobody knows what became of this command
            self._writing = False
            self._confirmation = None
            self._wire_sent = False
            self._wire_base = None
            if command.kind == 'combi' and self.pending and self.live.combi:
                # Unconfirmed: the device may run either band. Forget it so a
                # set-back is sent instead of answering already_set.
                self.live.combi.pop('pidWindowLow', None)
                self.live.combi.pop('pidWindowHigh', None)

    async def _send_and_confirm(self, command: p.Command, base: p.Snapshot, session: str) -> Result:
        # What the write may change is on disk before it can be sent.
        await self._journal(self._unreported)
        await self.store.save_pending(True)
        if (
            (self._permit is not None and not self._permit())
            or session != self.session
            or _lockless(self.snapshot()) != _lockless(base)
            or not self._combi_flags_current(command)
        ):
            raise UncertainWrite('state changed before send; review current state')
        self._confirmation = p.Confirmation(self.identity, command, session, self.sequence)
        self._changed.clear()
        async with asyncio.timeout(self.timeout):
            sent = self.clock()
            await self.transport.publish(session, self.identity.control_topic, command.payload)
            self._wire_sent = True
            while not self._confirmed(command, session):
                await self._changed.wait()
                self._changed.clear()
        self._unreported = frozenset()  # confirmed: only the journal is left to clear
        self._note_own_change(command)
        self.last_latency_ms = round((self.clock() - sent) * 1000)
        self.last_confirmed_at = int(time())
        if command.kind == 'ventilation_on':
            self.live.ventilation_estimate = command.expectation()['ha_end']
        return Result('confirmed', self._confirmation.timer_delta_seconds if command.kind == 'ventilation_on' else None)

    def _confirmed(self, command: p.Command, session: str) -> bool:
        if self.session != session:
            raise UncertainWrite('connection changed; no retry')
        current = self.snapshot()
        if self._confirmation is None or not self._confirmation.complete or current is None:
            return False
        # The device confirmed our program and then somebody edited it there:
        # the save is done, the conflict is reported with its result.
        edited = command.kind == 'program' and self._running_save is not None and self._running_save.conflict
        return edited or matches(current, command, self.live.combi)

    async def _forget_unsent(self) -> None:
        """Nothing left this machine: there is nothing to confirm."""
        try:
            await self._clear_pending()
        except OSError:
            _LOGGER.error('Cosa Local: could not clear the pending marker')
