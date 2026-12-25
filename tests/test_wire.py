import asyncio
import json
import unittest
from custom_components.cosa_local.protocol_core import mqtt_wire as w


class WireTests(unittest.IsolatedAsyncioTestCase):
    async def parse(self, data):
        r = asyncio.StreamReader()
        r.feed_data(data)
        r.feed_eof()
        return await w.read_packet(r)

    async def test_packet_roundtrip(self):
        for n in (0, 1, 127, 128, 1024, w.MAX_PACKET):
            self.assertEqual(await self.parse(w.packet(0x30, b'x' * n)), (0x30, b'x' * n))

    async def test_malformed_length(self):
        for data in (b'\x30\x80\x00', b'\x30\x80\x80\x80\x80', b'\x30\xff\xff\x7f'):
            with self.assertRaises(w.WireError):
                await self.parse(data)
        with self.assertRaises(asyncio.IncompleteReadError):
            await self.parse(b'\x30\x04x')

    def test_connect(self):
        body = (
            w.text_field('MQTT')
            + b'\x04\xc2\x00\x3c'
            + w.text_field('synthetic')
            + w.text_field('fixture')
            + w.field_bytes(b'private-fixture')
        )
        c = w.parse_connect(0x10, body)
        self.assertEqual(
            (c.client_id, c.username, c.password, c.keepalive), ('synthetic', 'fixture', b'private-fixture', 60)
        )
        self.assertNotIn('private-fixture', repr(c))
        for invalid in (body[:-1], body + b'\x00', body[:7] + b'\xc6' + body[8:], body[:7] + b'\x42' + body[8:]):
            with self.assertRaises(w.WireError):
                w.parse_connect(0x10, invalid)

    def test_subscription(self):
        body = b'\x00\x01' + w.text_field('/example') + b'\x00'
        self.assertEqual(w.parse_subscribe(0x82, body), (1, [('/example', 0)]))
        for invalid in (b'\x00\x00' + body[2:], body[:-1], body + body[2:], b'\x00\x01', body[:-1] + b'\x03'):
            with self.assertRaises(w.WireError):
                w.parse_subscribe(0x82, invalid)

    def test_limits(self):
        for make in (
            lambda: w.packet(0x30, b'x' * (w.MAX_PACKET + 1)),
            lambda: w.field_bytes(b'x' * (w.MAX_STRING + 1)),
            lambda: w.publish_packet('', b'{}'),
            lambda: w.publish_packet('/device/+', b'{}'),
            lambda: w.parse_connect(0x20, b''),
            lambda: w.parse_connect(0x10, w.text_field('MQTT') + b'\x05\xc2\x00\x3c'),
            lambda: w.parse_connect(0x10, w.text_field('MQTT') + b'\x04\x02\x00\x3c' + w.text_field('x' * 129)),
            lambda: w.parse_subscribe(0x80, b'\x00\x01'),
        ):
            with self.assertRaises(w.WireError):
                make()

    def test_publish_flags(self):
        body = w.text_field('/example') + b'{}'
        self.assertEqual(w.parse_publish(0x30, body), ('/example', b'{}'))
        for flag in (0x31, 0x32, 0x34, 0x38):
            with self.assertRaises(w.WireError):
                w.parse_publish(flag, body)
        with self.assertRaises(w.WireError):
            w.parse_publish(0x30, w.text_field('/#'))

    def test_utf8(self):
        for invalid in (b'\x00', b'\xff', b'\xed\xa0\x80', '\uffff'.encode()):
            with self.assertRaises(w.WireError):
                w.utf8(invalid)

    def test_json_validation(self):
        self.assertEqual(w.decode_json(b'{"childLock":true}'), {'childLock': True})
        for invalid in (
            b'[]',
            b'{"x":1,"x":2}',
            b'{"x":NaN}',
            b'{"x":1e900}',
            b'{"x":"\\ud800"}',
            b'{}{}',
            b'\xff',
            b'{}' + b' ' * w.MAX_PACKET,
        ):
            with self.assertRaises(w.WireError):
                w.decode_json(invalid)
        with self.assertRaises(w.WireError):
            w.decode_json(b'{"x":' + b'[' * 20 + b'0' + b']' * 20 + b'}')
        with self.assertRaises(w.WireError):
            w.decode_json(json.dumps({'x': [0] * 3000}).encode())
