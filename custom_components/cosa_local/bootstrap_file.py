"""The startup (bootstrap) file the owner copies into the HA config folder.

No Home Assistant imports: the config flow uses it, and it is tested on its
own. The file holds the device identity (IDs, MAC, serial number); after
import only a private copy of the template is kept, so the original should be
deleted from the config folder, which HA backups include.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat

from .protocol_core.bootstrap import MAX_TEMPLATE, TemplateError, import_bootstrap


class StartupFileError(TemplateError):
    """A startup file that cannot be used; ``reason`` is the form error for it."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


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
        raise StartupFileError('bootstrap_location', 'file must be directly in the HA config directory')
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
            raise StartupFileError('bootstrap_unreadable', 'regular file required')
        if info.st_size > MAX_TEMPLATE:
            raise TemplateError('bootstrap file size invalid')
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, 'rb') as file:
        raw = file.read(MAX_TEMPLATE + 1)
    try:
        return import_bootstrap(raw)
    except TemplateError:
        if _other_mode(raw):
            raise StartupFileError('bootstrap_unsupported', 'only heating devices are supported') from None
        raise


def _other_mode(raw: bytes) -> bool:
    """A startup file of a device that is not in heating mode, not a broken file."""
    try:
        mode = json.loads(raw)['messages']['config']['payload']['endpoint']['operationMode']
    except (ValueError, KeyError, TypeError):
        return False
    return isinstance(mode, str) and mode != 'heating'


def imported_template(config_dir: str, storage: str) -> dict | None:
    """What an entry kept of its startup file, or None when it is not readable."""
    from .device_store import DeviceStore
    from .private import entry_directory

    try:
        return DeviceStore(entry_directory(config_dir, storage)).load()['template']
    except (OSError, ValueError, KeyError):
        return None


def _is_imported(config_dir: str, name: str, template: dict | None) -> bool:
    """True when importing this file now would give exactly the kept template.

    The file name proves nothing: another device's file may have the same one.
    A file that cannot be read or is no startup file was never imported.
    """
    try:
        return template is not None and read_bootstrap(config_dir, name) == template
    except (OSError, ValueError):
        return False


def leftover_bootstrap(config_dir: str, names, template: dict | None) -> str | None:
    """File name of the imported startup file still in the config folder, or None.

    ``template`` is the entry's private copy (see imported_template). Names with
    a folder part other than the config folder itself are ignored.
    """
    base = Path(config_dir)
    for name in dict.fromkeys(names):
        if not isinstance(name, str) or not name:
            continue
        candidate = Path(name)
        path = candidate if candidate.is_absolute() else base / candidate
        if path.parent == base and _is_imported(config_dir, path.name, template):
            return path.name
    return None


def delete_leftover_bootstrap(config_dir: str, names, template: dict | None) -> list[str]:
    """Delete the imported startup file and copies of it under ``names``.

    Every file is compared again right before it is deleted, and it must still
    be the same file on disk afterwards: it may have been replaced since the
    notice. Returns the deleted file names; OSError when one cannot be deleted.
    """
    deleted = []
    dfd = os.open(config_dir, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in dict.fromkeys(names):
            try:
                before = os.lstat(Path(name).name, dir_fd=dfd) if isinstance(name, str) and name else None
            except FileNotFoundError:
                continue
            found = leftover_bootstrap(config_dir, (name,), template)
            if found is None or not _same_file(before, os.lstat(found, dir_fd=dfd)):
                continue
            os.unlink(found, dir_fd=dfd)
            deleted.append(found)
    finally:
        os.close(dfd)
    return deleted


def _same_file(before: os.stat_result, after: os.stat_result) -> bool:
    return all(
        getattr(before, field) == getattr(after, field) for field in ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns')
    )
