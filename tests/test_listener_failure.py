"""A listener that stops for good is reported, a normal close is not."""

import asyncio
import errno
import ssl
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.pending_file import FilePendingStore
from custom_components.cosa_local.protocol_core.transport import LocalMQTT, PeerAuth

ID = p.DeviceIdentity('a' * 24, 'b' * 24, 'c' * 24)


class ListenerFailureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.storage = tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        store = FilePendingStore(self.storage.name)
        await store.provision_new()
        await store.save_pending(False)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        auth = PeerAuth('fixture-client', credentials_sha256=PeerAuth.digest_credentials('user', b'secret'))
        self.failures = []
        auto = SimpleNamespace(identity=ID, state=SimpleNamespace(unconfirmed=()))
        self.t = LocalMQTT(ID, auth, context, store, auto=auto, on_fatal=lambda: self.failures.append(True))

    async def test_fatal_accept_error_is_reported_once(self):
        loop = asyncio.get_running_loop()
        with mock.patch.object(loop, 'sock_accept', side_effect=OSError(errno.EBADF, 'bad descriptor')):
            await self.t.start('127.0.0.1', 0)
            await asyncio.wait_for(self.t._accept_task, 2)
        self.assertEqual(self.failures, [True])
        self.assertIsNone(self.t._listener)

    async def test_short_trouble_does_not_stop_the_listener(self):
        """A client that gave up, then too many open files; both pass."""
        loop, asked = asyncio.get_running_loop(), []

        async def accept(_listener):
            asked.append(True)
            if len(asked) == 1:
                raise ConnectionAbortedError
            if len(asked) == 2:
                raise OSError(errno.EMFILE, 'too many open files')
            await asyncio.Event().wait()

        pause = asyncio.sleep
        with (
            mock.patch.object(loop, 'sock_accept', accept),
            mock.patch('custom_components.cosa_local.protocol_core.transport.asyncio.sleep', lambda _s: pause(0)),
        ):
            await self.t.start('127.0.0.1', 0)
            for _ in range(20):
                await pause(0)
            self.assertEqual((len(asked), self.failures), (3, []))
            await self.t.close()
        self.assertEqual(self.failures, [])

    async def test_failing_report_does_not_hide_the_failure(self):
        self.t._on_fatal = mock.Mock(side_effect=RuntimeError('synthetic'))
        loop = asyncio.get_running_loop()
        with (
            mock.patch.object(loop, 'sock_accept', side_effect=OSError(errno.EBADF, 'bad descriptor')),
            self.assertLogs('custom_components.cosa_local', 'ERROR') as logged,
        ):
            await self.t.start('127.0.0.1', 0)
            await asyncio.wait_for(self.t._accept_task, 2)
        self.assertIn('could not be reported', '\n'.join(logged.output))

    async def test_normal_close_is_not_reported(self):
        await self.t.start('127.0.0.1', 0)
        await self.t.close()
        self.assertEqual(self.failures, [])


if __name__ == '__main__':
    unittest.main()
