"""One validator for the LAN IPv4 addresses this integration accepts.

Only RFC 1918 private ranges are LAN addresses here. Everything Python's
``ipaddress.is_private`` also counts as private but is not a home LAN is
rejected: 0.0.0.0/8 (unspecified), 255.255.255.255 (broadcast), 240.0.0.0/4
(reserved), 198.18.0.0/15 (benchmarking), 192.0.2.0/24, 198.51.100.0/24 and
203.0.113.0/24 (documentation), 169.254.0.0/16 (link-local), 224.0.0.0/4
(multicast) and 100.64.0.0/10. The carrier-grade NAT range 100.64.0.0/10 is
rejected on purpose: it is the ISP side of a router, never the address of a
Home Assistant host or a Cosa device on the home Wi-Fi.

Loopback (127.0.0.0/8) is rejected unless ``allow_loopback`` is set. The
protocol layer allows it so its servers can be tested on 127.0.0.1; addresses
a user types are always validated without it.
"""

from __future__ import annotations

import ipaddress
from typing import Any

_RFC1918 = tuple(ipaddress.IPv4Network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
_LOOPBACK = ipaddress.IPv4Network('127.0.0.0/8')


def is_lan_ipv4(value: Any, *, allow_loopback: bool = False) -> bool:
    """True for an RFC 1918 IPv4 address (or loopback when allowed)."""
    if isinstance(value, ipaddress.IPv4Address):
        ip = value
    elif isinstance(value, (str, bytes, int)) and not isinstance(value, bool):
        try:
            ip = ipaddress.IPv4Address(value)
        except ValueError:
            return False
    else:
        return False
    return any(ip in net for net in _RFC1918) or (allow_loopback and ip in _LOOPBACK)


def lan_ipv4(value: Any, *, allow_loopback: bool = False) -> str:
    """Canonical dotted form of a LAN IPv4 address; ValueError otherwise."""
    if isinstance(value, str):
        value = value.strip()
    if not is_lan_ipv4(value, allow_loopback=allow_loopback):
        raise ValueError('private LAN IPv4 required')
    return str(ipaddress.IPv4Address(value))
