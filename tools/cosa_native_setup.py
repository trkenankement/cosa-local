#!/usr/bin/env python3
"""Fallback: point a Cosa at Home Assistant from any PC on the same Wi-Fi/LAN.

Same steps as the HA options menu "Point the device to Home Assistant":
ESPTouch (Wi-Fi details) then GET http://<device>/configure with apiUrl=https://<HA IP>.
Put the device in Wi-Fi setup mode first (press the Wi-Fi button on the boiler control unit, or P08 on the thermostat with adapter power).

  python3 tools/cosa_native_setup.py --ssid MyWifi --bssid aa:bb:cc:dd:ee:ff \
      --local-ip 192.168.0.20 --ha-ip 192.168.0.10 --endpoint <24-hex endpoint id>

The Wi-Fi password is read interactively and never written anywhere.
"""

import argparse
import asyncio
import getpass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'custom_components' / 'cosa_local'))
from protocol_core import esptouch, native_config  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ssid', required=True)
    ap.add_argument('--bssid', required=True, help='router 2.4 GHz MAC')
    ap.add_argument('--local-ip', required=True, help='this PC LAN IPv4 (device replies here)')
    ap.add_argument('--ha-ip', required=True, help='Home Assistant LAN IPv4')
    ap.add_argument('--endpoint', required=True, help='endpoint id from the startup file')
    ap.add_argument('--device-ip', help='skip ESPTouch; only call /configure on this IP')
    ap.add_argument('--timeout', type=float, default=90)
    a = ap.parse_args()
    ip = a.device_ip
    if not ip:
        password = getpass.getpass('Wi-Fi password: ')
        print('ESPTouch sending… (device must blink in setup mode)')
        found = await esptouch.provision(a.ssid, password, a.bssid, a.local_ip, timeout=a.timeout)
        del password
        if found is None:
            print('No device answered.')
            return 1
        ip = found.ip
        print(f'Device answered from {ip} ({found.mac}).')
    ok = await native_config.configure(ip, a.endpoint, a.ha_ip)
    print('Device accepted the HA address.' if ok else '/configure not confirmed.')
    return 0 if ok else 2


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
