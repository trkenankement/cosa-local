"""Explicit synthetic fixture: no sockets, no real device data, no cloud."""
from __future__ import annotations

import json
from .protocol_core import protocol as p
from .protocol_core.runtime import Controller


class DemoPeer:
    """Emits fixture telemetry only; exercises the same command controller."""
    def __init__(self, store):
        self.identity = p.DeviceIdentity('a'*24, 'b'*24, 'c'*24)
        self.controller = Controller(self.identity, self, store)
        self.profiles = {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}
        self.program = ','.join(['2'*96]*7)
        self.mode, self.option = 'manual', 'home'
        self.enabled, self.duration = True, 15
        self.rollback, self.rollback_at = {}, ''
        self.sid = None
        self._last_fixture = None

    def _emit(self, fields, action='telemetries'):
        self.controller.receive(self.sid, self.identity.telemetry_topic, action, fields)

    def _seed(self):
        self._last_fixture = self.controller.clock()
        self._emit({'endpoint': self.identity.endpoint, 'device': self.identity.receiver,
            'mode': self.mode, 'option': self.option, 'operationMode': 'heating',
            'targetTemperature': self.profiles[self.option], 'pairState': 'connected',
            'failState': 'false', 'combiState': 'off', 'openWindowState': False,
            'openWindowEnable': self.enabled, 'openWindowDuration': self.duration,
            'rollback': self.rollback, 'rollbackAt': self.rollback_at,
            'schedule': self.program, 'schedulePresetType': 4, 'rssi': -63})
        self._emit({'targetTemperatures': self.profiles}, 'deviceSetTemp')
        self._emit({'endpoint': self.identity.endpoint, 'node': self.identity.node,
                    'temperature': 23.8, 'humidity': 54.4, 'powerSource': 'battery'})
        self._emit({'endpoint': self.identity.endpoint, 'childLock': False})

    async def start(self):
        await self.controller.initialize()
        self.sid = self.controller.connected()
        self._seed()

    def tick(self):
        if self.sid is not None:
            if self.mode == 'ventilation' and self.rollback_at and p.parse_timestamp(self.rollback_at) <= self.controller.now():
                self.mode, self.option = self.rollback['mode'], self.rollback['option']
                self.rollback, self.rollback_at = {}, ''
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
            if profile+'Temperature' in u:
                self.profiles[profile] = u[profile+'Temperature']
        self.program = u.get('schedule', self.program)
        self.enabled = u.get('openWindowEnable', self.enabled)
        self.duration = u.get('openWindowDuration', self.duration)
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
