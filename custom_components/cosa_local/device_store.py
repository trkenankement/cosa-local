"""Private per-entry device files in ``.storage/cosa_local/<random>/`` (0600).

device.json  identity, HA address, peer digest, services, startup template
state.json   device's own last reported settings (re-stated on reconnect)
server.pem / server.key  generated TLS identity

No Wi-Fi password, device secret or raw MQTT credential is ever written.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import ssl
from typing import Any

from .certs import generate
from .protocol_core import protocol as p
from .protocol_core.addresses import is_lan_ipv4
from .protocol_core.private_files import open_private_dir, open_private_file, read_private_file, write_atomic
from .protocol_core.transport import PeerAuth, server_context

_LOGGER = logging.getLogger(__name__)
FORMAT = 3
MAX_FILE = 256 * 1024
MAX_TLS_FILE = 64 * 1024


class StoreError(ValueError):
    """Generic error without private content."""


def _dir_fd(path: Path) -> int:
    return open_private_dir(path, error=StoreError)


def write_private(directory: Path, name: str, data: bytes) -> None:
    if not re.fullmatch(r'[a-z_]+\.(json|pem|key)', name) or len(data) > MAX_FILE:
        raise StoreError('invalid private file')
    dfd = _dir_fd(directory)
    try:
        write_atomic(dfd, name, data)
    finally:
        os.close(dfd)


def read_private(directory: Path, name: str) -> bytes | None:
    dfd = _dir_fd(directory)
    try:
        try:
            return read_private_file(
                dfd, name, limit=MAX_FILE, error=StoreError, message='private file permissions invalid'
            )
        except FileNotFoundError:
            return None
    finally:
        os.close(dfd)


def _json(obj: Any) -> bytes:
    return (json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False, sort_keys=True) + '\n').encode()


def validate_profile(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict) or obj.get('format') != FORMAT:
        raise StoreError('unsupported device profile')
    try:
        p.DeviceIdentity(**obj['template']['identity'])
        host = str(ipaddress.IPv4Address(obj['host']))
    except (KeyError, TypeError, ValueError):
        raise StoreError('invalid device profile') from None
    if not is_lan_ipv4(host, allow_loopback=True) or type(obj.get('port')) is not int or not 1 <= obj['port'] <= 65535:
        raise StoreError('invalid listener address')
    peer = obj.get('peer')
    if peer is not None and (
        not isinstance(peer, dict)
        or not isinstance(peer.get('client_id'), str)
        or not 1 <= len(peer['client_id']) <= 128
        or not re.fullmatch(r'[0-9a-f]{64}', str(peer.get('credential_pbkdf2_sha256')))
        or not re.fullmatch(r'[0-9a-f]{64}', str(peer.get('credential_salt')))
    ):
        raise StoreError('invalid peer enrollment')
    if 'pairing_required' in obj and (obj['pairing_required'] is not True or peer is not None):
        raise StoreError('invalid peer enrollment')
    services = obj.get('services')
    if (
        not isinstance(services, dict)
        or type(services.get('dns')) is not bool
        or type(services.get('clock')) is not bool
        or not isinstance(services.get('clients'), list)
    ):
        raise StoreError('invalid service settings')
    try:
        for client in services['clients']:
            ipaddress.IPv4Address(client)
    except (TypeError, ValueError):
        raise StoreError('invalid service settings') from None
    return obj


class DeviceStore:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def create(
        self,
        template: dict,
        host: str,
        *,
        port: int = 8883,
        dns: bool = False,
        clock: bool = False,
        clients: list[str] | None = None,
    ) -> dict:
        cert, key = generate(host)
        write_private(self.directory, 'server.key', key)
        write_private(self.directory, 'server.pem', cert)
        profile = validate_profile(
            {
                'format': FORMAT,
                'host': host,
                'port': port,
                'peer': None,
                'services': {'dns': dns, 'clock': clock, 'clients': list(clients or [])},
                'template': template,
            }
        )
        write_private(self.directory, 'device.json', _json(profile))
        return profile

    def change_host(self, host: str) -> dict:
        """New HA listen address: a new TLS certificate for it, then the profile.

        The certificate's subject alternative name carries the HA address, so
        it is regenerated together with the stored host. The device and the
        pairing stay as they are; the caller reloads the entry.
        """
        profile = self.load()
        profile['host'] = host
        validate_profile(profile)  # refuse before anything is written
        cert, key = generate(host)
        write_private(self.directory, 'server.key', key)
        write_private(self.directory, 'server.pem', cert)
        self.save(profile)
        return profile

    def load(self) -> dict:
        raw = read_private(self.directory, 'device.json')
        if raw is None:
            raise StoreError('device profile missing')
        try:
            profile = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise StoreError('device profile corrupt') from None
        peer = profile.get('peer') if isinstance(profile, dict) else None
        if isinstance(peer, dict) and 'credential_digest_sha256' in peer and 'credential_pbkdf2_sha256' not in peer:
            # Drop the old verifier without opening an unattended pairing window.
            profile['peer'] = None
            profile['pairing_required'] = True
            self.save(profile)
            _LOGGER.warning('Cosa Local: pair the device again to finish the security update')
            return profile
        return validate_profile(profile)

    def save(self, profile: dict) -> None:
        write_private(self.directory, 'device.json', _json(validate_profile(profile)))

    def load_state(self) -> dict | None:
        raw = read_private(self.directory, 'state.json')
        if raw is None:
            return None
        try:
            obj = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            obj = None
        if not isinstance(obj, dict):
            # Never silent: without it the next startup message falls back to the
            # setup-time values in the template instead of the device's own settings.
            _LOGGER.warning(
                'Cosa Local: the stored device settings are unreadable; '
                'the startup message uses the setup-time values until the device reports its own'
            )
            return None
        return obj

    def save_state(self, state: dict) -> None:
        write_private(self.directory, 'state.json', _json(state))

    def _load_tls(self) -> ssl.SSLContext:
        dfd = _dir_fd(self.directory)
        fds = []
        try:
            for name in ('server.pem', 'server.key'):
                fds.append(
                    open_private_file(
                        dfd, name, limit=MAX_TLS_FILE, error=StoreError, message='TLS file permissions invalid'
                    )
                )
            return server_context(f'/proc/self/fd/{fds[0]}', f'/proc/self/fd/{fds[1]}')
        finally:
            for fd in fds:
                os.close(fd)
            os.close(dfd)

    def tls_context(self) -> ssl.SSLContext:
        # TLS settings the device firmware is known to accept.
        try:
            context = self._load_tls()
        except ssl.SSLError:
            # A certificate and key that do not belong together (an interrupted host
            # change) would otherwise keep the entry retrying forever. The certificate
            # only carries the HA address, so a new pair for the stored host is safe.
            _LOGGER.warning('Cosa Local: the TLS certificate and key did not match; created a new pair')
            cert, key = generate(self.load()['host'])
            write_private(self.directory, 'server.key', key)
            write_private(self.directory, 'server.pem', cert)
            context = self._load_tls()
        context.maximum_version = ssl.TLSVersion.TLSv1_2
        context.set_ciphers('ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384')
        return context

    @staticmethod
    def peer_auth(profile: dict) -> PeerAuth | None:
        peer = profile.get('peer')
        if not peer:
            return None
        return PeerAuth(
            peer['client_id'],
            credential_digest=bytes.fromhex(peer['credential_pbkdf2_sha256']),
            credentials_salt=bytes.fromhex(peer['credential_salt']),
        )
