from pathlib import Path
import tempfile
import unittest
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore


class FileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.file = self.path / 'pending.json'
        self.store = FilePendingStore(self.path)

    async def test_new_explicit_and_reload(self):
        with self.assertRaises(FileNotFoundError):
            await self.store.load_pending()
        await self.store.provision_new()
        self.assertTrue(await self.store.load_pending())
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        await self.store.save_pending(False)
        self.assertFalse(await FilePendingStore(self.path).load_pending())
        with self.assertRaises(FileExistsError):
            await self.store.provision_new()
        self.assertFalse(await self.store.load_pending())
        await self.store.save_pending(True)
        self.assertTrue(await FilePendingStore(self.path).load_pending())
        self.assertEqual(list(self.path.iterdir()), [self.file])

    async def test_missing_or_corrupt_never_recreated(self):
        await self.store.provision_new()
        self.file.unlink()
        with self.assertRaises(FileNotFoundError):
            await self.store.save_pending(False)
        self.file.write_bytes(b'{"version":1,"pending":true,"pending":false}\n')
        self.file.chmod(0o600)
        with self.assertRaises(ValueError):
            await self.store.load_pending()
        with self.assertRaises(ValueError):
            await self.store.save_pending(False)

    async def test_symlink_or_public_access(self):
        await self.store.provision_new()
        self.file.chmod(0o644)
        with self.assertRaises(PermissionError):
            await self.store.load_pending()
        self.file.unlink()
        dest = self.path / 'other'
        dest.write_bytes(b'do not overwrite')
        dest.chmod(0o600)
        self.file.symlink_to(dest)
        with self.assertRaises(OSError):
            await self.store.save_pending(False)
        self.assertEqual(dest.read_bytes(), b'do not overwrite')
        self.path.chmod(0o755)
        with self.assertRaises(PermissionError):
            await self.store.load_pending()

    async def test_nonboolean(self):
        await self.store.provision_new()
        with self.assertRaises(ValueError):
            await self.store.save_pending(1)
        self.assertTrue(await self.store.load_pending())
