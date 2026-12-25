"""Bounded MQTT 3.1.1 subset used by the Cosa device. No general broker."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import math
import struct
from typing import Any

MAX_PACKET = 16384
MAX_STRING = 512
MAX_JSON_DEPTH = 12
MAX_JSON_NODES = 2048


class WireError(ValueError):
    """Fixed error categories only: never include peer-supplied bytes."""


def length_bytes(n: int) -> bytes:
    if type(n) is not int or not 0 <= n <= MAX_PACKET:
        raise WireError('packet size')
    out = bytearray()
    while True:
        digit, n = n % 128, n // 128
        out.append(digit | (128 if n else 0))
        if not n:
            return bytes(out)


def packet(head: int, body: bytes = b'') -> bytes:
    return bytes([head]) + length_bytes(len(body)) + body


async def read_packet(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    head = (await reader.readexactly(1))[0]
    length, multiplier, encoded = 0, 1, bytearray()
    for _ in range(4):
        digit = (await reader.readexactly(1))[0]
        encoded.append(digit)
        length += (digit & 127) * multiplier
        if length > MAX_PACKET:
            raise WireError('packet size')
        if not digit & 128:
            if bytes(encoded) != length_bytes(length):
                raise WireError('noncanonical length')
            return head, await reader.readexactly(length)
        multiplier *= 128
    raise WireError('malformed length')


def utf8(data: bytes) -> str:
    try:
        text = data.decode('utf-8', errors='strict')
    except UnicodeError:
        raise WireError('invalid string') from None
    if any(
        ord(c) < 32 or 127 <= ord(c) <= 159 or 0xFDD0 <= ord(c) <= 0xFDEF or ord(c) & 0xFFFF in (0xFFFE, 0xFFFF)
        for c in text
    ):
        raise WireError('invalid string')
    return text


def field_bytes(data: bytes) -> bytes:
    if len(data) > MAX_STRING:
        raise WireError('field size')
    return struct.pack('!H', len(data)) + data


def text_field(text: str) -> bytes:
    data = text.encode('utf-8')
    utf8(data)
    return field_bytes(data)


class Fields:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if n < 0 or self.pos + n > len(self.data):
            raise WireError('truncated field')
        out = self.data[self.pos : self.pos + n]
        self.pos += n
        return out

    def byte(self) -> int:
        return self.take(1)[0]

    def word(self) -> int:
        return struct.unpack('!H', self.take(2))[0]

    def binary(self) -> bytes:
        size = self.word()
        if size > MAX_STRING:
            raise WireError('field size')
        return self.take(size)

    def text(self) -> str:
        return utf8(self.binary())

    def rest(self) -> bytes:
        return self.take(len(self.data) - self.pos)

    def done(self) -> bool:
        return self.pos == len(self.data)


@dataclass(frozen=True, repr=False)
class Connect:
    client_id: str
    username: str | None = field(repr=False)
    password: bytes | None = field(repr=False)
    keepalive: int


def parse_connect(head: int, body: bytes) -> Connect:
    if head != 0x10:
        raise WireError('expected CONNECT')
    f = Fields(body)
    if f.text() != 'MQTT' or f.byte() != 4:
        raise WireError('unsupported protocol')
    flags = f.byte()
    # Clean session only; no will, retained state, or persistent sessions.
    if flags & 0x3F != 2 or (flags & 0x40 and not flags & 0x80):
        raise WireError('unsupported CONNECT flags')
    keepalive = f.word()
    cid = f.text()
    if not cid or len(cid) > 128:
        raise WireError('client id')
    user = f.text() if flags & 0x80 else None
    password = f.binary() if flags & 0x40 else None
    if not f.done():
        raise WireError('trailing CONNECT bytes')
    return Connect(cid, user, password, keepalive)


def parse_subscribe(head: int, body: bytes) -> tuple[int, list[tuple[str, int]]]:
    if head != 0x82:
        raise WireError('unsupported SUBSCRIBE flags')
    f = Fields(body)
    pid = f.word()
    result: list[tuple[str, int]] = []
    if not pid:
        raise WireError('packet identifier')
    while not f.done():
        topic, qos = f.text(), f.byte()
        if not topic or qos > 2 or len(result) >= 8 or any(t == topic for t, _ in result):
            raise WireError('invalid subscription')
        result.append((topic, qos))
    if not result:
        raise WireError('empty subscription')
    return pid, result


def parse_publish(head: int, body: bytes) -> tuple[str, bytes]:
    # Only observed QoS0, non-retained, non-DUP publications are accepted.
    if head != 0x30:
        raise WireError('unsupported PUBLISH flags')
    f = Fields(body)
    topic = f.text()
    if not topic or '+' in topic or '#' in topic:
        raise WireError('invalid publication topic')
    return topic, f.rest()


def publish_packet(topic: str, payload: bytes) -> bytes:
    if not topic or '+' in topic or '#' in topic:
        raise WireError('invalid publication topic')
    return packet(0x30, text_field(topic) + payload)


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = {}
    for key, value in pairs:
        if key in out:
            raise WireError('duplicate JSON key')
        out[key] = value
    return out


def _constant(_: str) -> None:
    raise WireError('nonfinite JSON')


def decode_json(raw: bytes) -> dict[str, Any]:
    if not isinstance(raw, bytes) or len(raw) > MAX_PACKET:
        raise WireError('JSON size')
    try:
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        raise WireError('invalid JSON') from None
    if not isinstance(obj, dict):
        raise WireError('JSON object required')
    # Limit both size and nesting of decoded data; reject escaped surrogate chars.
    work = [(obj, 0)]
    count = 0
    while work:
        value, depth = work.pop()
        count += 1
        if count > MAX_JSON_NODES or depth > MAX_JSON_DEPTH:
            raise WireError('JSON complexity')
        if isinstance(value, dict):
            work.extend((v, depth + 1) for v in value.values())
            work.extend((k, depth + 1) for k in value)
        elif isinstance(value, list):
            work.extend((v, depth + 1) for v in value)
        elif isinstance(value, float) and not math.isfinite(value):
            raise WireError('nonfinite JSON')
        elif isinstance(value, str) and any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise WireError('invalid JSON string')
    return obj
