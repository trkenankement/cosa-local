"""Synthetic Cosa thermostat for end-to-end tests.

It dials the integration's own listener over TLS/MQTT, exactly as the real
device does (docs/protokol.md), and never talks to anything else. The network
part runs in its own thread, so a test can call every method directly while
Home Assistant and the browser keep working.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import secrets
import ssl
import threading
import time
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.cosa_local.protocol_core import mqtt_wire as wire

PORT = 8883
PROFILE_CODES = {'home': '2', 'sleep': '3', 'away': '4', 'custom': '5'}
CODE_PROFILES = {code: profile for profile, code in PROFILE_CODES.items()}
MODES = ('manual', 'schedule', 'station', 'auto', 'ventilation')
SLOTS_PER_DAY = 96

# Office hours: sleep 00-07, home 07-09, away 09-18, home 18-23, sleep 23-24.
WEEKDAY = '3' * 28 + '2' * 8 + '4' * 36 + '2' * 20 + '3' * 4
WEEKEND = '3' * 32 + '2' * 60 + '3' * 4
DEFAULT_PROGRAM = [WEEKDAY] * 5 + [WEEKEND] * 2


@dataclass(frozen=True)
class Identity:
    """The three 24-digit ids the integration generated for this device."""

    endpoint: str
    receiver: str
    node: str


@dataclass(frozen=True)
class Command:
    """One ``updates`` message received from Home Assistant."""

    at: float  # time.time()
    updates: dict[str, Any]


@dataclass
class Thermostat:
    """The settings and readings of the device, without any network."""

    mode: str = 'schedule'
    option: str = 'home'
    profiles: dict[str, float] = field(
        default_factory=lambda: {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}
    )
    program: list[str] = field(default_factory=lambda: list(DEFAULT_PROGRAM))
    window_enabled: bool = True
    window_duration: int = 15
    window_open: bool = False
    rollback: dict[str, str] = field(default_factory=dict)
    rollback_at: str = ''
    child_lock: bool = False
    pid_low: float = 0.2
    pid_high: float = 0.3
    heating: bool = False
    room: float = 20.6
    humidity: float = 48.0
    time_zone: str = 'Europe/Istanbul'

    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.time_zone))

    def follow_program(self) -> None:
        """In weekly mode the active profile is the one of the current slot."""
        if self.mode == 'schedule':
            now = self.now()
            slot = now.hour * 4 + now.minute // 15
            self.option = CODE_PROFILES[self.program[now.weekday()][slot]]

    # Telemetry field groups. The device reports only the groups that changed.

    def control_fields(self) -> dict[str, Any]:
        self.follow_program()
        return {
            'mode': self.mode,
            'option': self.option,
            'operationMode': 'heating',
            'targetTemperature': self.profiles[self.option],
            'openWindowState': self.window_open,
            'rollback': self.rollback,
            'rollbackAt': self.rollback_at,
        }

    def window_fields(self) -> dict[str, Any]:
        return {'openWindowEnable': self.window_enabled, 'openWindowDuration': self.window_duration}

    def program_fields(self) -> dict[str, Any]:
        return {'schedule': ','.join(self.program), 'schedulePresetType': 4}

    def combi_fields(self) -> dict[str, Any]:
        return {'combiSettings': {'heating': True, 'pidWindowLow': self.pid_low, 'pidWindowHigh': self.pid_high}}

    def heating_fields(self) -> dict[str, Any]:
        return {'combiState': 'on' if self.heating else 'off'}

    def health_fields(self) -> dict[str, Any]:
        return {'pairState': 'connected', 'failState': 'false', 'rssi': -58, **self.heating_fields()}

    def full(self) -> dict[str, Any]:
        """Everything, as sent once after each connection."""
        return {
            **self.control_fields(),
            **self.window_fields(),
            **self.program_fields(),
            **self.combi_fields(),
            **self.health_fields(),
        }

    def apply(self, updates: dict[str, Any]) -> dict[str, Any]:
        """Take over a command; return the fields the device reports back."""
        report: dict[str, Any] = {}
        if 'mode' in updates:
            self._apply_mode(updates)
        for profile in self.profiles:
            self.profiles[profile] = updates.get(profile + 'Temperature', self.profiles[profile])
        if 'schedule' in updates:
            self.program = updates['schedule'].split(',')
            report |= self.program_fields()
        if 'openWindowEnable' in updates or 'openWindowDuration' in updates:
            self.window_enabled = updates.get('openWindowEnable', self.window_enabled)
            self.window_duration = updates.get('openWindowDuration', self.window_duration)
            report |= self.window_fields()
        if 'combiSettings' in updates:
            self.pid_low = updates['combiSettings'].get('pidWindowLow', self.pid_low)
            self.pid_high = updates['combiSettings'].get('pidWindowHigh', self.pid_high)
            report |= self.combi_fields()
        if 'mode' in updates or 'schedule' in updates or sets_profiles(updates):
            report |= self.control_fields()
        return report

    def _apply_mode(self, updates: dict[str, Any]) -> None:
        self.mode = updates['mode']
        self.option = updates.get('option', self.option)
        self.rollback = updates.get('rollback') or {}
        self.rollback_at = updates.get('rollbackAt') or ''
        if self.mode != 'ventilation':
            self.window_open = False

    def start_ventilation(self, *, window_open: bool) -> None:
        """Ventilation started by the thermostat itself (button or open window)."""
        if self.mode != 'ventilation':
            self.follow_program()
            self.rollback = {'mode': self.mode, 'option': self.option}
            end = datetime.now(timezone.utc) + timedelta(minutes=self.window_duration)
            self.rollback_at = end.isoformat(timespec='milliseconds').replace('+00:00', 'Z')
            self.mode = 'ventilation'
        self.window_open = window_open

    def end_ventilation(self) -> None:
        """Return to the mode that was active before the ventilation."""
        if self.mode == 'ventilation' and self.rollback:
            self.mode, self.option = self.rollback['mode'], self.rollback['option']
        self.rollback, self.rollback_at, self.window_open = {}, '', False

    def ventilation_elapsed(self) -> bool:
        if not self.rollback_at:
            return False
        return datetime.fromisoformat(self.rollback_at.replace('Z', '+00:00')) <= datetime.now(timezone.utc)


def sets_profiles(updates: dict[str, Any]) -> bool:
    return any(profile + 'Temperature' in updates for profile in PROFILE_CODES)


class SyntheticDevice:
    """A connected thermostat whose faults and outside changes a test controls.

    Faults, may be changed at any time:

    * ``reply_delay``: seconds between a command and its confirmation.
    * ``drop_commands``: a command is lost; the device neither applies nor answers it.
    * ``drop_replies``: a command is applied but its confirmation is lost.
    * ``on_command``: optional callable; it gets the ``updates`` of each command,
      and returning ``False`` drops that one command.

    Kinds of device, to be set before it connects. How the real one behaves is
    not known in every detail, so the integration must cope with all of them:

    * ``reports_first``: publishes its state right after subscribing; otherwise
      it sends nothing at all before the server's ``config``.
    * ``temperatures_on_request``: ``deviceSetTemp`` comes only as the answer to
      all four temperatures in a ``config``, or to a command.
    * ``obeys_config``: takes over the settings in ``config``.
    """

    PING_SECONDS = 20
    ROOM_SECONDS = 15

    def __init__(
        self, host: str, source_ip: str, identity: Identity, thermostat: Thermostat | None = None, *, port: int = PORT
    ):
        self.host, self.source_ip, self.identity, self.port = host, source_ip, identity, port
        self.thermostat = thermostat or Thermostat()
        self.password = secrets.token_hex(16).encode()  # synthetic, new for every device
        self.reply_delay = 0.3
        self.drop_commands = False
        self.drop_replies = False
        self.on_command: Callable[[dict[str, Any]], bool | None] | None = None
        self.serial = 'SYNTH0001'
        self.reports_first = False
        self.temperatures_on_request = False
        self.obeys_config = False
        self.retry_seconds = 1.0
        self.clock_offset = 26.0  # device clock minus real time, reported on connect
        self.clock_source = 'boot'  # 'na': the device has no clock
        self.simulate_heating = True  # False: only set_heating() switches the boiler
        self.commands: list[Command] = []
        self.received: list[dict[str, Any]] = []  # other server messages (config, nodeSetup, ...)
        self.log: list[str] = []  # connection problems, for a failing test
        self.sessions = 0
        self._ready = threading.Event()
        self._changed = threading.Condition()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._tasks: set[asyncio.Task] = set()

    # ---- life cycle -------------------------------------------------------

    def start(self) -> None:
        """Power on: connect and stay connected until stop()."""
        if self._thread is not None:
            raise RuntimeError('device already started')
        started = threading.Event()
        self._thread = threading.Thread(
            target=lambda: asyncio.run(self._main(started)), name='synthetic-cosa', daemon=True
        )
        self._thread.start()
        started.wait(5)

    def stop(self) -> None:
        if self._thread is None:
            return
        self._loop.call_soon_threadsafe(self._stop.set)
        self._thread.join(10)
        self._thread = None

    def disconnect(self) -> None:
        """Drop the connection without a goodbye and stay away until reconnect()."""
        self._run(self._set_online(False))

    def reconnect(self) -> None:
        self._run(self._set_online(True))

    @property
    def connected(self) -> bool:
        """The device has logged in and reported its full state."""
        return self._ready.is_set()

    def wait_connected(self, timeout: float = 20) -> None:
        if not self._ready.wait(timeout):
            raise TimeoutError(f'device did not connect: {self.log[-3:]}')

    # ---- commands from Home Assistant -------------------------------------

    def wait_command(
        self, matches: Callable[[dict[str, Any]], bool] = lambda updates: True, *, after: int = 0, timeout: float = 10
    ) -> Command:
        """First command from index ``after`` on whose ``updates`` match.

        Take ``after = len(device.commands)`` before the action under test.
        """

        def find() -> Command | None:
            return next((c for c in self.commands[after:] if matches(c.updates)), None)

        with self._changed:
            if not self._changed.wait_for(find, timeout):
                raise TimeoutError(f'no matching command; got {[c.updates for c in self.commands[after:]]}')
            return find()

    # ---- changes made at the thermostat, not by Home Assistant ------------

    def set_mode(self, mode: str, option: str | None = None) -> None:
        """Select a mode (and profile) at the device; also works while offline."""
        if mode not in MODES or option not in (None, *PROFILE_CODES):
            raise ValueError('unknown mode or profile')

        def change(thermostat: Thermostat) -> None:
            if mode == 'ventilation':
                thermostat.start_ventilation(window_open=False)
            else:
                thermostat.end_ventilation()
                thermostat.mode, thermostat.option = mode, option or thermostat.option

        self._change(change, Thermostat.control_fields, temperatures=True)

    def set_profile(self, profile: str) -> None:
        """Hold one profile manually."""
        self.set_mode('manual', profile)

    def set_temperature(self, profile: str, value: float) -> None:
        if profile not in PROFILE_CODES:
            raise ValueError('unknown profile')
        self._change(
            lambda thermostat: thermostat.profiles.__setitem__(profile, value),
            Thermostat.control_fields,
            temperatures=True,
        )

    def set_program(self, rows: list[str]) -> None:
        """Seven rows (Monday first) of 96 profile codes, see PROFILE_CODES."""
        if len(rows) != 7 or any(len(row) != SLOTS_PER_DAY or set(row) - set(CODE_PROFILES) for row in rows):
            raise ValueError('seven rows of 96 profile codes required')
        self._change(
            lambda thermostat: setattr(thermostat, 'program', list(rows)),
            lambda thermostat: {**thermostat.program_fields(), **thermostat.control_fields()},
        )

    def set_window_open(self, is_open: bool) -> None:
        """Open window detected (starts ventilation) or closed again."""

        def change(thermostat: Thermostat) -> None:
            if is_open:
                thermostat.start_ventilation(window_open=True)
            else:
                thermostat.end_ventilation()

        self._change(change, Thermostat.control_fields)

    def set_heating(self, on: bool | None) -> None:
        """Force the heat demand on or off; ``None`` returns to the simulated room."""
        self.simulate_heating = on is None
        if on is not None:
            self._change(lambda thermostat: setattr(thermostat, 'heating', on), Thermostat.heating_fields)

    def set_room(self, temperature: float, humidity: float | None = None) -> None:
        """Report a new room reading; use set_heating() first to keep it fixed."""

        def change(thermostat: Thermostat) -> None:
            thermostat.room = temperature
            thermostat.humidity = thermostat.humidity if humidity is None else humidity

        self._change(change, None, room=True)

    def set_child_lock(self, locked: bool) -> None:
        self._change(
            lambda thermostat: setattr(thermostat, 'child_lock', locked),
            lambda thermostat: {'childLock': thermostat.child_lock},
            device=False,
        )

    # ---- thread and connection --------------------------------------------

    def _run(self, coroutine) -> Any:
        """Run in the device thread and wait for the result."""
        if self._loop is None or self._thread is None:
            coroutine.close()
            raise RuntimeError('device not started')
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(10)

    def _change(self, change, fields, *, temperatures=False, room=False, device=True) -> None:
        self._run(self._report_change(change, fields, temperatures, room, device))

    async def _report_change(self, change, fields, temperatures, room, device) -> None:
        change(self.thermostat)
        if not self.connected:
            return  # reported with the full state on the next connection
        if fields is not None:
            await self._telemetry(fields(self.thermostat), device=device)
        if temperatures:
            await self._send_temperatures()
        if room:
            await self._send_room()

    async def _main(self, started: threading.Event) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop, self._online = asyncio.Event(), asyncio.Event()
        self._online.set()
        started.set()
        worker = asyncio.create_task(self._stay_connected())
        await self._stop.wait()
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker

    async def _stay_connected(self) -> None:
        while True:
            await self._online.wait()
            try:
                await self._session()
            except (OSError, asyncio.IncompleteReadError, TimeoutError, wire.WireError) as error:
                self.log.append(f'{type(error).__name__}: {error}')
            await asyncio.sleep(self.retry_seconds)

    async def _set_online(self, online: bool) -> None:
        if online:
            self._online.set()
            return
        self._online.clear()
        self._ready.clear()
        if self._writer is not None:
            self._writer.transport.abort()

    async def _session(self) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False  # the device accepts the self-signed certificate
        context.verify_mode = ssl.CERT_NONE
        reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port, ssl=context, local_addr=(self.source_ip, 0)), 10
        )
        self._server_messages: asyncio.Queue[str] = asyncio.Queue()
        try:
            await self._login(reader)
            self._spawn(self._boot())
            while True:
                self._handle(*await wire.read_packet(reader))
        finally:
            self._ready.clear()
            await self._cancel_tasks()
            self._writer.transport.abort()
            self._writer = None

    async def _login(self, reader: asyncio.StreamReader) -> None:
        clean_session_with_credentials = 0xC2
        keepalive = 60
        await self._send(
            0x10,
            wire.text_field('MQTT')
            + bytes((4, clean_session_with_credentials, 0, keepalive))
            + wire.text_field('synthetic')
            + wire.text_field(self.identity.endpoint)
            + wire.field_bytes(self.password),
        )
        head, body = await asyncio.wait_for(wire.read_packet(reader), 10)
        if head != 0x20 or body[1] != 0:
            raise ConnectionRefusedError('login refused')
        topics = (
            '/endpoint/' + self.identity.endpoint,
            '/remote/' + self.identity.endpoint,
            '/device/' + self.identity.receiver,
            '/subscription/' + self.identity.receiver,
        )
        await self._send(0x82, b'\0\1' + b''.join(wire.text_field(topic) + b'\0' for topic in topics))

    async def _boot(self) -> None:
        """Startup sequence: config, thermostat registration, and the full state."""
        if self.reports_first:
            await self._send_state()
        else:
            await self._wait_server_message('config')
        event = 'boot' if self.sessions == 0 else 'reconnect'
        await self._publish('/event/', {'action': 'event', 'event': {'event': event, 'details': {}}})
        await self._publish(
            '/node/',
            {
                'action': 'nodeSetup',
                'node': {
                    'device': self.identity.receiver,
                    'macAddress': '02:00:00:00:00:01',
                    'name': 'thermostat',
                    'version': '3.4.0',
                    'serialNo': self.serial,
                },
            },
        )
        await self._wait_server_message('nodeSetup')
        if not self.reports_first:
            await self._send_state()
        await self._send_room()
        await self._telemetry({'childLock': self.thermostat.child_lock}, device=False)
        await self._publish('/event/', {'action': 'WeatherInfoRequest'})
        self.sessions += 1
        self._ready.set()
        self._spawn(self._live())

    async def _send_state(self) -> None:
        local = self.thermostat.now()
        clock = int(time.time() + local.utcoffset().total_seconds() + self.clock_offset)
        await self._telemetry({**self.thermostat.full(), 'hasTime': self.clock_source, 'time': clock})
        if not self.temperatures_on_request:
            await self._send_temperatures()

    async def _wait_server_message(self, action: str) -> None:
        async with asyncio.timeout(10):
            while await self._server_messages.get() != action:
                pass

    def _handle(self, head: int, body: bytes) -> None:
        if head >> 4 != 3:
            return  # SUBACK or PINGRESP
        message = json.loads(wire.parse_publish(head, body)[1])
        if message.get('action') == 'updates':
            self._spawn(self._execute(message['updates']))
            return
        self.received.append(message)
        if message.get('action') == 'config':
            self._spawn(self._take_config(message['endpoint']))
        self._server_messages.put_nowait(message.get('action'))

    async def _take_config(self, settings: dict[str, Any]) -> None:
        before = dict(self.thermostat.profiles)
        if self.obeys_config:
            await self._telemetry(self.thermostat.apply(settings))
        requested = all(profile + 'Temperature' in settings for profile in PROFILE_CODES)
        if requested if self.temperatures_on_request else self.thermostat.profiles != before:
            await self._send_temperatures()

    async def _execute(self, updates: dict[str, Any]) -> None:
        with self._changed:
            self.commands.append(Command(time.time(), updates))
            self._changed.notify_all()
        if self.drop_commands or (self.on_command is not None and self.on_command(updates) is False):
            return
        await asyncio.sleep(self.reply_delay)
        report = self.thermostat.apply(updates)
        if self.drop_replies:
            return
        await self._telemetry(report)
        if 'mode' in updates or sets_profiles(updates):
            # The integration confirms a mode only together with this message.
            await self._send_temperatures()

    async def _live(self) -> None:
        """Periodic work of a running device, once per second."""
        option, seconds = self.thermostat.option, 0
        while True:
            await asyncio.sleep(1)
            seconds += 1
            thermostat = self.thermostat
            if thermostat.ventilation_elapsed():
                thermostat.end_ventilation()
                await self._telemetry(thermostat.control_fields())
            thermostat.follow_program()
            if thermostat.option != option and thermostat.mode == 'schedule':
                await self._telemetry(thermostat.control_fields())
            option = thermostat.option
            if self.simulate_heating and self._step_room():
                await self._telemetry(thermostat.heating_fields())
            if seconds % self.ROOM_SECONDS == 0:
                await self._send_room()
            if seconds % self.PING_SECONDS == 0:
                await self._send(0xC0)

    def _step_room(self) -> bool:
        """Warm or cool the room a little; True when the heat demand changed."""
        thermostat = self.thermostat
        target, before = thermostat.profiles[thermostat.option], thermostat.heating
        if thermostat.mode == 'ventilation' or thermostat.room >= target + thermostat.pid_high:
            thermostat.heating = False
        elif thermostat.room < target - thermostat.pid_low:
            thermostat.heating = True
        thermostat.room += 0.01 if thermostat.heating else -0.006
        return thermostat.heating != before

    # ---- outgoing messages ------------------------------------------------

    async def _telemetry(self, fields: dict[str, Any], *, device: bool = True) -> None:
        head = {'endpoint': self.identity.endpoint}
        if device:
            head['device'] = self.identity.receiver
        await self._publish('/telemetry/', {'action': 'telemetries', 'telemetries': {**head, **fields}})

    async def _send_temperatures(self) -> None:
        await self._publish('/telemetry/', {'action': 'deviceSetTemp', 'targetTemperatures': self.thermostat.profiles})

    async def _send_room(self) -> None:
        await self._telemetry(
            {
                'node': self.identity.node,
                'temperature': round(self.thermostat.room, 1),
                'humidity': self.thermostat.humidity,
                'powerSource': 'battery',
                'batteryVoltage': 2.9,
                'batteryChargeRatio': 80,
            },
            device=False,
        )

    async def _publish(self, channel: str, message: dict[str, Any]) -> None:
        payload = json.dumps(message, separators=(',', ':')).encode()
        await self._send(0x30, wire.text_field(channel + self.identity.endpoint) + payload)

    async def _send(self, head: int, body: bytes = b'') -> None:
        if self._writer is None:
            raise ConnectionError('not connected')
        self._writer.write(wire.packet(head, body))
        await self._writer.drain()

    def _spawn(self, coroutine) -> None:
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self.log.append(f'{type(task.exception()).__name__}: {task.exception()}')
            if self._writer is not None:
                self._writer.transport.abort()  # start over with a fresh connection

    async def _cancel_tasks(self) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
