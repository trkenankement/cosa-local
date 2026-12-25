"""Wi-Fi networks near Home Assistant, to spare the user looking up the BSSID.

Only Home Assistant OS (and Supervised) can scan, and only when the machine has
a Wi-Fi adapter. Everywhere else the list is empty and the user types the
address. The result stays in the open dialog; nothing is stored or logged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
import re
from typing import Any

SCAN_TIMEOUT = 10  # s; the dialog waits for it


@dataclass(frozen=True)
class Network:
    bssid: str
    name: str


def clean_bssid(text: str) -> str:
    """``aa:bb:cc:dd:ee:ff`` from the usual ways to write such an address."""
    digits = re.sub(r'[\s:.\-]', '', text).lower()
    if not re.fullmatch(r'[0-9a-f]{12}', digits):
        raise ValueError('not a BSSID')
    return ':'.join(digits[i : i + 2] for i in range(0, 12, 2))


def usable_networks(access_points: Iterable[Any]) -> list[Network]:
    """Named 2.4 GHz networks, strongest first; Cosa has no 5 GHz radio."""
    found: dict[str, Network] = {}
    for point in sorted(access_points, key=lambda point: -point.signal):
        if point.ssid and 2400 <= point.frequency < 2500:
            bssid = clean_bssid(point.mac)
            found.setdefault(bssid, Network(bssid, point.ssid))
    return list(found.values())


async def nearby_networks(hass) -> list[Network]:
    """What the Wi-Fi adapter of the Home Assistant machine sees, or nothing."""
    from homeassistant.helpers.hassio import is_hassio

    if not is_hassio(hass):
        return []
    try:
        from homeassistant.components.hassio import get_supervisor_client

        network = get_supervisor_client(hass).network
        points = []
        async with asyncio.timeout(SCAN_TIMEOUT):
            for interface in (await network.info()).interfaces:
                if interface.type == 'wireless':
                    points += await network.access_points(interface.interface)
        return usable_networks(points)
    except Exception:  # a convenience only: any failure means typing the address
        return []
