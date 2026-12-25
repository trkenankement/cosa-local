"""Local DNS and clock service: foreign, broken and excessive requests."""

import asyncio
import socket
import struct
import unittest

from custom_components.cosa_local.protocol_core import local_services as ls

KNOWN = sorted(ls.SERVICE_NAMES)[0]


def query(name=KNOWN, qtype=1):
    labels = b''.join(bytes([len(part)]) + part.encode() for part in name.split('.'))
    return struct.pack('!6H', 7, 0x0100, 1, 0, 0, 0) + labels + b'\0' + struct.pack('!2H', qtype, 1)


class BrokenQueryTests(unittest.TestCase):
    def test_unreadable_names_are_dropped(self):
        head = struct.pack('!6H', 7, 0x0100, 1, 0, 0, 0)
        for body in (
            b'\x05abc',
            b'\xc0\x0c\0\x01\0\x01',
            b'\x01a' * 17 + b'\0\0\x01\0\x01',
            b'\x01\xff\0\0\x01\0\x01',
            b'\x01a',
            b'\x01a\0\0',
        ):
            with self.subTest(body=body):
                self.assertIsNone(ls.dns_answer(head + body, '192.168.0.10'))
        self.assertIsNone(ls.dns_answer(b'short', '192.168.0.10'))


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, **options):
        service = ls.LocalServices(
            '127.0.0.1', **{'dns': True, 'clock': True, 'dns_port': 0, 'clock_port': 0, **options}
        )
        self.addAsyncCleanup(service.close)
        return service, await service.start()

    @staticmethod
    async def talk(port, data):
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        writer.write(data)
        writer.write_eof()
        try:
            return await asyncio.wait_for(reader.read(), 5)
        except ConnectionError:
            return b''
        finally:
            writer.close()

    @staticmethod
    def port(server):
        return server.sockets[0].getsockname()[1]

    async def test_dns_over_tcp(self):
        service, _ = await self.start(clock=False)
        port, question = self.port(service._servers[1]), query()
        answer = await self.talk(port, len(question).to_bytes(2, 'big') + question)
        self.assertEqual(answer[2:], ls.dns_answer(question, '127.0.0.1')[0])
        self.assertEqual(int.from_bytes(answer[:2], 'big'), len(answer) - 2)
        for broken in (b'\xff\xff', b'\x00\x20abc', b'\x00\x03abc'):
            with self.subTest(broken=broken):
                self.assertEqual(await self.talk(port, broken), b'')
        self.assertEqual(service.status['dns_queries'], 1)

    async def test_clock_methods(self):
        service, _ = await self.start(dns=False)
        port = self.port(service._servers[0])
        request = '{} / HTTP/1.1\r\nHost: ' + ls.CLOCK_HOST + '\r\n\r\n'
        with self.assertLogs(ls.__name__, 'INFO') as log:
            get = await self.talk(port, request.format('GET').encode())
        self.assertIn('Cosa Local clock request: GET / (host clock)', log.output[0])  # quoted in docs/protokol.md
        head = await self.talk(port, request.format('HEAD').encode())
        self.assertTrue(get.startswith(b'HTTP/1.1 200') and get.endswith(b'Z'))
        self.assertTrue(head.startswith(b'HTTP/1.1 200') and head.endswith(b'\r\n\r\n'))
        self.assertTrue((await self.talk(port, request.format('POST').encode())).startswith(b'HTTP/1.1 404'))
        self.assertEqual(await self.talk(port, b'nonsense\r\n\r\n'), b'')
        self.assertEqual(await self.talk(port, b'GET /'), b'')
        self.assertEqual(service.status['clock_requests'], 2)  # only those that got the time

    async def test_occupied_ports_are_reported_and_the_rest_keeps_running(self):
        with socket.socket() as taken:
            taken.bind(('127.0.0.1', 0))
            taken.listen()
            port = taken.getsockname()[1]
            with self.assertLogs(ls.__name__, 'ERROR') as log:
                service, status = await self.start(clock_port=port)
            self.assertEqual(
                (status['dns_running'], status['clock_running'], status['clock_error']), (True, False, True)
            )
            with self.assertLogs(ls.__name__, 'ERROR'):
                _, status = await self.start(dns_port=port)
            self.assertEqual((status['dns_running'], status['clock_running'], status['dns_error']), (False, True, True))
        self.assertIn(str(port), log.output[0])

    async def test_the_table_of_clients_stays_small(self):
        service = ls.LocalServices('127.0.0.1', dns=True, clock=False)
        for number in range(ls.MAX_SOURCES + 20):
            service._allow_source(f'192.168.1.{number}')
        self.assertEqual(len(service._sources), ls.MAX_SOURCES)


if __name__ == '__main__':
    unittest.main()
