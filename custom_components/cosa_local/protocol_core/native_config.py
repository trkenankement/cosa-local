"""Local ``/configure`` call that the vendor app sends right after ESPTouch.

Static analysis of the Android app 5.112.0 (Hermes function ``configureEspTouch``)
shows: ``GET http://<device-ip>/configure`` with query ``endpoint=<endpoint id>``
and ``apiUrl=<mqtt.baseUrl>`` (production value ``https://kiwi-iot.cosa.com.tr``),
5 s timeout, up to 5 attempts 1.5 s apart, success when JSON ``ok`` is truthy.
Here ``apiUrl`` points to the Home Assistant host instead. Private IPv4 only.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
from urllib.parse import urlencode

ATTEMPTS = 5
RETRY_DELAY = 1.5
TIMEOUT = 5.0
MAX_RESPONSE = 8192


def _private(host: str) -> str:
    ip = ipaddress.IPv4Address(host)
    if not ip.is_private or ip.is_link_local:
        raise ValueError('private LAN IPv4 required')
    return str(ip)


def api_url(ha_host: str) -> str:
    return 'https://' + _private(ha_host)


def request_bytes(device_ip: str, endpoint: str, url: str) -> bytes:
    if not re.fullmatch(r'[0-9a-f]{24}', endpoint or ''):
        raise ValueError('invalid endpoint id')
    if not re.fullmatch(r'https://[0-9.]{7,15}(:[0-9]{1,5})?', url):
        raise ValueError('apiUrl must be https://<private IPv4>')
    query = urlencode({'endpoint': endpoint, 'apiUrl': url})
    return (f'GET /configure?{query} HTTP/1.1\r\nHost: {_private(device_ip)}\r\n'
            'Accept: application/json, text/plain, */*\r\nConnection: close\r\n\r\n').encode('ascii')


def parse_response(raw: bytes) -> bool:
    head, _, body = raw.partition(b'\r\n\r\n')
    status = head.split(b'\r\n', 1)[0].split()
    if len(status) < 2 or status[1] != b'200':
        return False
    if b'chunked' in head.lower():
        # Minimal de-chunking for a tiny JSON body.
        out, rest = b'', body
        while rest:
            size_line, _, rest = rest.partition(b'\r\n')
            try:
                size = int(size_line.split(b';')[0], 16)
            except ValueError:
                return False
            if size == 0:
                break
            out, rest = out + rest[:size], rest[size + 2:]
        body = out
    try:
        data = json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    return isinstance(data, dict) and bool(data.get('ok'))


async def _attempt(device_ip: str, request: bytes, port: int) -> bool:
    reader, writer = await asyncio.wait_for(asyncio.open_connection(device_ip, port), TIMEOUT)
    try:
        writer.write(request)
        await asyncio.wait_for(writer.drain(), TIMEOUT)
        raw = b''
        while len(raw) <= MAX_RESPONSE:
            chunk = await asyncio.wait_for(reader.read(1024), TIMEOUT)
            if not chunk:
                break
            raw += chunk
        return parse_response(raw[:MAX_RESPONSE])
    finally:
        writer.close()


async def configure(device_ip: str, endpoint: str, ha_host: str, *, port: int = 80,
                    attempts: int = ATTEMPTS, delay: float = RETRY_DELAY) -> bool:
    """Point the device's server address at Home Assistant. True on ``ok``."""
    request = request_bytes(device_ip, endpoint, api_url(ha_host))
    for attempt in range(attempts):
        try:
            if await _attempt(_private(device_ip), request, port):
                return True
        except (OSError, asyncio.TimeoutError, ValueError):
            pass
        if attempt + 1 < attempts:
            await asyncio.sleep(delay)
    return False


async def port_open(device_ip: str, port: int = 80, timeout: float = 1.5) -> bool:
    try:
        _r, w = await asyncio.wait_for(asyncio.open_connection(_private(device_ip), port), timeout)
    except (OSError, asyncio.TimeoutError):
        return False
    w.close()
    return True
