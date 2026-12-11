"""Private per-entry device files in ``.storage/cosa_local/<random>/`` (0600).

device.json  identity, HA address, peer digest, services, startup template
state.json   device's own last reported settings (re-stated on reconnect)
server.pem / server.key  generated TLS identity

No Wi-Fi password, device secret or raw MQTT credential is ever written.
"""
from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
from typing import Any

from .protocol_core import protocol as p
from .protocol_core.addresses import is_lan_ipv4
from .protocol_core.transport import PeerAuth, server_context

FORMAT = 3
MAX_FILE = 256 * 1024


class StoreError(ValueError):
    """Generic error without private content."""


def _dir_fd(path: Path) -> int:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        os.close(fd)
        raise StoreError('private storage directory required')
    return fd


def write_private(directory: Path, name: str, data: bytes) -> None:
    if not re.fullmatch(r'[a-z_]+\.(json|pem|key)', name) or len(data) > MAX_FILE:
        raise StoreError('invalid private file')
    dfd = _dir_fd(directory)
    tmp = '.tmp-' + secrets.token_hex(8)
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        os.fsync(dfd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        raise
    finally:
        os.close(dfd)


def read_private(directory: Path, name: str) -> bytes | None:
    dfd = _dir_fd(directory)
    try:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, 'rb') as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
                raise StoreError('private file permissions invalid')
            raw = file.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise StoreError('private file too large')
        return raw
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
    if peer is not None and (not isinstance(peer, dict) or not isinstance(peer.get('client_id'), str)
                             or not re.fullmatch(r'[0-9a-f]{64}', str(peer.get('credential_digest_sha256')))
                             or ('credential_salt' in peer and not re.fullmatch(r'[0-9a-f]{64}', str(peer['credential_salt'])))):
        raise StoreError('invalid peer enrollment')
    services = obj.get('services')
    if (not isinstance(services, dict) or type(services.get('dns')) is not bool or type(services.get('clock')) is not bool
            or not isinstance(services.get('clients'), list)):
        raise StoreError('invalid service settings')
    for client in services['clients']:
        ipaddress.IPv4Address(client)
    return obj


class DeviceStore:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)

    def create(self, template: dict, host: str, *, port: int = 8883, dns: bool = False, clock: bool = False,
               clients: list[str] | None = None) -> dict:
        from .certs import generate
        cert, key = generate(host)
        write_private(self.directory, 'server.key', key)
        write_private(self.directory, 'server.pem', cert)
        profile = validate_profile({'format': FORMAT, 'host': host, 'port': port, 'peer': None,
                                    'services': {'dns': dns, 'clock': clock, 'clients': list(clients or [])},
                                    'template': template})
        write_private(self.directory, 'device.json', _json(profile))
        return profile

    def load(self) -> dict:
        raw = read_private(self.directory, 'device.json')
        if raw is None:
            raise StoreError('device profile missing')
        try:
            return validate_profile(json.loads(raw))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise StoreError('device profile corrupt') from None

    def save(self, profile: dict) -> None:
        write_private(self.directory, 'device.json', _json(validate_profile(profile)))

    def load_state(self) -> dict | None:
        raw = read_private(self.directory, 'state.json')
        if raw is None:
            return None
        try:
            obj = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return obj if isinstance(obj, dict) else None

    def save_state(self, state: dict) -> None:
        write_private(self.directory, 'state.json', _json(state))

    def tls_context(self) -> ssl.SSLContext:
        # TLS settings the device firmware is known to accept.
        dfd = _dir_fd(self.directory)
        fds = []
        try:
            for name in ('server.pem', 'server.key'):
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
                fds.append(fd)
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise StoreError('TLS file permissions invalid')
            context = server_context(f'/proc/self/fd/{fds[0]}', f'/proc/self/fd/{fds[1]}')
        finally:
            for fd in fds:
                os.close(fd)
            os.close(dfd)
        context.maximum_version = ssl.TLSVersion.TLSv1_2
        context.set_ciphers('ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384')
        return context

    @staticmethod
    def peer_auth(profile: dict) -> PeerAuth | None:
        peer = profile.get('peer')
        if not peer:
            return None
        salt = peer.get('credential_salt')
        return PeerAuth(peer['client_id'], credentials_sha256=bytes.fromhex(peer['credential_digest_sha256']),
                        credentials_salt=bytes.fromhex(salt) if salt else None)
