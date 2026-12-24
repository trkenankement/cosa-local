"""Pointing the device at Home Assistant: answers that are odd, late or missing."""
import asyncio
import unittest

from custom_components.cosa_local.protocol_core import native_config

ENDPOINT = 'a' * 24
OK = b'HTTP/1.1 200 OK\r\n\r\n{"ok":true}'


class ResponseTests(unittest.TestCase):
    def test_only_a_clear_yes_counts(self):
        chunked = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'
        answers = {
            OK: True,
            chunked + b'5\r\n{"ok"\r\n6;x=1\r\n:true}\r\n0\r\n\r\n': True,
            chunked + b'zz\r\n{"ok":true}': False,
            b'HTTP/1.1 500 Error\r\n\r\n{"ok":true}': False,
            b'HTTP/1.1 200 OK\r\n\r\nnot json': False,
            b'HTTP/1.1 200 OK\r\n\r\n\xff': False,
            b'HTTP/1.1 200 OK\r\n\r\n[true]': False,
            b'': False,
        }
        for raw, expected in answers.items():
            with self.subTest(raw=raw):
                self.assertIs(native_config.parse_response(raw), expected)

    def test_request_is_only_built_for_a_private_https_address(self):
        for url in ('http://192.168.0.10', 'https://example.com', 'https://192.168.0.10/x'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                native_config.request_bytes('192.168.0.5', ENDPOINT, url)


class ConfigureTests(unittest.IsolatedAsyncioTestCase):
    async def configure(self, answer, attempts=3):
        calls = []

        async def handler(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            calls.append(1)
            writer.write(answer)
            writer.close()
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]
        try:
            done = await native_config.configure('127.0.0.1', ENDPOINT, '192.168.0.10',
                                                 port=port, attempts=attempts, delay=0)
        finally:
            server.close()
        return done, len(calls), port

    async def test_stops_at_the_first_yes(self):
        self.assertEqual((await self.configure(OK))[:2], (True, 1))

    async def test_gives_up_after_the_last_attempt(self):
        self.assertEqual((await self.configure(b'HTTP/1.1 200 OK\r\n\r\n{"ok":false}'))[:2], (False, 3))

    async def test_nobody_answers(self):
        _, _, port = await self.configure(OK)  # closed again by now
        self.assertFalse(await native_config.configure('127.0.0.1', ENDPOINT, '192.168.0.10',
                                                       port=port, attempts=2, delay=0))


if __name__ == '__main__':
    unittest.main()
