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
import secrets
import stat


class FilePendingStore:
    def __init__(self,directory: Path | str):
        self.directory=Path(directory)
        self._lock=asyncio.Lock()
        self._name='pending.json'

    def _dir(self):
        fd=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.fstat(fd)
            if st.st_uid!=os.getuid() or st.st_mode&0o077:
                raise PermissionError('private storage directory required')
            return fd
        except BaseException:
            os.close(fd)
            raise

    def _read(self,dfd):
        fd=os.open(self._name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
                raise PermissionError('invalid private marker')
            raw=f.read(129)
        if len(raw)>128:
            raise ValueError('invalid pending marker')
        # Require the exact canonical representation; duplicate keys or extra
        # fields, non-Boolean values, and truncated markers fail closed.
        if raw==b'{"version":1,"pending":true}\n':return True
        if raw==b'{"version":1,"pending":false}\n':return False
        raise ValueError('invalid pending marker')

    def _load(self):
        dfd=self._dir()
        try:return self._read(dfd)
        finally:os.close(dfd)

    def _write(self,pending: bool,create=False):
        if type(pending) is not bool:raise ValueError('Boolean required')
        dfd=self._dir()
        tmp='.pending-'+secrets.token_hex(12)
        try:
            if not create:
                self._read(dfd) # Do not recreate missing/corrupt storage.
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dfd)
            with os.fdopen(fd,'wb') as f:
                f.write((json.dumps({'version':1,'pending':pending},separators=(',',':'))+'\n').encode())
                f.flush();os.fsync(f.fileno())
            if create:
                # Atomic create-only, never overwrite existing marker.
                os.link(tmp,self._name,src_dir_fd=dfd,dst_dir_fd=dfd,follow_symlinks=False)
                os.unlink(tmp,dir_fd=dfd)
            else:
                os.replace(tmp,self._name,src_dir_fd=dfd,dst_dir_fd=dfd)
            os.fsync(dfd)
        finally:
            try:os.unlink(tmp,dir_fd=dfd)
            except FileNotFoundError:pass
            os.close(dfd)

    async def _io(self,fn,*args):
        async with self._lock:
            task=asyncio.create_task(asyncio.to_thread(fn,*args))
            try:return await asyncio.shield(task)
            except asyncio.CancelledError:
                # Let atomic I/O finish before unlocking the store. No writes
                # to the network can follow a cancelled Controller operation.
                await asyncio.gather(task,return_exceptions=True)
                raise

    async def provision_new(self):
        """Only during explicit new entry setup, never called by load/save."""
        # New entry begins pending until explicit read-only reconciliation.
        await self._io(self._write,True,True)

    async def load_pending(self)->bool:
        return await self._io(self._load)

    async def save_pending(self,pending: bool):
        await self._io(self._write,pending)
