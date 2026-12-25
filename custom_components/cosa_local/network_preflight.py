"""HA Core bind preflight and optional single-device TCP reachability probe."""

from __future__ import annotations

import errno
import socket

from .protocol_core.addresses import lan_ipv4


_SERVICES = (
    ('mqtt', socket.SOCK_STREAM, 8883),
    ('dns_udp', socket.SOCK_DGRAM, 53),
    ('dns_tcp', socket.SOCK_STREAM, 53),
    ('clock', socket.SOCK_STREAM, 80),
)
_ERRORS = {
    errno.EADDRINUSE: 'in_use',
    errno.EACCES: 'denied',
    errno.EPERM: 'denied',
    errno.EADDRNOTAVAIL: 'address_unavailable',
}


def _private_address(host: str) -> str:
    if not isinstance(host, str):
        raise ValueError('private IPv4 address required')
    return lan_ipv4(host)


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
                if name == 'mqtt':
                    # Same option as the MQTT listener: connections of a just
                    # removed entry in TIME_WAIT do not count as "in use",
                    # another listener on the port still does.
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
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
        return {
            errno.ECONNREFUSED: 'refused',
            errno.EHOSTUNREACH: 'unreachable',
            errno.ENETUNREACH: 'unreachable',
            errno.ETIMEDOUT: 'timeout',
        }.get(exc.errno, 'error')
    return 'tcp_open'
