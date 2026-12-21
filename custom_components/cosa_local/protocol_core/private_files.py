"""Private directory and file checks plus atomic writes, shared by every store.

POSIX only. A private directory is owned by the HA user, mode 0700 or
stricter, and never opened through a symlink. A private file is a regular
file with the same owner, mode 0600 or stricter, exactly one link and a
bounded size. Writes go to a random temporary name and are renamed into
place (or linked, for create-only), with both file and directory synced.

Each caller passes the exception type it already raises, so callers keep
their error contract (generic messages, no private content).
"""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import stat

DEFAULT_LIMIT = 256 * 1024


def open_private_dir(path: Path | str, *, dir_fd: int | None = None,
                     error: type[Exception] = PermissionError,
                     message: str = 'private storage directory required') -> int:
    """Open a private directory without following a symlink; caller closes the fd."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dir_fd)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise error(message)
        return fd
    except BaseException:
        os.close(fd)
        raise


def check_private_fd(fd: int, *, limit: int = DEFAULT_LIMIT, error: type[Exception] = PermissionError,
                     message: str = 'invalid private file', size_error: type[Exception] | None = None,
                     size_message: str = 'private file too large') -> os.stat_result:
    """A regular, owner-only, single-link file no larger than ``limit``."""
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
            or info.st_nlink != 1):
        raise error(message)
    if info.st_size > limit:
        raise (size_error or error)(size_message)
    return info


def open_private_file(dfd: int, name: str, *, limit: int = DEFAULT_LIMIT,
                      error: type[Exception] = PermissionError, message: str = 'invalid private file',
                      size_error: type[Exception] | None = None,
                      size_message: str = 'private file too large') -> int:
    """Open and check one file in an already checked directory; caller closes it."""
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    try:
        check_private_fd(fd, limit=limit, error=error, message=message,
                         size_error=size_error, size_message=size_message)
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_private_file(dfd: int, name: str, *, limit: int = DEFAULT_LIMIT,
                      error: type[Exception] = PermissionError,
                      message: str = 'invalid private file',
                      size_error: type[Exception] | None = None,
                      size_message: str = 'private file too large') -> bytes:
    """Whole content of a checked private file, at most ``limit`` bytes.

    The size is checked on the open file and again on what was read, so a
    file that grows while it is read is still refused.
    """
    fd = open_private_file(dfd, name, limit=limit, error=error, message=message,
                           size_error=size_error, size_message=size_message)
    with os.fdopen(fd, 'rb') as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise (size_error or error)(size_message)
    return raw


def write_atomic(dfd: int, name: str, data: bytes, *, exclusive: bool = False, prefix: str = '.tmp-') -> None:
    """Write ``name`` in a checked directory atomically, mode 0600.

    ``exclusive`` creates the file only if it does not exist yet (FileExistsError
    otherwise) and never replaces an existing one.
    """
    tmp = prefix + secrets.token_hex(12)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
    try:
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        if exclusive:
            os.link(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd, follow_symlinks=False)
            os.unlink(tmp, dir_fd=dfd)  # before the sync: the file keeps one link
        else:
            os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        os.fsync(dfd)
    finally:
        # Already gone on success; after a failure it must not stay.
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass


# Owner and mode problems that a restore or a move to another install can leave
# behind (a backup restored under another user id, files copied with 0644).
# Only those are repaired, and only by tightening: a symlink, a hard link or
# an unexpected kind of entry is never "fixed", since that is not a permission
# slip. Everything is opened without following symlinks.

def _entry_problem(info: os.stat_result, *, directory: bool) -> str | None:
    if stat.S_ISLNK(info.st_mode) or (stat.S_ISDIR(info.st_mode) != directory):
        return 'unfixable'
    if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        return 'unfixable'
    if info.st_uid != os.getuid():
        # Only root can take ownership; Home Assistant OS runs as root.
        return 'fixable' if os.getuid() == 0 else 'unfixable'
    return 'fixable' if info.st_mode & 0o077 else None


def private_tree_state(root: Path | str, name: str) -> str:
    """'ok', 'fixable' or 'unfixable' for ``root`` and its sub-folder ``name``.

    Looks at the two folders and the files directly in ``name``. 'fixable'
    means only the owner or mode is wrong and repair_private_tree can put it
    right; anything else that is wrong is 'unfixable'.
    """
    worst = None
    root_info = os.lstat(root)
    problems = [_entry_problem(root_info, directory=True)]
    entry_info = os.lstat(Path(root) / name)
    problems.append(_entry_problem(entry_info, directory=True))
    if stat.S_ISDIR(entry_info.st_mode) and not stat.S_ISLNK(entry_info.st_mode):
        for child in os.scandir(Path(root) / name):
            problems.append(_entry_problem(child.stat(follow_symlinks=False), directory=False))
    for problem in problems:
        if problem == 'unfixable':
            return 'unfixable'
        worst = worst or problem
    return worst or 'ok'


def _tighten(fd: int, *, directory: bool) -> None:
    info = os.fstat(fd)
    if info.st_uid != os.getuid():
        if os.getuid() != 0:
            raise PermissionError('owner cannot be changed')
        os.fchown(fd, os.getuid(), os.getgid())
    mode = stat.S_IMODE(info.st_mode)
    wanted = (mode & 0o700) | 0o700 if directory else mode & 0o600
    if mode != wanted:
        os.fchmod(fd, wanted)


def repair_private_tree(root: Path | str, name: str) -> None:
    """Give ``root``, ``root/name`` and the files in it the HA user and owner-only modes.

    Refuses (raises) when private_tree_state is not 'fixable' or 'ok'.
    """
    if private_tree_state(root, name) == 'unfixable':
        raise PermissionError('private storage needs more than an owner or mode fix')
    rfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _tighten(rfd, directory=True)
        efd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=rfd)
        try:
            _tighten(efd, directory=True)
            for child in os.listdir(efd):
                fd = os.open(child, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=efd)
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise PermissionError('unexpected entry in private storage')
                    _tighten(fd, directory=False)
                finally:
                    os.close(fd)
            os.fsync(efd)
        finally:
            os.close(efd)
    finally:
        os.close(rfd)
