"""Espressif ESPTouch (SmartConfig v1) sender, pure Python, LAN only.

This is the same Wi-Fi provisioning step that the vendor Android app performs
with ``RNEsptouchModule.startSmartConfig(password, 1)`` (classic Espressif
``EsptouchTask``, broadcast mode). The encoding follows Espressif's public
reference implementation (EsptouchForAndroid ``GuideCode``/``DatumCode``/
``DataCode``/``CRC8``): information is carried only in UDP payload *lengths*
sent to 255.255.255.255:7001; the device answers to port 18266 of the sender
address embedded in the datum code.

No internet access, no vendor server, no credential is stored or logged.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import ipaddress
import re
import socket
from time import monotonic

from .addresses import is_lan_ipv4, lan_ipv4

TARGET_PORT = 7001
LISTEN_PORT = 18266
GUIDE_CODE = (515, 514, 513, 512)
EXTRA_LEN = 40
EXTRA_HEAD_LEN = 5
ONE_DATA_LEN = 3
INTERVAL = 0.008
GUIDE_TIMEOUT = 2.0
TOTAL_CODE_TIMEOUT = 6.0


def _crc8_table() -> tuple[int, ...]:
    table = []
    for dividend in range(256):
        rem = dividend
        for _ in range(8):
            rem = (rem >> 1) ^ 0x8C if rem & 1 else rem >> 1
        table.append(rem)
    return tuple(table)


_CRC_TABLE = _crc8_table()


def crc8(data: bytes | bytearray | list[int], value: int = 0) -> int:
    """Dallas/Maxim CRC-8 (poly 0x8C reflected, init 0), as in ESPTouch."""
    for byte in data:
        value = _CRC_TABLE[(byte ^ value) & 0xFF]
    return value & 0xFF


def _data_code(u8: int, index: int) -> tuple[int, int, int]:
    """One DataCode -> three UDP lengths (each a 16-bit value + EXTRA_LEN)."""
    if not 0 <= u8 <= 255 or not 0 <= index <= 255:
        raise ValueError('ESPTouch value out of range')
    crc = crc8([u8, index])
    data_high, data_low = u8 >> 4, u8 & 0x0F
    crc_high, crc_low = crc >> 4, crc & 0x0F
    first = (crc_high << 4) | data_high
    third = (crc_low << 4) | data_low
    second = 0x100 | index
    return (first + EXTRA_LEN, second + EXTRA_LEN, third + EXTRA_LEN)


def _parse_bssid(bssid: str) -> bytes:
    if not isinstance(bssid, str) or not re.fullmatch(r'[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}', bssid.strip()):
        raise ValueError('BSSID must look like aa:bb:cc:dd:ee:ff')
    return bytes(int(x, 16) for x in re.split('[:-]', bssid.strip()))


def datum_lengths(ssid: bytes, bssid: bytes, password: bytes, sender_ip: str) -> list[int]:
    """Datum code as UDP payload lengths, ordered exactly like the reference."""
    if not isinstance(ssid, (bytes, bytearray)) or not 1 <= len(ssid) <= 32:
        raise ValueError('SSID must be 1-32 bytes')
    if not isinstance(password, (bytes, bytearray)) or len(password) > 64:
        raise ValueError('Wi-Fi password must be at most 64 bytes')
    if len(bssid) != 6:
        raise ValueError('BSSID must be 6 bytes')
    ip = ipaddress.IPv4Address(sender_ip).packed
    total_len = EXTRA_HEAD_LEN + len(ip) + len(password) + len(ssid)
    if total_len > 255:
        raise ValueError('SSID and password too long')
    codes: list[tuple[int, int]] = []
    xor = 0
    for value, index in ((total_len, 0), (len(password), 1), (crc8(ssid), 2), (crc8(bssid), 3)):
        codes.append((value, index))
        xor ^= value
    offset = EXTRA_HEAD_LEN
    for i, byte in enumerate(bytes(ip) + bytes(password) + bytes(ssid)):
        codes.append((byte, offset + i))
        xor ^= byte
    codes.insert(4, (xor, 4))
    insert_at = EXTRA_HEAD_LEN
    for i, byte in enumerate(bssid):
        code = (byte, total_len + i)
        if insert_at >= len(codes):
            codes.append(code)
        else:
            codes.insert(insert_at, code)
        insert_at += 4
    out: list[int] = []
    for value, index in codes:
        out.extend(_data_code(value, index))
    return out


@dataclass(frozen=True)
class EsptouchResult:
    ip: str
    mac: str


def parse_reply(packet: bytes, ssid: bytes, password: bytes) -> EsptouchResult | None:
    """Device reply: [len(ssid)+len(password)+9] + 6 byte MAC + 4 byte IPv4."""
    if len(packet) != 11 or packet[0] != (len(ssid) + len(password) + 9) & 0xFF:
        return None
    ip = ipaddress.IPv4Address(packet[7:11])
    if not is_lan_ipv4(ip, allow_loopback=True):
        return None
    return EsptouchResult(str(ip), ':'.join(f'{b:02x}' for b in packet[1:7]))


CONFLICT_WINDOW = 5.0  # a spoofed early reply must still lose to the real device's answer


class MultipleAnswersError(ValueError):
    """More than one LAN host answered the Wi-Fi setup: none of them is trusted."""


class _Reply(asyncio.DatagramProtocol):
    def __init__(self, ssid, password):
        self.ssid, self.password = ssid, password
        self.result: asyncio.Future = asyncio.get_running_loop().create_future()
        self.seen: set = set()  # every distinct (ip, mac) that answered

    def datagram_received(self, data, addr):
        try:
            res = parse_reply(data, self.ssid, self.password)
        except ValueError:
            res = None
        if res is None or res.ip != addr[0]:
            return
        self.seen.add((res.ip, res.mac))
        if not self.result.done():
            self.result.set_result(res)


async def provision(
    ssid: str,
    password: str,
    bssid: str,
    local_ip: str,
    *,
    timeout: float = 60.0,
    broadcast: str = '255.255.255.255',
    target_port: int = TARGET_PORT,
    listen_port: int = LISTEN_PORT,
) -> EsptouchResult | None:
    """Send ESPTouch until one device answers or the timeout elapses.

    ``local_ip`` must be this host's private IPv4 on the same LAN as the Wi-Fi
    access point; the device replies to it. Returns None on timeout.
    """
    lan_ipv4(local_ip, allow_loopback=True)
    if not 5 <= timeout <= 120:
        raise ValueError('timeout must be 5-120 s')
    ssid_b, pwd_b = ssid.encode('utf-8'), password.encode('utf-8')
    datum = datum_lengths(ssid_b, _parse_bssid(bssid), pwd_b, local_ip)
    loop = asyncio.get_running_loop()
    reply = _Reply(ssid_b, pwd_b)
    del pwd_b
    rx_transport, rx = await loop.create_datagram_endpoint(lambda: reply, local_addr=(local_ip, listen_port))
    try:
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        rx_transport.close()
        raise
    try:
        tx.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        tx.bind((local_ip, 0))
        tx.setblocking(False)
        start = monotonic()
        last_guide = start - TOTAL_CODE_TIMEOUT
        index = 0
        filler = b'1' * 1600

        async def send(length):
            try:
                await loop.sock_sendto(tx, filler[:length], (broadcast, target_port))
            except OSError:
                pass
            await asyncio.sleep(INTERVAL)

        while not rx.result.done() and monotonic() - start < timeout:
            now = monotonic()
            if now - last_guide >= TOTAL_CODE_TIMEOUT:
                while not rx.result.done() and monotonic() - now < GUIDE_TIMEOUT:
                    for length in GUIDE_CODE:
                        await send(length)
                last_guide = now
            else:
                for length in datum[index : index + ONE_DATA_LEN]:
                    await send(length)
                index = (index + ONE_DATA_LEN) % len(datum)
        if rx.result.done():
            # Any LAN host can send a well-formed reply. Keep listening briefly:
            # if a second, different answer arrives, trust neither.
            await asyncio.sleep(CONFLICT_WINDOW)
            if len(rx.seen) > 1:
                raise MultipleAnswersError('more than one device answered ESPTouch')
            return rx.result.result()
        return None
    finally:
        tx.close()
        rx_transport.close()
        rx.password = b''
