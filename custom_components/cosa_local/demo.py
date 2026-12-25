"""The simulation: a made-up thermostat and flat. No sockets, no real data, no cloud.

``DemoPeer`` alone is a still picture (the unit tests use it that way). ``live``
adds the flat: the room warms and cools, the burner cycles and the weekly
program advances. ``past`` gives the statistics a made-up history to show.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from math import cos, pi, sin

from . import gas
from .protocol_core import protocol as p
from .protocol_core.runtime import Controller
from .statistics import LocalStatistics

HISTORY_DAYS = 62  # this month and the whole last month
STEP = 60  # s, longest step of the room model
WORKDAY = '3' * 26 + '2' * 8 + '4' * 34 + '2' * 22 + '3' * 6  # asleep, home, out from 8:30, home from 17:00
WEEKEND = '3' * 32 + '2' * 60 + '3' * 4  # home from 8:00 to 23:00
PROGRAM = p.WeeklyProgram((WORKDAY,) * 5 + (WEEKEND,) * 2)


def outdoor(local: datetime) -> float:
    """A winter day in °C: coldest around 3:00, warmest around 15:00, some days milder."""
    hour = local.hour + local.minute / 60
    return 9 + 3.5 * cos((hour - 15) * pi / 12) + 2 * sin(local.toordinal() * 1.7)


def scheduled(program: p.WeeklyProgram, local: datetime) -> str:
    return program.profile_at(local.weekday(), (local.hour * 60 + local.minute) // 15)


class House:
    """The heated flat and the thermostat's on/off decision."""

    HEATING = 2.0  # K/h the radiators add
    LOSS_HOURS = 30  # time constant of cooling down to the outdoor temperature
    BELOW, ABOVE = 0.2, 0.1

    def __init__(self, room: float = 21.0):
        self.room, self.heating = room, False

    def decide(self, target: float | None) -> None:
        """Burner on or off; ``None``: heating rests (ventilation)."""
        if target is None or self.room >= target + self.ABOVE:
            self.heating = False
        elif self.room < target - self.BELOW:
            self.heating = True

    def step(self, seconds: float, target: float | None, outside: float) -> None:
        self.decide(target)
        change = (self.HEATING if self.heating else 0) - (self.room - outside) / self.LOSS_HOURS
        self.room += change * seconds / 3600


def past(profiles: dict, now: float, zone) -> tuple[House, LocalStatistics, list]:
    """Run the flat through the last weeks: (flat as it is now, statistics,
    coldest hours of the last week as the flow advisor stores them)."""
    house, stats, cold = House(), LocalStatistics(now=now), {}
    for at in range(int(now) - HISTORY_DAYS * 86400, int(now), STEP):
        local = datetime.fromtimestamp(at, zone)
        profile, outside = scheduled(PROGRAM, local), outdoor(local)
        target = profiles[profile]
        house.step(STEP, target, outside)
        stats.observe(at, (round(house.room, 1), target, house.heating, 'schedule', profile, False), outside)
        if at > now - 7 * 86400:
            hour = at // 3600 * 3600
            _hour, low, high = cold.get(hour, (hour, outside, target))
            cold[hour] = (hour, min(low, outside), max(high, target))
    return house, stats, [list(row) for row in cold.values()]


GAS_PRICE = 14.0  # made up, for 1 m³
HOT_WATER = 0.6  # m³ a day
BURNING = 0.95, 1.08  # m³ in an hour of heat demand: latest bill, the one before it
OLDER_BILLS = {1: 6.4, 2: 5.9, 3: 4.3, 4: 2.2, 5: 0.9, 6: 0.6, 7: 0.6, 8: 0.6, 9: 0.7, 10: 1.6, 11: 3.4, 12: 5.4}


def bills(stats: LocalStatistics, now: float, zone) -> list[gas.Period]:
    """Made-up gas bills: a year without records, then two periods from the flat's own heating."""
    today = datetime.fromtimestamp(now, zone).date()
    ends = [today - timedelta(days=2 + 29 * i) for i in range(14)][::-1]
    heated: dict = {}
    for hour, row in stats.hours.items():
        day = datetime.fromtimestamp(hour, zone).date()
        heated[day] = heated.get(day, 0.0) + row[1] / 3600
    found = []
    for i, (first, end) in enumerate(zip(ends, ends[1:])):
        days = (end - first).days
        if i < len(ends) - 3:
            used = days * OLDER_BILLS[(first + timedelta(days=days // 2)).month]
        else:
            burning = BURNING[len(ends) - 2 - i]
            used = days * HOT_WATER + burning * sum(h for day, h in heated.items() if first <= day < end)
        found.append(gas.Period(first, end, used, used * gas.KWH_PER_M3, used * GAS_PRICE))
    return found


class DemoPeer:
    """Emits fixture telemetry only; exercises the same command controller."""

    def __init__(self, store):
        self.identity = p.DeviceIdentity('a' * 24, 'b' * 24, 'c' * 24)
        self.controller = Controller(self.identity, self, store)
        self.profiles = {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}
        self.program = ','.join(['2' * 96] * 7)
        self.mode, self.option = 'manual', 'home'
        self.enabled, self.duration = True, 15
        self.rollback, self.rollback_at = {}, ''
        self.sid = None
        self._last_fixture = None
        self.room, self.humidity = 23.8, 54.4
        self.house: House | None = None  # None: nothing moves by itself
        self._local = datetime.now
        self._stepped = 0.0

    def live(self, house: House, local) -> None:
        """Let time pass from now on. ``local``: the current local time."""
        self.house, self._local = house, local
        self.program, self.mode = PROGRAM.encode(), 'schedule'
        self._stepped = self.controller.clock()
        self._settle()
        self._seed()

    def outdoor(self) -> float:
        return outdoor(self._local())

    def _settle(self) -> None:
        """What follows at once from the mode, the program and the room."""
        if self.house is None:
            return
        if self.mode == 'schedule':
            self.option = scheduled(p.WeeklyProgram.decode(self.program), self._local())
        self.house.decide(None if self.mode == 'ventilation' else self.profiles[self.option])
        self.room = round(self.house.room, 1)
        self.humidity = round(45 - 2 * (self.house.room - 21), 1)

    def _pass_time(self) -> bool:
        """Advance the flat; True when the thermostat has something new to report."""
        elapsed = min(self.controller.clock() - self._stepped, 86400)
        if elapsed < 5:
            return False
        self._stepped = self.controller.clock()
        before = self.option, self.house.heating
        while elapsed > 0:
            target = None if self.mode == 'ventilation' else self.profiles[self.option]
            self.house.step(min(STEP, elapsed), target, self.outdoor())
            elapsed -= STEP
        self._settle()
        return before != (self.option, self.house.heating)

    def _emit(self, fields, action='telemetries'):
        self.controller.receive(self.sid, self.identity.telemetry_topic, action, fields)

    def _seed(self):
        self._last_fixture = self.controller.clock()
        self._emit(
            {
                'endpoint': self.identity.endpoint,
                'device': self.identity.receiver,
                'mode': self.mode,
                'option': self.option,
                'operationMode': 'heating',
                'targetTemperature': self.profiles[self.option],
                'pairState': 'connected',
                'failState': 'false',
                'combiState': 'on' if self.house is not None and self.house.heating else 'off',
                'openWindowState': False,
                'openWindowEnable': self.enabled,
                'openWindowDuration': self.duration,
                'rollback': self.rollback,
                'rollbackAt': self.rollback_at,
                'schedule': self.program,
                'schedulePresetType': 4,
                'rssi': -63,
            }
        )
        self._emit({'targetTemperatures': self.profiles}, 'deviceSetTemp')
        self._emit(
            {
                'endpoint': self.identity.endpoint,
                'node': self.identity.node,
                'temperature': self.room,
                'humidity': self.humidity,
                'powerSource': 'battery',
            }
        )
        self._emit({'endpoint': self.identity.endpoint, 'childLock': False})

    async def start(self):
        await self.controller.initialize()
        self.sid = self.controller.connected()
        self._seed()

    def tick(self):
        if self.sid is not None:
            if (
                self.mode == 'ventilation'
                and self.rollback_at
                and p.parse_timestamp(self.rollback_at) <= self.controller.now()
            ):
                self.mode, self.option = self.rollback['mode'], self.rollback['option']
                self.rollback, self.rollback_at = {}, ''
                self._settle()
                self._seed()
            if self.house is not None and self._pass_time():
                self._seed()
            if self._last_fixture is None or self.controller.clock() - self._last_fixture >= 30:
                self._seed()
            self.controller.touch(self.sid)

    async def publish(self, session, topic, payload):
        self.controller.prepare_wire_send(session, topic, payload)
        u = json.loads(payload)['updates']
        if 'mode' in u:
            self.mode = u['mode']
            self.option = u.get('option', self.option)
            self.rollback = u.get('rollback') or {}
            self.rollback_at = u.get('rollbackAt') or ''
        for profile in p.PROFILES:
            if profile + 'Temperature' in u:
                self.profiles[profile] = u[profile + 'Temperature']
        self.program = u.get('schedule', self.program)
        self.enabled = u.get('openWindowEnable', self.enabled)
        self.duration = u.get('openWindowDuration', self.duration)
        self._settle()
        self._seed()

    async def drop_session(self):
        """Like the device: disconnect, reconnect and report the full state."""
        self.controller.disconnected(self.sid)
        self.sid = self.controller.connected()
        self._seed()
        await self.controller.reconcile()

    def expire_pairing(self):
        """Nothing is ever paired here."""

    async def close(self):
        if self.sid is not None:
            self.controller.disconnected(self.sid)
            self.sid = None


class NoStore:
    """Storage of the simulation: its choices and history live in memory only."""

    def async_delay_save(self, _data, _delay=0):
        pass

    async def async_save(self, _data):
        pass

    async def async_remove(self):
        pass
