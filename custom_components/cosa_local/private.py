"""Private file enrollment and entry-bound pending storage. No credential logging."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import uuid
from dataclasses import dataclass, field

from .protocol_core import mqtt_wire as wire
from .protocol_core import protocol as p
from .protocol_core.private_files import (
    open_private_dir,
    open_private_file,
    private_tree_state,
    read_private_file,
    repair_private_tree,
)
from .protocol_core.transport import LocalMQTT, PeerAuth, StartupPlan, server_context


class EnrollmentError(ValueError):
    """Generic error, safe to present without private file contents."""


def _directory(
    path: Path, *, dir_fd: int | None = None, message: str = 'Private directory must be owned by HA and mode 0700'
) -> int:
    return open_private_dir(path, dir_fd=dir_fd, error=EnrollmentError, message=message)


def _read_private(dfd: int, name: str, limit: int) -> bytes:
    raw = read_private_file(
        dfd,
        name,
        limit=limit,
        error=EnrollmentError,
        message='Private file must be owned by HA and mode 0600',
        size_message='Private file size invalid',
    )
    if not raw:
        raise EnrollmentError('Private file size invalid')
    return raw


def _name(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}', value):
        raise EnrollmentError('Invalid local profile name')
    return value


def _token(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{32}', value):
        raise EnrollmentError('Invalid storage reference')
    return value


def create_entry_directory(config: str) -> str:
    # config/.storage is HA-managed. Never delete/replace existing entry markers.
    root = Path(config) / '.storage' / 'cosa_local'
    root.parent.mkdir(exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    fd = _directory(root)
    try:
        name = uuid.uuid4().hex
        os.mkdir(name, mode=0o700, dir_fd=fd)
        os.fsync(fd)
        return name
    finally:
        os.close(fd)


def entry_directory(config: str, token: str) -> Path:
    root = Path(config) / '.storage' / 'cosa_local'
    fd = _directory(root)
    try:
        name = _token(token)
        os.close(_directory(name, dir_fd=fd, message='Entry directory is not private'))
        return root / name
    finally:
        os.close(fd)


def entry_permissions(config: str, token: str) -> str:
    """'ok', 'fixable' or 'unfixable' owner/mode state of one entry's private store.

    'fixable' is only a wrong owner or a too open mode, for example after a
    backup was restored under another user. A missing store is 'unfixable'.
    """
    try:
        return private_tree_state(Path(config) / '.storage' / 'cosa_local', _token(token))
    except (OSError, EnrollmentError):
        return 'unfixable'


def repair_entry_permissions(config: str, token: str) -> None:
    """Tighten owner and modes of one entry's private store (see entry_permissions)."""
    repair_private_tree(Path(config) / '.storage' / 'cosa_local', _token(token))


def remove_entry_directory(config: str, token: str) -> bool:
    """Delete one entry's private directory (TLS key, device profile, state).

    Only the directory named by the entry's own token under
    .storage/cosa_local, after the same owner/mode/no-symlink checks as a
    read. Administrator-provided cosa_local_private profiles are never touched.
    Returns False when it is already gone.
    """
    try:
        path = entry_directory(config, token)
    except FileNotFoundError:
        return False
    # rmtree uses the fd-based, symlink-safe walk on Linux.
    shutil.rmtree(path)
    return True


@dataclass(frozen=True, repr=False)
class Enrollment:
    host: str
    port: int
    identity: p.DeviceIdentity = field(repr=False)
    auth: PeerAuth = field(repr=False)
    context: object = field(repr=False)
    plan: StartupPlan | None = field(repr=False)


def load_enrollment(config: str, profile: str) -> Enrollment:
    """Only fixed files in an explicitly provisioned private local directory.

    The files are a local administrator trust boundary. No upload endpoint, no
    arbitrary file path supplied by a flow, no copying vendor secrets. TLS paths
    are relative to an already opened, private directory on the Linux HA host.
    """
    base = Path(config) / 'cosa_local_private'
    root = _directory(base)
    dfd = None
    try:
        name = _name(profile)
        dfd = _directory(name, dir_fd=root, message='Private profile directory required')
        obj = wire.decode_json(_read_private(dfd, 'enrollment.json', wire.MAX_PACKET))
        required = {'version', 'host', 'port', 'identity', 'client_id'}
        allowed = required | {'credential_digest_sha256', 'client_cert_sha256'}
        version = obj.get('version')
        if type(version) is not int or version not in (1, 2):
            raise EnrollmentError('Invalid enrollment version')
        if version == 2:
            required |= {'startup_policy'}
            allowed |= {'startup_policy'}
        if (
            not required <= obj.keys()
            or obj.keys() - allowed
            or (version == 2 and obj['startup_policy'] != 'discovery_only')
        ):
            raise EnrollmentError('Invalid enrollment schema')
        host, port = obj['host'], obj['port']
        if (
            not isinstance(host, str)
            or not LocalMQTT._local_host(host)
            or type(port) is not int
            or not 1 <= port <= 65535
        ):
            raise EnrollmentError('Explicit private IP and port required')
        identity = p.DeviceIdentity(**obj['identity'])

        def digest(key):
            if key not in obj:
                return None
            val = obj[key]
            if not isinstance(val, str) or not re.fullmatch(r'[0-9a-f]{64}', val):
                raise EnrollmentError('Invalid digest')
            return bytes.fromhex(val)

        auth = PeerAuth(
            obj['client_id'],
            certificate_sha256=digest('client_cert_sha256'),
            credentials_sha256=digest('credential_digest_sha256'),
        )
        # Version 2 is explicitly read-only: never load a mutable startup archive.
        plan = (
            StartupPlan(
                identity,
                _read_private(dfd, 'config.json', wire.MAX_PACKET),
                _read_private(dfd, 'node_setup.json', wire.MAX_PACKET),
            )
            if version == 1
            else None
        )
        # TLS reads via procfd paths referring to already checked file descriptors.
        files = []
        try:
            for filename in ('server.pem', 'server.key') + (('client_ca.pem',) if auth.certificate_sha256 else ()):
                fd = open_private_file(
                    dfd,
                    filename,
                    limit=65536,
                    error=EnrollmentError,
                    message='Invalid private TLS file',
                    size_message='Invalid private TLS file',
                )
                files.append(fd)
                if os.fstat(fd).st_size == 0:
                    raise EnrollmentError('Invalid private TLS file')
            paths = [f'/proc/self/fd/{fd}' for fd in files]
            context = server_context(paths[0], paths[1], client_ca=paths[2] if len(paths) == 3 else None)
        finally:
            for fd in files:
                os.close(fd)
        return Enrollment(host, port, identity, auth, context, plan)
    except (OSError, ValueError, TypeError, KeyError):
        raise EnrollmentError('Local enrollment missing or invalid; check the private files and permissions') from None
    finally:
        if dfd is not None:
            os.close(dfd)
        os.close(root)
