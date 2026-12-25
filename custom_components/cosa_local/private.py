"""The private directory of each entry under .storage/cosa_local. No credential logging."""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import uuid

from .protocol_core.private_files import open_private_dir, private_tree_state, repair_private_tree


class EntryStoreError(ValueError):
    """Generic error, safe to present without private file contents."""


def _directory(
    path: Path, *, dir_fd: int | None = None, message: str = 'Private directory must be owned by HA and mode 0700'
) -> int:
    return open_private_dir(path, dir_fd=dir_fd, error=EntryStoreError, message=message)


def _token(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[a-f0-9]{32}', value):
        raise EntryStoreError('Invalid storage reference')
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
    except (OSError, EntryStoreError):
        return 'unfixable'


def repair_entry_permissions(config: str, token: str) -> None:
    """Tighten owner and modes of one entry's private store (see entry_permissions)."""
    repair_private_tree(Path(config) / '.storage' / 'cosa_local', _token(token))


def remove_entry_directory(config: str, token: str) -> bool:
    """Delete one entry's private directory (TLS key, device profile, state).

    Only the directory named by the entry's own token under
    .storage/cosa_local, after the same owner/mode/no-symlink checks as a
    read. Returns False when it is already gone.
    """
    try:
        path = entry_directory(config, token)
    except FileNotFoundError:
        return False
    # rmtree uses the fd-based, symlink-safe walk on Linux.
    shutil.rmtree(path)
    return True
