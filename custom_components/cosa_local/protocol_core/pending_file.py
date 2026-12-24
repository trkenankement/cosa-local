"""Durable private marker for an HA-owned local storage directory (POSIX).

No temperatures, schedules, identifiers, or secrets are stored here. Explicit
initialization only: a missing marker for an existing entry fails closed.
The future HA setup/config-entry must own a separate private directory and
never auto-provision it on reload. No hard-coded HA or host filesystem paths.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from .private_files import open_private_dir, read_private_file, write_atomic


class FilePendingStore:
    def __init__(self, directory: Path | str):
        self.directory = Path(directory)
        self._lock = asyncio.Lock()
        self._name = 'pending.json'

    def _dir(self):
        return open_private_dir(self.directory)

    def _read(self, dfd):
        raw = read_private_file(
            dfd,
            self._name,
            limit=128,
            message='invalid private marker',
            size_error=ValueError,
            size_message='invalid pending marker',
        )
        # Require the exact canonical representation; duplicate keys or extra
        # fields, non-Boolean values, and truncated markers fail closed.
        if raw == b'{"version":1,"pending":true}\n':
            return True
        if raw == b'{"version":1,"pending":false}\n':
            return False
        raise ValueError('invalid pending marker')

    def _load(self):
        dfd = self._dir()
        try:
            return self._read(dfd)
        finally:
            os.close(dfd)

    def _write(self, pending: bool, create=False):
        if type(pending) is not bool:
            raise ValueError('Boolean required')
        dfd = self._dir()
        try:
            if not create:
                self._read(dfd)  # Do not recreate missing/corrupt storage.
            # create: atomic create-only, never overwrite an existing marker.
            write_atomic(
                dfd,
                self._name,
                (json.dumps({'version': 1, 'pending': pending}, separators=(',', ':')) + '\n').encode(),
                exclusive=create,
                prefix='.pending-',
            )
        finally:
            os.close(dfd)

    async def _io(self, fn, *args):
        async with self._lock:
            task = asyncio.create_task(asyncio.to_thread(fn, *args))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                # Let atomic I/O finish before unlocking the store. No writes
                # to the network can follow a cancelled Controller operation.
                await asyncio.gather(task, return_exceptions=True)
                raise

    async def provision_new(self):
        """Only during explicit new entry setup, never called by load/save."""
        # New entry begins pending until explicit read-only reconciliation.
        await self._io(self._write, True, True)

    async def load_pending(self) -> bool:
        return await self._io(self._load)

    async def save_pending(self, pending: bool):
        await self._io(self._write, pending)
