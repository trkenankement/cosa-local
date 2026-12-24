"""Without an unconfirmed write every message equals the one version 1.1.0 sent.

``startup_messages_1_1_0.json`` holds what commit d83a6ab, the code of 1.1.0,
sent in these scenarios: all server packets after the login, in their order.
Only the real thermostat could tell whether another order or content is safe,
so a difference here must be a deliberate decision. To record, run this file
with ``COSA_RECORD=<file>`` in a checkout of that commit.
"""

import asyncio
from datetime import datetime, timezone
import itertools
import json
import os
from pathlib import Path
import unittest

from custom_components.cosa_local.protocol_core import mqtt_wire as w
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.bootstrap import AutoStartup, DeviceState, fresh_template
from tests import test_local_auto as auto

RECORDED = Path(__file__).with_name('startup_messages_1_1_0.json')
NOON = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)


class Device:
    """Sends what a scenario tells it to and records every server packet."""

    def __init__(self, case):
        self.case, self.identity, self.packets = case, case.t.identity, []

    async def connect(self, *subscriptions):
        endpoint, receiver = self.identity.endpoint, self.identity.receiver
        self.reader, self.writer, _ = await self.case.connect(user=endpoint)
        self.packets.append('connected')
        self.task = asyncio.create_task(self.record())
        topics = {
            'control': '/endpoint/' + endpoint,
            'remote': '/remote/' + endpoint,
            'device': '/device/' + receiver,
            'subscription': '/subscription/' + receiver,
        }
        for names in subscriptions or (tuple(topics),):
            self.writer.write(w.packet(0x82, b'\0\1' + b''.join(w.text_field(topics[name]) + b'\0' for name in names)))

    async def record(self):
        while True:
            head, body = await w.read_packet(self.reader)
            if head >> 4 == 3:
                topic, payload = w.parse_publish(head, body)
                self.packets.append([topic, payload.decode()])
            else:
                self.packets.append([hex(head), body.hex()])

    async def disconnect(self):
        self.task.cancel()
        self.writer.close()
        await self.until(lambda: self.case.t.controller.session is None)

    async def until(self, condition):
        async with asyncio.timeout(3):
            while not condition():
                await asyncio.sleep(0.01)

    async def received(self, action, count=1):
        """The scenario goes on after this message, so the order is reproducible."""
        await self.until(lambda: sum(f'"action":"{action}"' in packet[1] for packet in self.packets) >= count)

    def publish(self, channel, message):
        self.writer.write(w.publish_packet(channel + self.identity.endpoint, json.dumps(message).encode()))

    def telemetry(self, **fields):
        self.publish(
            '/telemetry/', {'action': 'telemetries', 'telemetries': {'endpoint': self.identity.endpoint, **fields}}
        )

    def control(self, mode, option):
        self.telemetry(
            mode=mode,
            option=option,
            operationMode='heating',
            targetTemperature=auto.PROFILES[option],
            rollback={},
            rollbackAt='',
            openWindowState=False,
        )

    def temperatures(self):
        self.publish('/telemetry/', {'action': 'deviceSetTemp', 'targetTemperatures': auto.PROFILES})

    def register(self):
        self.publish('/node/', {'action': 'nodeSetup', 'node': {**auto.NODE_REQ, 'device': self.identity.receiver}})

    async def report(self, mode, option):
        self.control(mode, option)
        self.telemetry(
            openWindowEnable=True,
            openWindowDuration=30,
            combiState='off',
            pairState='connected',
            failState='false',
            combiSettings={'heating': True, 'pidWindowLow': 0.3, 'pidWindowHigh': 0.2},
            schedule=auto.PROGRAM,
            schedulePresetType=4,
        )
        self.temperatures()
        self.telemetry(node=self.identity.node, temperature=21.4, humidity=50.0)
        await self.until(lambda: self.case.t.controller.snapshot() is not None)


async def startup(device, *subscriptions):
    await device.connect(*subscriptions)
    await device.received('subscription', sum(packet == 'connected' for packet in device.packets))


async def daily_use(device):
    """First connection, a confirmed command, and a reconnection."""
    await startup(device)
    device.register()
    await device.received('nodeSetup')
    device.publish('/event/', {'action': 'WeatherInfoRequest'})
    await device.received('WeatherInfoResponse')
    await device.report('schedule', 'home')
    command = asyncio.create_task(device.case.t.controller.execute('manual', profile='away'))
    await device.received('updates')
    device.control('manual', 'away')
    device.temperatures()
    assert (await command).result == 'confirmed'
    await device.disconnect()
    await startup(device)
    device.register()
    await device.received('nodeSetup', 2)
    await device.report('manual', 'away')


async def reports_at_once(device):
    """A reconnection where the device does not wait for the startup settings."""
    await daily_use(device)
    await device.disconnect()
    await device.connect()
    device.publish('/event/', {'action': 'WeatherInfoRequest'})
    device.register()
    await device.received('nodeSetup', 3)
    await device.report('schedule', 'sleep')


async def separate_subscriptions(device):
    await startup(device, ('subscription', 'remote'), ('device',), ('control',))
    await device.received('config')


async def marker_without_names(device):
    """First pairing, or an older version left its marker."""
    controller = device.case.t.controller
    await controller.store.save_pending(True)
    controller.pending = True
    await startup(device)
    device.control('schedule', 'home')
    await device.until(lambda: device.case.state.endpoint.get('mode') == 'schedule')
    await device.disconnect()
    await startup(device)
    device.register()
    await device.received('nodeSetup')
    await device.report('schedule', 'home')


SCENARIOS = (daily_use, reports_at_once, separate_subscriptions, marker_without_names)


class StartupMessageTests(unittest.IsolatedAsyncioTestCase):
    async def packets(self, scenario, *, file):
        case = auto.AutoTransportTests('recv')
        await case.asyncSetUp()
        try:
            if not file:
                await self.use_fresh_template(case)
            case.t.outdoor_temperature = lambda: 4.5
            case.t.controller.now = lambda: NOON
            device = Device(case)
            await scenario(device)
            await asyncio.sleep(0.6)  # the relay program follows after half a second
            await device.disconnect()
            await asyncio.gather(device.task, return_exceptions=True)
            return device.packets
        finally:
            await case.asyncTearDown()
            case.doCleanups()

    async def use_fresh_template(self, case):
        """An entry that was set up without a startup file."""
        numbers = itertools.count(1)
        template = fresh_template('Europe/Istanbul', token=lambda size: f'{next(numbers):0{2 * size}x}')
        case.state = DeviceState(p.DeviceIdentity(**template['identity']))
        case.auto = AutoStartup(template, case.state)
        old = case.t
        await old.close()
        case.t = type(old)(
            case.auto.identity,
            None,
            old.context,
            case.pending,
            auto=case.auto,
            pairing_until=asyncio.get_running_loop().time() + 60,
            on_paired=case.paired.append,
            on_state=lambda: None,
            auto_reconcile=True,
            packet_timeout=3,
            connect_timeout=2,
            command_timeout=0.5,
            startup_timeout=2,
        )
        case.port = await case.t.start('127.0.0.1', 0)

    async def test_messages_and_their_order(self):
        try:
            import cryptography  # noqa: F401  (ships with HA Core)
        except ImportError as exc:
            self.skipTest('cryptography not installed: ' + str(exc))
        sent = {
            f'{scenario.__name__}, {"startup file" if file else "no file"}': await self.packets(scenario, file=file)
            for scenario in SCENARIOS
            for file in (True, False)
        }
        if record := os.environ.get('COSA_RECORD'):
            Path(record).write_text(json.dumps(sent, indent=1) + '\n')
        recorded = json.loads(RECORDED.read_text())
        self.assertEqual(sent.keys(), recorded.keys())
        for name, packets in sent.items():
            with self.subTest(name):
                self.assertEqual(packets, recorded[name])


if __name__ == '__main__':
    unittest.main()
