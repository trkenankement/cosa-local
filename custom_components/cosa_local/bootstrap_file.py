"""The startup (bootstrap) file the owner copies into the HA config folder.

No Home Assistant imports: the config flow uses it, and it is tested on its
own. The file holds the device identity (IDs, MAC, serial number); after
import only a private copy of the template is kept, so the original should be
deleted from the config folder, which HA backups include.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat

from .protocol_core.bootstrap import MAX_TEMPLATE, TemplateError, import_bootstrap


def read_bootstrap(config_dir: str, name: str) -> dict:
    """Read one regular JSON file directly inside the HA config directory.

    ``name`` is a file name or an absolute path whose folder is the config
    directory itself. No sub-folders, no ``..``, no symlink as the file, no
    FIFO or device, at most MAX_TEMPLATE bytes.
    """
    base = Path(config_dir).resolve()
    candidate = Path(name)
    path = candidate if candidate.is_absolute() else base / candidate
    if path.parent.resolve() != base or not path.name.endswith('.json'):
        raise TemplateError('file must be directly in the HA config directory')
    dfd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        # Opened by its final name inside the config folder itself, so no
        # symlinked sub-folder is walked even if it resolves back here.
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    finally:
        os.close(dfd)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise TemplateError('regular file required')
        if info.st_size > MAX_TEMPLATE:
            raise TemplateError('bootstrap file size invalid')
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, 'rb') as file:
        raw = file.read(MAX_TEMPLATE + 1)
    return import_bootstrap(raw)


def leftover_bootstrap(config_dir: str, names) -> str | None:
    """File name of a startup file still directly in the config folder, or None.

    Checked with lstat: a symlink named like the file also counts. Names with
    a folder part other than the config folder itself are ignored.
    """
    base = Path(config_dir)
    for name in dict.fromkeys(names):
        if not isinstance(name, str) or not name:
            continue
        candidate = Path(name)
        path = candidate if candidate.is_absolute() else base / candidate
        if path.parent != base or not path.name.endswith('.json'):
            continue
        try:
            os.lstat(path)
        except FileNotFoundError:
            continue
        return path.name
    return None


def delete_leftover_bootstrap(config_dir: str, names) -> list[str]:
    """Delete the startup files still directly in the config folder.

    Uses the same names as leftover_bootstrap. Only a regular file or a
    symlink (the link itself, never its target) is removed, by its name inside
    the config folder; a folder or any other kind of entry is left alone and
    keeps the Repairs notice open. Returns the deleted file names.
    """
    base = Path(config_dir)
    deleted = []
    dfd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in dict.fromkeys(names):
            found = leftover_bootstrap(config_dir, (name,))
            if found is None:
                continue
            try:
                info = os.lstat(found, dir_fd=dfd)
            except FileNotFoundError:
                continue
            if not (stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode)):
                continue
            try:
                os.unlink(found, dir_fd=dfd)
            except FileNotFoundError:
                continue
            deleted.append(found)
    finally:
        os.close(dfd)
    return deleted
