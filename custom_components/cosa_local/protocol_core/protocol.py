"""Protocol builders and fresh-telemetry confirmation for the tested heating device.

No network I/O, credentials, cloud client, or optimistic state mutation.
The future gateway must supply authenticated, session-scoped telemetry, a
coherent live snapshot and durable pending-write handling.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
import re
from types import MappingProxyType
from typing import Any, Mapping

PROFILES = ('home', 'sleep', 'away', 'custom')
PROFILE_CODES = MappingProxyType(dict(zip(PROFILES, '2345')))
CODE_PROFILES = MappingProxyType({v: k for k, v in PROFILE_CODES.items()})
DURATIONS = (15, 30, 45, 60, 75, 90)
# Vendor app limits for Cosa v5 (temperatureSetMin/Max/Interval in app 5.112.0).
MIN_TEMP = 5.0
MAX_TEMP = 32.0
TEMP_STEP = 0.1
DEFAULT_DURATION = 15
TESTED_MODES = ('manual', 'schedule')
ROLLBACK_MODES = (*TESTED_MODES, 'station', 'auto')  # what the thermostat itself goes back to after ventilation
READ_MODES = (*ROLLBACK_MODES, 'ventilation')
CONTROL_FIELDS = frozenset(('mode', 'option', 'operationMode', 'targetTemperature'))
TEMPERATURE_FIELDS = MappingProxyType({k: k + 'Temperature' for k in PROFILES})
BAND_FIELDS = ('pidWindowLow', 'pidWindowHigh')
WINDOW_FIELDS = ('openWindowEnable', 'openWindowDuration', 'openWindowState')
ROLLBACK_FIELDS = ('rollback', 'rollbackAt')
# Everything a command can change, named as in the startup ``config``.
SETTING_FIELDS = frozenset(
    (*CONTROL_FIELDS, *TEMPERATURE_FIELDS.values(), *BAND_FIELDS, *WINDOW_FIELDS, *ROLLBACK_FIELDS, 'schedule')
)


def number(v: Any, lo: float, hi: float) -> bool:
    return type(v) in (int, float) and lo <= v <= hi and math.isfinite(v)


def same_temp(a: Any, b: Any) -> bool:
    return number(a, -30, 60) and number(b, -30, 60) and abs(a - b) < 0.005


def timestamp(now: datetime) -> str:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('timezone-aware timestamp required')
    return now.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise ValueError('invalid timestamp')
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if result.tzinfo is None or result.utcoffset() is None:
            raise ValueError('timezone-aware timestamp required')
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ValueError('invalid timestamp') from None


@dataclass(frozen=True, repr=False)
class DeviceIdentity:
    endpoint: str
    receiver: str
    node: str

    def __post_init__(self) -> None:
        if not all(
            isinstance(v, str) and re.fullmatch(r'[a-f0-9]{24}', v) for v in (self.endpoint, self.receiver, self.node)
        ):
            raise ValueError('invalid 24-character device identity')

    @property
    def control_topic(self) -> str:
        return '/endpoint/' + self.endpoint

    @property
    def telemetry_topic(self) -> str:
        return '/telemetry/' + self.endpoint

    def receiver_echo(self, data: Mapping[str, Any]) -> bool:
        return (
            data.get('endpoint') == self.endpoint
            and 'node' not in data
            and data.get('device', self.receiver) == self.receiver
            and data.get('currentMaster', self.receiver) == self.receiver
        )

    def node_or_receiver(self, data: Mapping[str, Any]) -> bool:
        return (
            data.get('endpoint') == self.endpoint
            and data.get('node', self.node) == self.node
            and data.get('device', self.receiver) in (self.receiver, self.node)
            and data.get('currentMaster', self.receiver) == self.receiver
        )


@dataclass(frozen=True, repr=False)
class WeeklyProgram:
    """Seven rows, each 96 consecutive 15-minute slots. Monday=0 is provisional."""

    rows: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            type(self.rows) is not tuple
            or len(self.rows) != 7
            or not all(isinstance(row, str) and re.fullmatch(r'[0-9]{96}', row) for row in self.rows)
        ):
            raise ValueError('expected seven 96-digit rows')

    @classmethod
    def decode(cls, value: Any) -> WeeklyProgram:
        if not isinstance(value, str):
            raise ValueError('program must be a string')
        return cls(tuple(value.split(',')))

    def encode(self) -> str:
        return ','.join(self.rows)

    def profile_at(self, day: int, slot: int) -> str | None:
        self._index(day, slot)
        return CODE_PROFILES.get(self.rows[day][slot])

    def next_change(self, day: int, slot: int) -> tuple[int, int, str] | None:
        """(day, slot, profile) of the first change after this slot, within a week."""
        self._index(day, slot)
        codes = ''.join(self.rows)
        now = day * 96 + slot
        for offset in range(1, len(codes)):
            later = (now + offset) % len(codes)
            if codes[later] != codes[now]:
                profile = CODE_PROFILES.get(codes[later])
                return None if profile is None else (*divmod(later, 96), profile)
        return None

    @staticmethod
    def _index(day: int, slot: int) -> None:
        if type(day) is not int or type(slot) is not int or not 0 <= day < 7 or not 0 <= slot < 96:
            raise ValueError('invalid day or 15-minute slot')

    def edit_slot(self, day: int, slot: int, profile: str) -> WeeklyProgram:
        self._index(day, slot)
        if not isinstance(profile, str) or profile not in PROFILE_CODES:
            raise ValueError('unsupported profile')
        if set(self.encode().replace(',', '')) - set(CODE_PROFILES):
            raise ValueError('unknown schedule code: retain original without writing')
        rows = list(self.rows)
        rows[day] = rows[day][:slot] + PROFILE_CODES[profile] + rows[day][slot + 1 :]
        return WeeklyProgram(tuple(rows))


@dataclass(frozen=True, repr=False)
class Snapshot:
    """A gateway-supplied confirmed snapshot, never constructed from partial mode deltas."""

    mode: str
    option: str
    operation_mode: str
    target: float
    profiles: Mapping[str, float]
    program: WeeklyProgram
    open_window_enabled: bool
    open_window_duration: int
    open_window_state: bool
    child_lock: bool | None
    rollback: Mapping[str, str] | None = None
    rollback_at: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in READ_MODES or self.option not in PROFILES or self.operation_mode != 'heating':
            raise ValueError('untested operating state')
        if set(self.profiles) != set(PROFILES) or not all(
            number(x, MIN_TEMP, MAX_TEMP) for x in self.profiles.values()
        ):
            raise ValueError('profile outside device 5-32 C range')
        # In manual/schedule the active target is the active profile value.
        # ``station``/``auto`` (seen after power-on) report their own target.
        if self.mode in TESTED_MODES and not same_temp(self.target, self.profiles[self.option]):
            raise ValueError('inconsistent active target')
        if not number(self.target, MIN_TEMP, MAX_TEMP):
            raise ValueError('target outside device 5-32 C range')
        if (
            type(self.open_window_enabled) is not bool
            or type(self.open_window_state) is not bool
            or self.child_lock is not None
            and type(self.child_lock) is not bool
        ):
            raise ValueError('invalid boolean telemetry')
        if type(self.open_window_duration) is not int or self.open_window_duration not in DURATIONS:
            raise ValueError('invalid ventilation duration')
        object.__setattr__(self, 'profiles', MappingProxyType(dict(self.profiles)))
        if self.rollback is not None:
            object.__setattr__(self, 'rollback', MappingProxyType(dict(self.rollback)))

    def require_normal(self) -> None:
        if self.mode not in TESTED_MODES or self.open_window_state or self.rollback or self.rollback_at:
            raise ValueError('normal manual/schedule state required')


@dataclass(frozen=True, repr=False)
class Command:
    """Only the explicit builders below should construct these objects."""

    kind: str
    payload: bytes
    expected: bytes

    def updates(self) -> dict[str, Any]:
        return json.loads(self.payload)['updates']

    def expectation(self) -> dict[str, Any]:
        return json.loads(self.expected)


def _command(kind: str, updates: dict[str, Any], expected: dict[str, Any]) -> Command:
    def encode(x: Any) -> bytes:
        return json.dumps(x, separators=(',', ':'), allow_nan=False).encode('utf-8')

    return Command(kind, encode({'action': 'updates', 'updates': updates}), encode(expected))


def mode_command(s: Snapshot, mode: str, option: str | None = None) -> Command:
    # Leaving a non-tested mode (e.g. ``station`` after Wi-Fi setup) for a
    # tested one is allowed; ventilation, open window and rollback still block.
    if s.mode in ('station', 'auto'):
        if s.open_window_state or s.rollback or s.rollback_at:
            raise ValueError('normal manual/schedule state required')
    else:
        s.require_normal()
    if (
        mode not in TESTED_MODES
        or (mode == 'manual' and option not in PROFILES)
        or (mode == 'schedule' and option is not None)
    ):
        raise ValueError('only tested manual/profile and schedule writes supported')
    u = {
        'mode': mode,
        'previousOption': s.option,
        'previousMode': s.mode,
        'previousOperationMode': 'heating',
        'rollback': None,
        'rollbackAt': None,
    }
    if mode == 'manual':
        u['option'] = option
    return _command('mode', u, {'mode': mode, 'option': option, 'profiles': dict(s.profiles)})


def can_adjust_manual_target(s: Snapshot) -> bool:
    """The target temperature can be changed: normal heating and a known program."""
    return (
        s.mode in TESTED_MODES
        and not (s.open_window_state or s.rollback or s.rollback_at)
        and set(''.join(s.program.rows)) <= set(CODE_PROFILES)
    )


def target_profile(s: Snapshot) -> str | None:
    """The profile whose temperature a new target changes permanently.

    ``None`` while the weekly program does not use Custom: Custom then takes
    the new target and the device switches to manual. Otherwise a changed
    Custom would also change the program, so the active profile is changed.
    """
    custom_in_use = PROFILE_CODES['custom'] in ''.join(s.program.rows) or (
        s.mode == 'schedule' and s.option == 'custom'
    )
    return s.option if custom_in_use else None


def temperature_command(s: Snapshot, profile: str, value: float, now: datetime) -> Command:
    s.require_normal()
    if profile not in PROFILES or not number(value, MIN_TEMP, MAX_TEMP):
        raise ValueError('one profile, 5-32 C')
    value = round(round(value / TEMP_STEP) * TEMP_STEP, 1)
    p = dict(s.profiles)
    p[profile] = value
    u: dict[str, Any] = {k + 'Temperature': p[k] for k in PROFILES}
    u['updatedAt'] = timestamp(now)
    return _command('profiles', u, {'mode': s.mode, 'option': s.option, 'profiles': p})


def program_command(s: Snapshot, program: WeeklyProgram) -> Command:
    """The device always receives the complete 7x96 program string.

    Editing is independent of the active manual/schedule mode; the payload is
    the same one the vendor app sends (``schedule`` + ``schedulePresetType`` 4).
    """
    s.require_normal()
    if set(s.program.encode().replace(',', '') + program.encode().replace(',', '')) - set(CODE_PROFILES):
        raise ValueError('unsupported program code')
    if program == s.program:
        raise ValueError('program unchanged')
    return _command(
        'program',
        {'schedule': program.encode(), 'schedulePresetType': 4},
        {'schedule': program.encode(), 'schedulePresetType': 4},
    )


def detection_command(s: Snapshot, enabled: bool) -> Command:
    s.require_normal()
    if type(enabled) is not bool:
        raise ValueError('boolean required')
    return _command('setting', {'openWindowEnable': enabled}, {'openWindowEnable': enabled})


def duration_command(s: Snapshot, minutes: int = DEFAULT_DURATION) -> Command:
    s.require_normal()
    if type(minutes) is not int or minutes not in DURATIONS:
        raise ValueError('duration must be 15/30/45/60/75/90 minutes')
    return _command('setting', {'openWindowDuration': minutes}, {'openWindowDuration': minutes})


PID_MIN, PID_MAX = 0.1, 1.0  # K; the device reported 0.2-0.3 (trial range)


def pid_value(v: Any) -> bool:
    return number(v, PID_MIN, PID_MAX) and abs(round(v * 10) - v * 10) < 1e-6


def pid_command(
    s: Snapshot, combi: Mapping[str, Any] | None, low: float, high: float, fallback: Mapping[str, Any] | None = None
) -> Command:
    """Thermostat on/off band (combiSettings.pidWindowLow/High), 0.1 K steps.

    The whole combiSettings object is sent, so a device that replaces the
    object cannot lose heating/cooling: each flag as the device reported it in
    this session, else as the startup config gave it (``fallback``; the device
    does not report ``cooling`` in telemetry). Confirmed only by the device's
    own echo of the band and of the flags it reports.
    """
    s.require_normal()
    if not isinstance(combi, Mapping) or type(combi.get('heating')) is not bool:
        raise ValueError('current combiSettings not reported in this session')
    fallback = fallback if isinstance(fallback, Mapping) else {}
    flags = {k: combi[k] if type(combi.get(k)) is bool else fallback.get(k) for k in ('heating', 'cooling')}
    if any(type(v) is not bool for v in flags.values()):
        raise ValueError('heating/cooling unknown')
    if not (pid_value(low) and pid_value(high)):
        raise ValueError('band 0.1-1.0 K in 0.1 K steps')
    low, high = float(round(low, 1)), float(round(high, 1))
    settings = {**flags, 'pidWindowLow': low, 'pidWindowHigh': high}
    expected = {k: v for k, v in settings.items() if k not in flags or type(combi.get(k)) is bool}
    return _command('combi', {'combiSettings': settings}, expected)


def combi_matches(combi: Mapping[str, Any] | None, expected: Mapping[str, Any]) -> bool:
    if not isinstance(combi, Mapping):
        return False
    return all(
        (type(combi.get(k)) is bool and combi[k] == v) if type(v) is bool else same_temp(combi.get(k), v)
        for k, v in expected.items()
    )


def can_start_ventilation(s: Snapshot) -> bool:
    return s.mode in TESTED_MODES and s.open_window_enabled and not (s.open_window_state or s.rollback or s.rollback_at)


def ventilation_start(s: Snapshot, now: datetime, *, clock_offset: int = 0) -> Command:
    if not can_start_ventilation(s):
        raise ValueError('ventilation requires normal manual or weekly mode and enabled detection')
    # Only the 15-minute activation was tested on hardware. Other allowed
    # durations use the same timestamp schema and are still provisional.
    rollback = {'mode': s.mode, 'option': s.option}
    # A fast receiver reaches an absolute deadline early. Keep the HA estimate
    # separate from the wire time and from the receiver's rounded echo.
    end = now + timedelta(minutes=s.open_window_duration)
    u = {
        'mode': 'ventilation',
        'option': s.option,
        'previousMode': s.mode,
        'previousOption': s.option,
        'previousOperationMode': 'heating',
        'rollback': rollback,
        'rollbackAt': timestamp(end + timedelta(seconds=clock_offset)),
    }
    return _command(
        'ventilation_on',
        u,
        {
            'mode': 'ventilation',
            'option': s.option,
            'rollback': rollback,
            'requested_rollbackAt': u['rollbackAt'],
            'ha_end': timestamp(end),
        },
    )


def can_stop_ventilation(s: Snapshot) -> bool:
    return (
        s.mode == 'ventilation'
        and s.rollback is not None
        and s.rollback.get('mode') in TESTED_MODES
        and s.rollback.get('option') in PROFILES
    )


def ventilation_stop(s: Snapshot) -> Command:
    if s.rollback is None or not can_stop_ventilation(s):
        raise ValueError('confirmed ventilation return state required')
    mode, option = s.rollback['mode'], s.rollback['option']
    u = {
        'mode': mode,
        'previousMode': 'ventilation',
        'previousOption': s.option,
        'previousOperationMode': 'heating',
        'rollback': None,
        'rollbackAt': None,
    }
    # The device selects the current slot on return to schedule, which can
    # differ from the slot saved when ventilation began.
    if mode == 'manual':
        u['option'] = option
    return _command(
        'ventilation_off',
        u,
        {
            'mode': mode,
            'option': option if mode == 'manual' else None,
            'profiles': dict(s.profiles),
            'schedule': s.program.encode(),
        },
    )


def ventilation_return_matches(expected: Mapping[str, Any], option: Any, target: Any) -> bool:
    return (
        isinstance(option, str)
        and option in PROFILES
        and (expected['option'] is None or option == expected['option'])
        and same_temp(target, expected['profiles'][option])
    )


@dataclass(frozen=True, repr=False)
class Telemetry:
    session: str
    sequence: int
    topic: str
    action: str
    data: Mapping[str, Any]


def written_fields(command: Command, base: Snapshot) -> frozenset[str]:
    """SETTING_FIELDS that a command sent in state ``base`` may have changed."""
    expected, kind = command.expectation(), command.kind
    if kind == 'program':
        return frozenset(('schedule',))
    if kind == 'setting':
        return frozenset(expected)
    if kind == 'combi':
        return frozenset(BAND_FIELDS)
    if kind == 'mode':
        return CONTROL_FIELDS
    if kind in ('ventilation_on', 'ventilation_off'):
        return CONTROL_FIELDS | set(ROLLBACK_FIELDS)
    if kind == 'profiles':
        changed = [k for k in PROFILES if not same_temp(expected['profiles'][k], base.profiles[k])]
        target = ('targetTemperature',) if base.option in changed else ()
        return frozenset((*(TEMPERATURE_FIELDS[k] for k in changed), *target))
    return SETTING_FIELDS


def reported_fields(identity: DeviceIdentity, action: str, data: Mapping[str, Any]) -> frozenset[str]:
    """SETTING_FIELDS whose current value this device message states."""
    if action == 'deviceSetTemp':
        temperatures = data.get('targetTemperatures')
        if isinstance(temperatures, Mapping) and all(number(temperatures.get(k), MIN_TEMP, MAX_TEMP) for k in PROFILES):
            return frozenset(TEMPERATURE_FIELDS.values())
        return frozenset()
    if action != 'telemetries' or not identity.receiver_echo(data):
        return frozenset()
    fields = {k for k in (*WINDOW_FIELDS, *ROLLBACK_FIELDS, 'schedule') if k in data}
    if CONTROL_FIELDS <= data.keys():  # a partial control report is not a coherent state
        fields |= CONTROL_FIELDS
    if isinstance(data.get('combiSettings'), Mapping):
        fields |= {k for k in BAND_FIELDS if k in data['combiSettings']}
    return frozenset(fields)


def sensor_projection(identity: DeviceIdentity, event: Telemetry) -> dict[str, Any]:
    """childLock is read-only: the receiver ignores it as a write; it is set on the thermostat (menu P04)."""
    if (
        event.topic != identity.telemetry_topic
        or event.action != 'telemetries'
        or not identity.node_or_receiver(event.data)
    ):
        return {}
    d = event.data
    out: dict[str, Any] = {}
    for key, lo, hi in (('temperature', -30, 60), ('humidity', 0, 100), ('rssi', -150, 0)):
        if number(d.get(key), lo, hi):
            out[key] = d[key]
    for key in ('childLock', 'openWindowState'):
        if type(d.get(key)) is bool:
            out[key] = d[key]
    # Store only bounded known enum values; do not expose arbitrary strings
    # supplied by a peer as HA sensor state/attributes.
    enums = {
        'powerSource': ('battery', 'adapter', 'plugged', 'unplugged', 'mains', 'charging', 'discharging'),
        'combiState': ('on', 'off'),
        'pairState': ('connected', 'disconnected', 'paired', 'unpaired', 'pairing'),
        'failState': ('true', 'false'),
    }
    for key, allowed in enums.items():
        if isinstance(d.get(key), str) and d[key] in allowed:
            out[key] = d[key]
    # Battery percentage/voltage were not observed; absent, not invented.
    return out


class Confirmation:
    """Tracks fresh echo evidence; final coherent readback is still required.

    A gateway must persist a pending marker before send, serialize commands,
    enforce timeouts, and never retry uncertain writes automatically.
    """

    def __init__(self, identity: DeviceIdentity, command: Command, session: str, after: int):
        self.identity = identity
        self.command = command
        self.session = session
        self.after = after
        self.control_echo = False
        self.profile_echo = False
        self.observed_rollback_at: str | None = None

    def observe(self, e: Telemetry) -> bool:
        if e.session != self.session or e.sequence <= self.after or e.topic != self.identity.telemetry_topic:
            return self.complete
        x, d, kind = self.command.expectation(), e.data, self.command.kind
        if e.action == 'deviceSetTemp' and kind in ('mode', 'profiles'):
            # deviceSetTemp is endpoint-topic-scoped in observed protocol.
            if 'endpoint' in d and d['endpoint'] != self.identity.endpoint:
                return self.complete
            p = d.get('targetTemperatures')
            if isinstance(p, Mapping):
                self.profile_echo |= all(same_temp(p.get(k), x['profiles'][k]) for k in PROFILES)
            return self.complete
        if e.action != 'telemetries' or not self.identity.receiver_echo(d):
            return self.complete
        if kind in ('mode', 'profiles'):
            opt = d.get('option')
            self.control_echo |= (
                CONTROL_FIELDS <= d.keys()
                and d.get('mode') == x['mode']
                and d.get('operationMode') == 'heating'
                and opt in PROFILES
                and (x['option'] is None or opt == x['option'])
                and same_temp(d.get('targetTemperature'), x['profiles'][opt])
            )
        elif kind == 'combi':
            self.control_echo |= combi_matches(d.get('combiSettings'), x)
        elif kind in ('program', 'setting'):
            self.control_echo |= all(k in d and type(d[k]) is type(v) and d[k] == v for k, v in x.items())
        elif kind == 'ventilation_on':
            if d.get('mode') == x['mode'] and d.get('option') == x['option'] and d.get('rollback') == x['rollback']:
                try:
                    parse_timestamp(d.get('rollbackAt'))
                except (ValueError, TypeError):
                    pass
                else:
                    self.observed_rollback_at = d['rollbackAt']
                    self.control_echo = True
        elif kind == 'ventilation_off':
            self.control_echo |= (
                d.get('mode') == x['mode']
                and ventilation_return_matches(x, d.get('option'), d.get('targetTemperature'))
                and d.get('operationMode') == 'heating'
                and d.get('openWindowState') is False
                and 'rollback' in d
                and d['rollback'] in ({}, None)
                and 'rollbackAt' in d
                and d['rollbackAt'] in ('', None)
            )
        return self.complete

    @property
    def complete(self) -> bool:
        return self.control_echo and (self.profile_echo if self.command.kind in ('mode', 'profiles') else True)

    @property
    def timer_delta_seconds(self) -> float | None:
        if self.observed_rollback_at is None:
            return None
        return (
            parse_timestamp(self.observed_rollback_at)
            - parse_timestamp(self.command.expectation()['requested_rollbackAt'])
        ).total_seconds()
