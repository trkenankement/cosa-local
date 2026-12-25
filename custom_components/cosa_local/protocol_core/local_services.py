"""Optional local DNS and clock services, bound to one explicit HA LAN address.

DNS: answers only the two host names the device was observed to use
(MQTT broker and HTTP clock) with the HA address. Known names with other
record types get NODATA, every other name REFUSED. No recursion, forwarding,
cache or upstream resolver. Only private-range clients, optionally an allowlist.

Clock: answers ``GET``/``HEAD`` on any path, like the real server, with
UTC ISO-8601 milliseconds (``YYYY-MM-DDTHH:MM:SS.sssZ``) plus an HTTP Date
header. The time comes from the HA host clock; no NTP/HTTP request is made.
"""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from email.utils import formatdate
import ipaddress
import logging
import struct
from typing import Any, Callable, Iterable

from .addresses import is_lan_ipv4, lan_ipv4

_LOGGER = logging.getLogger(__name__)

MQTT_HOST = 'kiwi-iot.cosa.com.tr'
CLOCK_HOST = 'time.nuvia.com.tr'
SERVICE_NAMES = (MQTT_HOST, CLOCK_HOST)
MAX_QUERY = 512
TTL = 60


def utc_body(now: datetime | None = None) -> bytes:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z').encode()


def _client_ok(addr: str, allowed: frozenset[str]) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    if allowed:
        return str(ip) in allowed
    return is_lan_ipv4(ip, allow_loopback=True)


def _qname(packet: bytes, pos: int) -> tuple[str, int]:
    labels: list[str] = []
    while True:
        if pos >= len(packet):
            raise ValueError('truncated name')
        n = packet[pos]
        if n == 0:
            return '.'.join(labels).lower(), pos + 1
        if n & 0xC0 or n > 63 or pos + 1 + n > len(packet):
            raise ValueError('unsupported name')
        labels.append(packet[pos + 1 : pos + 1 + n].decode('ascii', 'strict'))
        pos += 1 + n
        if len(labels) > 16:
            raise ValueError('name too long')


def dns_answer(query: bytes, answer_ip: str) -> tuple[bytes, str | None] | None:
    """Return (response, matched name) or None to drop the packet silently."""
    if not 12 <= len(query) <= MAX_QUERY:
        return None
    qid, flags, qd, an, ns, ar = struct.unpack('!6H', query[:12])
    if flags & 0x8000 or (flags >> 11) & 0xF or qd != 1 or an or ns:
        return None
    try:
        name, pos = _qname(query, 12)
        qtype, qclass = struct.unpack('!2H', query[pos : pos + 4])
    except (ValueError, struct.error, UnicodeDecodeError):
        return None
    question = query[12 : pos + 4]
    rd = flags & 0x0100
    known = name in SERVICE_NAMES and qclass == 1
    if known and qtype == 1:
        rr = b'\xc0\x0c' + struct.pack('!2HIH', 1, 1, TTL, 4) + ipaddress.IPv4Address(answer_ip).packed
        header = struct.pack('!6H', qid, 0x8400 | rd, 1, 1, 0, 0)
        return header + question + rr, name
    rcode = 0 if known else 5  # NODATA for other record types, else REFUSED
    header = struct.pack('!6H', qid, 0x8000 | (0x0400 if known else 0) | rd | rcode, 1, 0, 0, 0)
    return header + question, name if known else None


class _DnsUdp(asyncio.DatagramProtocol):
    def __init__(self, service):
        self.service = service
        self.transport: Any = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        out = self.service.handle(data, addr[0])
        if out is not None:
            self.transport.sendto(out, addr)


MAX_DNS_TCP = 8
MAX_CLOCK = 8  # concurrent clock connections
SOURCE_RATE, SOURCE_BURST = 2.0, 10.0  # per LAN client (the device asks a few names at boot)
MAX_SOURCES = 64
_METHOD = re.compile(r'[A-Z]{1,8}')


class LocalServices:
    """Lifecycle owned by the HA config entry. Failures are reported, not hidden."""

    def __init__(
        self,
        host: str,
        *,
        dns: bool,
        clock: bool,
        clients: Iterable[str] = (),
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        dns_port: int = 53,
        clock_port: int = 80,
        rate_per_second: int = 50,
    ):
        self.host, self.dns_enabled, self.clock_enabled = lan_ipv4(host, allow_loopback=True), dns, clock
        self.clients = frozenset(str(ipaddress.ip_address(c)) for c in clients)
        self.now, self.dns_port, self.clock_port = now, dns_port, clock_port
        self.rate = rate_per_second
        # One budget per service: a flood on the clock port must not starve
        # the DNS answers the device needs (and the other way round).
        self._tokens = {'dns': float(rate_per_second), 'clock': float(rate_per_second)}
        self._stamp = {'dns': 0.0, 'clock': 0.0}
        self._servers: list = []
        self._tcp_open = 0  # concurrent DNS-over-TCP connections
        self._clock_open = 0  # concurrent clock (HTTP) connections
        self._sources: dict[str, tuple[float, float]] = {}  # client -> (tokens, stamp)
        self.status = {
            'dns_running': False,
            'clock_running': False,
            'dns_error': False,
            'clock_error': False,
            'dns_queries': 0,
            'dns_unknown_queries': 0,
            'clock_requests': 0,
            'clock_host_requests': 0,
        }
        self.last_names: dict[str, str] = {}
        self.last_clock_request: str | None = None

    def _allow(self, kind: str = 'dns') -> bool:
        now = asyncio.get_running_loop().time()
        tokens = min(self.rate, self._tokens[kind] + (now - self._stamp[kind]) * self.rate)
        self._stamp[kind] = now
        if tokens < 1:
            self._tokens[kind] = tokens
            return False
        self._tokens[kind] = tokens - 1
        return True

    def _allow_source(self, client: str) -> bool:
        """Per-client bucket (2/s, burst 10): one LAN host cannot use up the
        shared budget and starve the device."""
        now = asyncio.get_running_loop().time()
        tokens, stamp = self._sources.get(client, (SOURCE_BURST, now))
        tokens = min(SOURCE_BURST, tokens + (now - stamp) * SOURCE_RATE)
        if len(self._sources) >= MAX_SOURCES and client not in self._sources:
            self._sources.pop(next(iter(self._sources)))
        self._sources[client] = (tokens - 1 if tokens >= 1 else tokens, now)
        return tokens >= 1

    def handle(self, data: bytes, client: str) -> bytes | None:
        # The configured device is never rate limited: a flood spoofing its address
        # must not starve its real queries (answers only go back to the device).
        if not _client_ok(client, self.clients) or (
            client not in self.clients and (not self._allow_source(client) or not self._allow())
        ):
            return None
        result = dns_answer(data, self.host)
        if result is None:
            return None
        response, name = result
        self.status['dns_queries'] += 1
        if name is None:
            self.status['dns_unknown_queries'] += 1
        else:
            self.last_names[name] = utc_body(self.now()).decode()
        return response

    async def _dns_tcp(self, reader, writer):
        self._tcp_open += 1
        try:
            peer = writer.get_extra_info('peername')
            client = peer[0] if peer else ''
            # Refuse before reading anything: idle connections from a LAN host
            # must not pile up (the device itself uses UDP).
            if self._tcp_open > MAX_DNS_TCP or not _client_ok(client, self.clients):
                return
            n = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), 2), 'big')
            if n > MAX_QUERY:
                return
            out = self.handle(await asyncio.wait_for(reader.readexactly(n), 2), client)
            if out is not None:
                writer.write(len(out).to_bytes(2, 'big') + out)
                await asyncio.wait_for(writer.drain(), 3)
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            self._tcp_open -= 1
            writer.close()

    async def _clock(self, reader, writer):
        self._clock_open += 1
        try:
            peer = writer.get_extra_info('peername')
            if (
                self._clock_open > MAX_CLOCK
                or not peer
                or not _client_ok(peer[0], self.clients)
                or not self._allow_source(peer[0])
                or not self._allow('clock')
            ):
                return
            raw = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 3)
            if len(raw) > 4096:
                return
            lines = raw.decode('ascii').split('\r\n')
            parts = lines[0].split()
            host = next(
                (x.split(':', 1)[1].strip().split(':')[0].lower() for x in lines[1:] if x.lower().startswith('host:')),
                '',
            )
            # The real server (Express) answers GET/HEAD on every path and Host
            # header with the time and only rejects other methods; the request
            # the firmware sends is not known exactly, so mirror that behaviour.
            if len(parts) != 3 or not parts[2].startswith('HTTP/') or not _METHOD.fullmatch(parts[0]):
                return
            # The path is logged only for the expected name or an allow-listed
            # device; for anyone else just the method (no foreign data in logs).
            trusted = host == CLOCK_HOST or bool(self.clients)
            path = ''.join(c for c in parts[1][:64] if c.isprintable()) if trusted else '…'
            request = ' '.join((parts[0], path))
            if request != self.last_clock_request:
                # Any LAN client can reach this port: only the first request is
                # logged at info level, later changes at debug.
                (_LOGGER.info if self.last_clock_request is None else _LOGGER.debug)(
                    'Cosa Local clock request: %s (host %s)', request, 'clock' if host == CLOCK_HOST else 'other'
                )
                self.last_clock_request = request
            if parts[0] not in ('GET', 'HEAD'):
                writer.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                return
            now = self.now()
            body = utc_body(now)
            head = (
                f'HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body)}\r\n'
                f'Date: {formatdate(now.timestamp(), usegmt=True)}\r\nConnection: close\r\n\r\n'
            ).encode()
            writer.write(head if parts[0] == 'HEAD' else head + body)
            await asyncio.wait_for(writer.drain(), 3)
            self.status['clock_requests'] += 1
            if host == CLOCK_HOST:
                self.status['clock_host_requests'] += 1
        except (
            OSError,
            UnicodeError,
            ValueError,
            asyncio.TimeoutError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            pass
        finally:
            self._clock_open -= 1
            writer.close()

    async def start(self) -> dict:
        loop = asyncio.get_running_loop()
        self._stamp = dict.fromkeys(self._stamp, loop.time())
        if self.dns_enabled:
            try:
                udp, _ = await loop.create_datagram_endpoint(
                    lambda: _DnsUdp(self), local_addr=(self.host, self.dns_port)
                )
                self._servers.append(udp)
                tcp = await asyncio.start_server(self._dns_tcp, self.host, self.dns_port, limit=MAX_QUERY + 2)
                self._servers.append(tcp)
                self.status['dns_running'] = True
            except OSError:
                self.status['dns_error'] = True
                _LOGGER.error('Cosa Local DNS port %s on the selected HA address is unavailable', self.dns_port)
        if self.clock_enabled:
            try:
                srv = await asyncio.start_server(self._clock, self.host, self.clock_port, limit=4096)
                self._servers.append(srv)
                self.status['clock_running'] = True
            except OSError:
                self.status['clock_error'] = True
                _LOGGER.error('Cosa Local clock port %s on the selected HA address is unavailable', self.clock_port)
        return dict(self.status)

    async def close(self) -> None:
        for server in self._servers:
            server.close()
            if hasattr(server, 'wait_closed'):
                try:
                    await asyncio.wait_for(server.wait_closed(), 2)
                except (asyncio.TimeoutError, OSError):
                    pass
        self._servers.clear()
        self.status['dns_running'] = self.status['clock_running'] = False
