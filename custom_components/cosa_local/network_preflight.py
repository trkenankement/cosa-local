"""HA Core bind preflight and optional single-device TCP reachability probe."""
from __future__ import annotations

import errno
import ipaddress
import socket


_PRIVATE = tuple(ipaddress.IPv4Network(x) for x in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
_SERVICES = (('mqtt', socket.SOCK_STREAM, 8883), ('dns_udp', socket.SOCK_DGRAM, 53),
             ('dns_tcp', socket.SOCK_STREAM, 53), ('clock', socket.SOCK_STREAM, 80))
_ERRORS = {errno.EADDRINUSE: 'in_use', errno.EACCES: 'denied', errno.EPERM: 'denied',
           errno.EADDRNOTAVAIL: 'address_unavailable'}


def _private_address(host: str) -> str:
    if not isinstance(host, str):
        raise ValueError('private IPv4 address required')
    addr = ipaddress.IPv4Address(host)
    if not any(addr in net for net in _PRIVATE):
        raise ValueError('private IPv4 address required')
    return str(addr)


def check_ports(host: str, device: str | None = None) -> dict[str, str]:
    """Test a supplied local address only; release each socket immediately.

    Bind results are point-in-time only, not reservations or remote reachability.
    An existing listener may be expected; UDP reuse is not enabled. An optional
    device address requests one separate TCP handshake, with no HTTP payload.
    """
    addr = _private_address(host)
    target = _private_address(device) if device is not None else None
    if target == addr:
        raise ValueError('HA and device addresses must differ')
    out = {}
    for name, kind, port in _SERVICES:
        try:
            with socket.socket(socket.AF_INET, kind) as sock:
                sock.bind((addr, port))
        except OSError as exc:
            out[name] = _ERRORS.get(exc.errno, 'error')
        else:
            out[name] = 'available'
    if target is not None:
        out['device_http'] = check_device_http(target)
    return out


def check_device_http(host: str) -> str:
    """One explicit private IPv4 TCP handshake; no HTTP or configure request."""
    addr = _private_address(host)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2.0)
            sock.connect((addr, 80))
    except (TimeoutError, socket.timeout):
        return 'timeout'
    except OSError as exc:
        return {errno.ECONNREFUSED: 'refused', errno.EHOSTUNREACH: 'unreachable',
                errno.ENETUNREACH: 'unreachable', errno.ETIMEDOUT: 'timeout'}.get(exc.errno, 'error')
    return 'tcp_open'
