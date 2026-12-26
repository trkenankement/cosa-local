"""HA-process local-only MQTT/TLS listener for one paired device.

Not a general MQTT broker: it serves the one paired Cosa device (verified on
hardware, see docs/dogrulama.md) and nothing else. Every connection starts with
the device's own last reported settings, never with a captured message.
"""

from __future__ import annotations

import asyncio
import errno
import json
from dataclasses import dataclass, field
import hashlib
import hmac
import ipaddress
import logging
import os
import ssl
import socket
import struct
from time import monotonic
import time as _time
from typing import Any

from . import mqtt_wire as w
from . import protocol as p
from .runtime import Controller, PendingStore, Unavailable

_LOGGER = logging.getLogger(__name__)


# Non-identifying status fields that may appear in debug logs.
_SAFE_FIELDS = (
    'time',
    'mode',
    'option',
    'operationMode',
    'pairState',
    'failState',
    'combiState',
    'hasTime',
    'powerSource',
    'temperature',
    'targetTemperature',
)


def _topic_kind(topic: str) -> str:
    first = topic.strip('/').split('/', 1)[0]
    return first if first.isalpha() and len(first) <= 20 else '?'


@dataclass(frozen=True, repr=False)
class PeerAuth:
    """Login of the paired device; a client ID alone is NOT authentication."""

    client_id: str
    credential_digest: bytes = field(repr=False)
    credentials_salt: bytes = field(repr=False)
    # HMAC-SHA256 verifier of 2.0.0 and earlier; replaced at the device's next login.
    outdated: bool = False

    def __post_init__(self):
        if not isinstance(self.client_id, str) or not self.client_id or len(self.client_id) > 128:
            raise ValueError('invalid enrollment')
        if type(self.credential_digest) is not bytes or len(self.credential_digest) != 32:
            raise ValueError('invalid enrollment digest')
        if type(self.credentials_salt) is not bytes or len(self.credentials_salt) != 32:
            raise ValueError('invalid enrollment salt')

    @staticmethod
    def digest_credentials(username: str | None, password: bytes | None, salt: bytes) -> bytes:
        # The work factor is part of the stored PBKDF2 format.
        if not username or not isinstance(password, bytes) or not password:
            raise ValueError('credentials required')
        data = w.text_field(username) + w.field_bytes(password)
        return hashlib.pbkdf2_hmac('sha256', data, salt, 600_000, dklen=32)

    @classmethod
    def enroll(cls, connect: w.Connect) -> 'PeerAuth':
        """Salted enrollment of a login that was already accepted."""
        salt = os.urandom(32)
        return cls(
            connect.client_id,
            credential_digest=cls.digest_credentials(connect.username, connect.password, salt),
            credentials_salt=salt,
        )

    def accepts(self, connect: w.Connect) -> bool:
        if not hmac.compare_digest(connect.client_id.encode(), self.client_id.encode()):
            return False
        if not connect.username or not connect.password:
            return False
        try:
            if self.outdated:
                data = w.text_field(connect.username) + w.field_bytes(connect.password)
                digest = hmac.new(self.credentials_salt, data, hashlib.sha256).digest()
            else:
                digest = self.digest_credentials(connect.username, connect.password, self.credentials_salt)
        except ValueError:
            return False
        return hmac.compare_digest(digest, self.credential_digest)


def server_context(certfile: str, keyfile: str) -> ssl.SSLContext:
    """No built-in keys, no outbound client, no trust bypass."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.set_ciphers('ECDHE+AESGCM')
    context.load_cert_chain(certfile, keyfile)
    return context


class _PacketBudget:
    """Per-connection token buckets, measured before processing the payload."""

    def __init__(self, packets_per_second, packet_burst, bytes_per_second, byte_burst, *, clock=monotonic):
        self.clock = clock
        self.packet_rate, self.packet_cap = packets_per_second, packet_burst
        self.byte_rate, self.byte_cap = bytes_per_second, byte_burst
        self.packets, self.bytes = float(packet_burst), float(byte_burst)
        self.last = clock()

    def consume(self, body_size):
        now = self.clock()
        elapsed = max(0, now - self.last)
        self.last = now
        self.packets = min(self.packet_cap, self.packets + elapsed * self.packet_rate)
        self.bytes = min(self.byte_cap, self.bytes + elapsed * self.byte_rate)
        # Conservative upper bound for MQTT fixed header (1 + 4 length bytes).
        cost = body_size + 5
        if self.packets < 1 or self.bytes < cost:
            raise w.WireError('connection rate limit')
        self.packets -= 1
        self.bytes -= cost


@dataclass(repr=False)
class _Session:
    writer: asyncio.StreamWriter
    sid: str
    subscriptions: set[str] = field(default_factory=set)
    config_sent: bool = False
    node_sent: bool = False
    subscription_sent: bool = False
    # After an unconfirmed write the startup settings wait for the device's own
    # report: settings it has not reported yet, the deadline, and the messages
    # that must be answered after the startup settings.
    unknown: frozenset[str] = frozenset()
    report_until: float | None = None
    # When settings were left out: the time to send them after all.
    complete_at: float | None = None
    waiting: list[tuple[str, bytes]] = field(default_factory=list)
    update_check_at: float | None = None
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Source address and handler task of the authenticated login; only the
    # same paired device from the same address may replace this session.
    peer: str | None = None
    task: asyncio.Task | None = None


# accept() errors that must not take the broker down.
_TRANSIENT_ACCEPT = frozenset(getattr(errno, n) for n in ('EMFILE', 'ENFILE', 'ENOBUFS', 'ENOMEM') if hasattr(errno, n))


class LocalMQTT:
    """Single HA-owned transport. Never dials a remote address or resolves DNS."""

    _trusted_peer: str | None = None
    # Count TCP connections before starting TLS; four application handlers alone
    # cannot bound half-open TLS handshakes. Rates are conservative per-connection
    # limits (packets and bytes per second).
    MAX_HANDLERS = 4
    # One LAN host may not hold every slot: idle TCP or slow TLS handshakes
    # from a single address would otherwise lock the device out.
    MAX_PER_PEER = 2
    REFUSED_LOG_INTERVAL = 60.0
    # The device publishes its state right after it subscribes (docs/protokol.md).
    REPORT_FIRST_SECONDS = 3.0
    # A device that needs a setting that was left out never reports in full.
    COMPLETE_AFTER_SECONDS = 15.0
    # Nor does one that hangs up while it waits for settings or on shortened ones.
    MAX_SHORTENED_STARTS = 3
    MAX_WAITING = 16
    PACKET_RATE = 128
    PACKET_BURST = 256
    BYTE_RATE = 512 * 1024
    BYTE_BURST = 1024 * 1024

    def __init__(
        self,
        identity: p.DeviceIdentity,
        auth: PeerAuth | None,
        context: ssl.SSLContext,
        store: PendingStore,
        *,
        auto: Any,
        packet_timeout: float = 95,
        connect_timeout: float = 10,
        command_timeout: float = 8,
        pairing_until: float | None = None,
        on_paired: Any = None,
        on_state: Any = None,
        auto_reconcile: bool = False,
        on_fatal: Any = None,
    ):
        if context.protocol != ssl.PROTOCOL_TLS_SERVER or context.minimum_version < ssl.TLSVersion.TLSv1_2:
            raise ValueError('secure TLS server context required')
        if auto.identity != identity:
            raise ValueError('startup identity mismatch')
        # The HA entry owns a reviewed template and re-states the device's own
        # last reported settings on every connection. Without ``auth`` it starts
        # unpaired; with the pairing window closed (no device IP set) every
        # login is refused until open_pairing().
        self._auto = auto
        # Callable returning the outdoor temperature in C (or None); answers the
        # device's WeatherInfoRequest like the vendor cloud does.
        self.outdoor_temperature = None
        # (wall-clock s, estimated device clock step in s), see _update_check.
        self.clock_jumps: list[tuple[float, int]] = []
        self._pairing_until = pairing_until
        self._pairing_peer: str | None = None  # optional source IP the pairing is bound to
        self._trusted_peer: str | None = None  # device's LAN IP: never evicted by other hosts
        self._previous_auth: PeerAuth | None = None  # kept while a re-pair window is open
        self._auth_lock = asyncio.Lock()
        self._evicted: dict = {}  # cancelled pre-auth connections still shutting down
        self._on_paired = on_paired
        self._on_state = on_state
        # Called once when the listener stops for good (not on a normal close),
        # so the HA layer can tell the owner and reload instead of sitting idle.
        self._on_fatal = on_fatal
        if not 0 < packet_timeout <= 120 or not 0 < connect_timeout <= 30:
            raise ValueError('invalid connection timeouts')
        self.identity, self.auth, self.context = identity, auth, context
        self.packet_timeout, self.connect_timeout = packet_timeout, connect_timeout
        self.controller = Controller(
            identity,
            self,
            store,
            timeout=command_timeout,
            ready_check=self._routes_ready,
            auto_reconcile=auto_reconcile,
        )
        self.controller.restore_unconfirmed(auto.state.unconfirmed)
        self._settling: asyncio.Task | None = None
        # Sessions in a row that ended before the device reported what was left out.
        self._shortened_starts = 0
        self._listener: socket.socket | None = None
        self._accept_task: asyncio.Task | None = None
        self._connections: dict[asyncio.Task, socket.socket] = {}
        self._peers: dict[asyncio.Task, str] = {}
        self._refused_logged_at: float | None = None
        self._session: _Session | None = None
        self._task: asyncio.Task | None = None
        self._handlers: dict[asyncio.Task, asyncio.StreamWriter] = {}
        self._closing = False
        self._stopped = False
        self._subscriptions = frozenset(
            (
                identity.control_topic,
                '/remote/' + identity.endpoint,
                '/device/' + identity.receiver,
                '/subscription/' + identity.receiver,
            )
        )
        self._node_topic = '/node/' + identity.endpoint
        self._event_topic = '/event/' + identity.endpoint
        self._update_topic = '/update/' + identity.endpoint

    def _session_busy(self, peer: str | None) -> bool:
        """A live session refuses new connections, except its own device reconnecting."""
        if not (self._task and not self._task.done()):
            return False
        return not self._takeover_candidate(peer)

    def _takeover_candidate(self, peer: str | None) -> bool:
        """Paired, and the same source address as the live session.

        After a silent drop (Wi-Fi blip) the device reconnects before the old
        TCP session times out. The address alone is not trusted: the newcomer
        must still complete TLS and pass the paired device's credentials.
        """
        s = self._session
        return bool(
            self.auth is not None and s is not None and s.task is self._task and s.peer is not None and peer == s.peer
        )

    async def _takeover_ok(self, connect: w.Connect, peer: str | None) -> bool:
        """A live session yields only to the paired device itself (MQTT 3.1.1 §3.1.4-2).

        During a pairing window no takeover happens.
        """
        auth, session = self.auth, self._session
        if auth is None or not self._takeover_candidate(peer):
            return False
        return (
            await self._credential_work(auth.accepts, connect)
            and self.auth is auth
            and self._session is session
            and self._takeover_candidate(peer)
        )

    async def _take_over(self) -> bool:
        """Close the live session, then let the caller start a fresh one."""
        old, s = self._task, self._session
        if old is None or s is None:
            return False
        # Claim the slot first: a second newcomer is refused while this runs.
        self._task = asyncio.current_task()
        _LOGGER.info('Cosa Local: device reconnected; closing its previous session')
        done = await self._end_session(s, old)
        return done and not (self._closing or self._stopped) and self._session is None

    @staticmethod
    async def _end_session(session: _Session, task: asyncio.Task) -> bool:
        session.writer.close()
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=5)
        return bool(done)

    async def drop_session(self) -> None:
        """Close the device's connection; it reconnects by itself and reports its full state."""
        s, task = self._session, self._task
        if s is None or task is None or s.task is not task:
            return
        _LOGGER.info('Cosa Local: closing the device session to read its state again')
        await self._end_session(s, task)

    def _routes_ready(self) -> bool:
        s = self._session
        return bool(s and s.config_sent and s.node_sent and self._subscriptions <= s.subscriptions)

    @property
    def pairing(self) -> bool:
        return self.auth is None and self._pairing_until is not None and monotonic() <= self._pairing_until

    def open_pairing(self, seconds: float) -> None:
        """Explicit admin action: accept the next device login once (TOFU)."""
        if not 0 < seconds <= 3600:
            raise ValueError('invalid pairing window')
        if self.auth is not None:
            # A failed or abandoned re-pair must not lock the paired device out.
            self._previous_auth = self.auth
        self.auth = None
        self._pairing_until = monotonic() + seconds
        self._pairing_peer = None

    def _pairing_expired(self) -> bool:
        """A re-pair window closed without a new login: the old pairing is due back."""
        return (
            self.auth is None
            and self._previous_auth is not None
            and (self._pairing_until is None or monotonic() > self._pairing_until)
        )

    def _restore_expired_pairing(self) -> None:
        if self._pairing_expired():
            self.auth, self._previous_auth, self._pairing_until = self._previous_auth, None, None

    def expire_pairing(self) -> None:
        """Periodic tick: give the paired device its pairing back once a re-pair window ends."""
        self._restore_expired_pairing()

    def close_pairing(self) -> None:
        """End an open pairing window now; a paired device keeps its pairing."""
        if self.auth is None:
            self._pairing_until = None
            self._pairing_peer = None
            self._restore_expired_pairing()

    @staticmethod
    async def _credential_work(operation, connect):
        # Keep the event loop responsive. A cancelled connection still occupies
        # its authentication slot until the worker finishes.
        work = asyncio.create_task(asyncio.to_thread(operation, connect))
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            await asyncio.gather(work, return_exceptions=True)
            raise

    async def _login_ok(self, connect: w.Connect, peer: str | None) -> bool:
        self._restore_expired_pairing()
        auth, previous, until = self.auth, self._previous_auth, self._pairing_until
        if auth is not None:
            if not await self._credential_work(auth.accepts, connect) or self.auth is not auth:
                return False
            if peer:
                self._trusted_peer = peer
            if auth.outdated:
                await self._renew(auth, connect)
            return True
        if previous is not None:
            matches = await self._credential_work(previous.accepts, connect)
            if self.auth is not None or self._previous_auth is not previous or self._pairing_until != until:
                return False
            if matches:
                # The paired device came back during a re-pair window: keep it.
                self.auth, self._previous_auth, self._pairing_until = previous, None, None
                self._trusted_peer = peer or self._trusted_peer
                return True
        return await self._pair(connect, peer)

    async def _renew(self, auth: PeerAuth, connect: w.Connect) -> None:
        """Replace an outdated verifier, using the login that it just accepted."""
        renewed = await self._credential_work(PeerAuth.enroll, connect)
        if self.auth is not auth:
            return  # a pairing window was opened meanwhile
        self.auth = renewed
        if self._on_paired is not None:
            self._on_paired(renewed)

    def bind_pairing(self, ip: str) -> None:
        """Accept the pairing login only from this LAN address (the provisioned device)."""
        self._pairing_peer = str(ipaddress.IPv4Address(ip))
        self._trusted_peer = self._pairing_peer

    async def _pair(self, connect: w.Connect, peer: str | None = None) -> bool:
        """Trust on first use, scoped to the enrolled endpoint and a time window.

        The device logs in with its endpoint id as user name and a device
        secret. Only a salted PBKDF2 verifier is kept.
        """
        if not self.pairing or not connect.username or not connect.password:
            return False
        until, bound_peer = self._pairing_until, self._pairing_peer
        if bound_peer is not None and peer != bound_peer:
            # Most often the device got a new address from DHCP: say how to fix it.
            _LOGGER.warning(
                'Cosa Local: pairing login refused from another LAN address; '
                'if the device IP changed, update it in the integration options'
            )
            return False
        if not hmac.compare_digest(connect.username.encode(), self.identity.endpoint.encode()):
            return False
        try:
            auth = await self._credential_work(PeerAuth.enroll, connect)
        except ValueError:
            return False
        if not self.pairing or self._pairing_until != until or self._pairing_peer != bound_peer:
            return False
        self.auth = auth
        self._previous_auth = None
        self._pairing_until = None
        self._pairing_peer = None
        self._trusted_peer = peer or self._trusted_peer
        if self._on_paired is not None:
            self._on_paired(auth)
        return True

    def connection_status(self) -> dict[str, bool]:
        # Fixed booleans only; neither peer identity nor occupancy is exported.
        return {
            # A read changes nothing: an expired re-pair counts as paired
            # until the tick or the next login restores it.
            'pairing_open': self.pairing,
            'paired': (self.auth is not None or self._pairing_expired()) and not self._stopped,
        }

    @staticmethod
    def _local_host(host: str) -> bool:
        if not isinstance(host, str) or '%' in host:
            return False
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return False
        ranges = ('127.0.0.0/8', '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '::1/128', 'fc00::/7')
        return any(ip in ipaddress.ip_network(net) for net in ranges)

    async def start(self, host: str, port: int = 8883) -> int:
        if (
            self._listener
            or self._closing
            or self._stopped
            or not self._local_host(host)
            or type(port) is not int
            or not 0 <= port <= 65535
        ):
            raise ValueError('bind to one explicit local IP address')
        if not self.controller.loaded:
            await self.controller.initialize()
        # This is a numeric address, not a DNS resolution. Hold ownership of
        # each accepted socket until it is handed to the asyncio TLS transport.
        family = socket.AF_INET6 if ':' in host else socket.AF_INET
        listener = socket.socket(family, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if family == socket.AF_INET6:
                listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            listener.setblocking(False)
            listener.bind((host, port))
            listener.listen(self.MAX_HANDLERS)
        except BaseException:
            listener.close()
            raise
        self._listener = listener
        self._accept_task = asyncio.create_task(self._accept_loop(listener))
        return listener.getsockname()[1]

    async def _accept_loop(self, listener):
        loop = asyncio.get_running_loop()
        try:
            while not self._closing:
                try:
                    sock, peer = await loop.sock_accept(listener)
                except (ConnectionAbortedError, ConnectionResetError, InterruptedError):
                    continue  # client gave up while still in the backlog
                except OSError as err:
                    if err.errno not in _TRANSIENT_ACCEPT:
                        raise
                    await asyncio.sleep(1)  # out of descriptors/buffers: back off
                    continue
                if (
                    not self._closing
                    and self._local_host(peer[0])
                    and len(self._connections) >= self.MAX_HANDLERS
                    and sum(ip == peer[0] for ip in self._peers.values()) < self.MAX_PER_PEER
                    and not (self._task and not self._task.done())
                ):
                    # Full of not-yet-authenticated connections (no session is
                    # alive here): drop the oldest instead of refusing the newest,
                    # so idle sockets from other LAN hosts cannot lock the device out.
                    # Cancel only; the socket is closed once the task has ended
                    # (closing it under a live transport breaks the selector).
                    # Never evict the device's own pending login for another host.
                    oldest = next(
                        (
                            c
                            for c in self._connections
                            if self._trusted_peer is None or self._peers.get(c) != self._trusted_peer
                        ),
                        None,
                    )
                    if oldest is not None:
                        self._evicted[oldest] = self._connections.pop(oldest)
                        self._peers.pop(oldest, None)
                        oldest.cancel()
                if (
                    self._closing
                    or not self._local_host(peer[0])
                    or len(self._connections) >= self.MAX_HANDLERS
                    or sum(ip == peer[0] for ip in self._peers.values()) >= self.MAX_PER_PEER
                    or self._session_busy(peer[0])
                ):
                    sock.close()
                else:
                    task = asyncio.create_task(self._accepted(sock))
                    self._connections[task] = sock
                    self._peers[task] = peer[0]
                    task.add_done_callback(self._connection_done)
                # A flood of already-queued accepts must not starve HA's loop.
                await asyncio.sleep(0)
        except asyncio.CancelledError:
            raise
        except OSError:
            if not self._closing:
                _LOGGER.error('Cosa Local listener unavailable')
                await self.close()
                if self._on_fatal is not None:
                    try:
                        self._on_fatal()
                    except Exception:  # reporting must not raise into the accept task
                        _LOGGER.error('Cosa Local: listener failure could not be reported')

    async def _accepted(self, sock):
        writer = None
        transport = None
        try:
            loop = asyncio.get_running_loop()
            reader = asyncio.StreamReader(limit=w.MAX_PACKET)
            protocol = asyncio.StreamReaderProtocol(reader)
            transport, _ = await loop.connect_accepted_socket(
                lambda: protocol,
                sock,
                ssl=self.context,
                ssl_handshake_timeout=self.connect_timeout,
                ssl_shutdown_timeout=1,
            )
            writer = asyncio.StreamWriter(transport, protocol, reader, loop)
            task = asyncio.current_task()
            assert task is not None  # a coroutine always runs in a task
            self._handlers[task] = writer
            if self._closing or self._session_busy(self._peers.get(task)):
                return
            await self._handle(reader, writer)
        except (OSError, ValueError, ConnectionError, asyncio.IncompleteReadError, TimeoutError):
            pass
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), 2)
                except (OSError, TimeoutError, asyncio.CancelledError):
                    writer.transport.abort()
            elif transport is not None:
                transport.abort()
            else:
                sock.close()

    def _connection_done(self, task):
        self._handlers.pop(task, None)
        self._peers.pop(task, None)
        sock = self._connections.pop(task, None) or self._evicted.pop(task, None)
        if sock is not None:
            sock.close()
        # Do not let unexpected exceptions print peer data in asyncio logs.
        if not task.cancelled() and task.exception() is not None:
            _LOGGER.error('Cosa Local transport handler terminated unexpectedly')

    def _budget(self):
        return _PacketBudget(self.PACKET_RATE, self.PACKET_BURST, self.BYTE_RATE, self.BYTE_BURST)

    async def _send(self, session: _Session, data: bytes) -> None:
        async with session.send_lock:
            if self._closing or self._session is not session or session.writer.is_closing():
                raise ConnectionError('session closed')
            session.writer.write(data)
            await asyncio.wait_for(session.writer.drain(), 5)

    async def publish(self, session: str, topic: str, payload: bytes) -> None:
        """Controller-only command path; no raw network publish service."""
        s = self._session
        if (
            s is None
            or s.sid != session
            or topic != self.identity.control_topic
            or not s.config_sent
            or not s.node_sent
            or not self._subscriptions <= s.subscriptions
        ):
            raise ConnectionError('session not ready')
        async with s.send_lock:
            if self._closing or self._session is not s or s.writer.is_closing():
                raise ConnectionError('session closed')
            # Revalidate the exact pending controller command immediately before
            # writing; this also advances its fresh-echo sequence boundary.
            self.controller.prepare_wire_send(session, topic, payload)
            s.writer.write(w.publish_packet(topic, payload))
            await asyncio.wait_for(s.writer.drain(), 5)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        session = None
        budget = self._budget()
        try:
            head, body = await asyncio.wait_for(w.read_packet(reader), self.connect_timeout)
            budget.consume(len(body))
            connect = w.parse_connect(head, body)
            peer = (writer.get_extra_info('peername') or (None,))[0]
            if not await self._admit(connect, writer, peer):
                return
            # No await between claiming the sole authenticated slot and opening
            # the session. Concurrent peers cannot replace it.
            if not self._claim_slot():
                return
            session = _Session(writer, self.controller.connected(), peer=peer, task=self._task)
            self._session = session
            await self._send(session, w.packet(0x20, b'\x00\x00'))
            keepalive = connect.keepalive
            _LOGGER.info('Cosa Local: device connected (keepalive %ss)', keepalive)
            del connect, body
            await self._serve(session, reader, budget, keepalive)
        except (OSError, ValueError, ConnectionError, Unavailable, asyncio.IncompleteReadError, TimeoutError) as exc:
            # Only the exception class and our own fixed WireError texts are
            # logged; never packet contents, identities or addresses.
            reason = str(exc) if isinstance(exc, w.WireError) else ''
            if session is not None or isinstance(exc, w.WireError):
                _LOGGER.warning(
                    'Cosa Local: device session ended (%s%s)', type(exc).__name__, ': ' + reason if reason else ''
                )
        finally:
            if session is not None:
                self.controller.disconnected(session.sid)
                if self._session is session:
                    self._session = None

    async def _admit(self, connect: w.Connect, writer: asyncio.StreamWriter, peer: str | None) -> bool:
        """Check the login; a refused one is answered and logged here."""
        tls = writer.get_extra_info('ssl_object')
        # A live session is never displaced by an unauthenticated or
        # differently authenticated login, nor by a pairing login.
        async with self._auth_lock:
            live = bool(self._task and not self._task.done())
            if tls and not (self._closing or self._stopped):
                if live and await self._takeover_ok(connect, peer):
                    return await self._take_over()
                # The device's previous session may have ended during that check.
                live = bool(self._task and not self._task.done())
                if not live and await self._login_ok(connect, peer):
                    return True
        self._log_refused(live)
        if not live:
            # While a session is alive the newcomer is only closed, as before.
            await self._refuse(writer)
        return False

    def _log_refused(self, live: bool) -> None:
        """Any LAN host can repeat this; warn at most once a minute."""
        now = monotonic()
        quiet = self._refused_logged_at is not None and now - self._refused_logged_at < self.REFUSED_LOG_INTERVAL
        if not quiet:
            self._refused_logged_at = now
        reason = (
            'a device session is already active'
            if live
            else 'not paired and pairing window closed'
            if self.auth is None
            else 'credentials differ from paired device'
        )
        (_LOGGER.debug if quiet else _LOGGER.warning)('Cosa Local: device login refused (%s)', reason)

    @staticmethod
    async def _refuse(writer: asyncio.StreamWriter) -> None:
        writer.write(w.packet(0x20, b'\x00\x05'))
        await asyncio.wait_for(writer.drain(), 2)

    def _claim_slot(self) -> bool:
        current = asyncio.current_task()
        taken = self._task and not self._task.done() and self._task is not current
        if self._closing or self._stopped or taken:
            return False
        self._task = current
        return True

    async def _serve(
        self, session: _Session, reader: asyncio.StreamReader, budget: _PacketBudget, keepalive: int
    ) -> None:
        """Answer the device's packets until it logs out."""
        timeout = min(self.packet_timeout, max(2, 1.5 * keepalive)) if keepalive else self.packet_timeout
        while not self._closing:
            # A slow node (e.g. a battery thermostat after power-on) may report
            # late: only silence ends the session, never an incomplete state.
            head, body = await self._next_packet(session, reader, timeout)
            budget.consume(len(body))
            if head == 0xE0 and not body:
                _LOGGER.info('Cosa Local: device disconnected')
                return
            await self._packet(session, head, body)

    async def _packet(self, session: _Session, head: int, body: bytes) -> None:
        if head == 0x82:
            await self._send(session, self._subscribed(session.subscriptions, body))
            if self.identity.control_topic in session.subscriptions and not session.config_sent:
                await self._begin_startup(session)
            await self._send_subscription(session)
        elif head >> 4 == 3:
            topic, raw = w.parse_publish(head, body)
            await self._receive(session, topic, raw)
        elif head == 0xC0 and not body:
            self.controller.touch(session.sid)
            await self._send(session, w.packet(0xD0))
        else:
            raise w.WireError('unsupported packet')

    def _subscribed(self, subscriptions: set[str], body: bytes) -> bytes:
        """Add the known topics of a SUBSCRIBE; the SUBACK that refuses the others."""
        pid, items = w.parse_subscribe(0x82, body)
        codes = []
        for topic, qos in items:
            known = topic in self._subscriptions and qos == 0
            if known:
                subscriptions.add(topic)
            codes.append(0 if known else 0x80)
        return w.packet(0x90, struct.pack('!H', pid) + bytes(codes))

    async def _next_packet(self, s: _Session, reader: asyncio.StreamReader, wait: float):
        """The next packet; startup settings that fall due before it are sent first."""
        if s.report_until is None and s.complete_at is None:
            return await asyncio.wait_for(w.read_packet(reader), wait)
        end = monotonic() + wait
        # A separate task: cancelling a read halfway would lose packet bytes.
        read = asyncio.create_task(w.read_packet(reader))
        try:
            while (due := s.report_until if s.report_until is not None else s.complete_at) is not None and due < end:
                if due <= monotonic():
                    await self._startup_overdue(s)
                    continue
                done, _ = await asyncio.wait({read}, timeout=due - monotonic())
                if done:
                    break
            return await asyncio.wait_for(read, max(0, end - monotonic()))
        finally:
            read.cancel()

    async def _startup_overdue(self, s: _Session) -> None:
        if s.config_sent:
            await self._send_complete(s)
        else:
            await self._send_shortened(s)

    async def _send_shortened(self, s: _Session) -> None:
        _LOGGER.info('Cosa Local: device did not report first; startup settings omit those of the unconfirmed write')
        s.complete_at = monotonic() + self.COMPLETE_AFTER_SECONDS
        await self._send_startup(s)

    async def _send_complete(self, s: _Session) -> None:
        """A known older state is better than a device that stays unavailable."""
        _LOGGER.info('Cosa Local: device did not report its full state; sending the complete startup settings')
        s.unknown = frozenset()
        s.complete_at = None
        if s.config_sent:
            await self._send(s, w.publish_packet(self.identity.control_topic, self._auto.config()))
        else:
            await self._send_startup(s)
        self.controller.startup_repeated()
        self._settle()

    def _settle(self) -> None:
        """Clear a settled write from disk without holding up the packet loop."""
        if self.controller.settled and (self._settling is None or self._settling.done()):
            self._settling = asyncio.create_task(self.controller.settle())

    async def _begin_startup(self, s: _Session) -> None:
        """Send the startup settings, normally at once.

        They repeat the device's last reported settings. After an unconfirmed
        write those can be outdated and would undo a write that the device did
        apply, so the device's own report is awaited first. Only once: a device
        may hang up while it waits, and would then never get any settings.
        """
        if s.report_until is not None:
            return
        s.unknown = self.controller.startup_unknown(self._auto.state.endpoint.get('mode'))
        if not s.unknown:
            await self._send_startup(s)
            return
        self._shortened_starts += 1
        if self._shortened_starts == 1:
            s.report_until = monotonic() + self.REPORT_FIRST_SECONDS
        elif self._shortened_starts <= self.MAX_SHORTENED_STARTS:
            await self._send_shortened(s)
        else:
            await self._send_complete(s)

    async def _send_startup(self, s: _Session) -> None:
        s.report_until = None
        await self._send(s, w.publish_packet(self.identity.control_topic, self._auto.config(s.unknown)))
        s.config_sent = True
        relay = self._auto.relay_schedule()
        if relay is not None:
            await asyncio.sleep(0.5)
            await self._send(s, w.publish_packet(self.identity.control_topic, relay))
        await self._send_subscription(s)
        waiting, s.waiting = s.waiting, []
        for topic, raw in waiting:
            await self._receive(s, topic, raw)

    async def _send_subscription(self, s: _Session) -> None:
        if s.report_until is not None or s.subscription_sent or self._auto.subscription_topic not in s.subscriptions:
            return
        message = self._auto.subscription()
        if message is not None:
            await self._send(s, w.publish_packet(self._auto.subscription_topic, message))
        s.subscription_sent = True

    def _must_wait(self, topic: str, obj: dict) -> bool:
        """Requests are answered, and the thermostat registered, only after the
        startup settings; its readings count only once it is registered."""
        data = obj.get('telemetries')
        return topic in (self._node_topic, self._event_topic) or (isinstance(data, dict) and 'node' in data)

    def _update_check(self, s: _Session, now: float) -> int | None:
        """Passive clock watch between reconnects.

        The device reports its clock only on connect, but asks for updates on
        a timer: 300 s after connect, then every 1800 s (observed to within
        10 ms). Once (2026-12-08) one interval was 1973.7 s, as if the device
        clock had been set back by ~174 s, but whether the timer follows the
        wall clock is not proven. The estimate is therefore only logged and
        kept here; it never changes the reported offset or raises an issue.
        A forward step can fire the check early, so a short interval gives a
        lower bound only; a long gap (missed checks) gives nothing.
        """
        last, s.update_check_at = s.update_check_at, now
        if last is None:
            return None
        delta = now - last
        if not 0 < delta <= 2400 or abs(delta - 1800) < 3:
            return None
        jump = round(1800 - delta)
        self.clock_jumps.append((_time.time(), jump))
        del self.clock_jumps[:-20]
        _LOGGER.info(
            'Cosa Local: update check interval %.1f s; device clock may have moved by %s%+d s',
            delta,
            'at least ' if jump > 0 else 'about ',
            jump,
        )
        return jump

    async def _receive(self, s: _Session, topic: str, raw: bytes) -> None:
        if not s.config_sent and s.report_until is None:
            raise w.WireError('startup required')
        kind = _topic_kind(topic)
        if topic not in (self.identity.telemetry_topic, self._node_topic, self._event_topic, self._update_topic):
            # Ignore (do not drop the session) but say which channel it was.
            _LOGGER.debug('Cosa Local: ignored publication on /%s/…', kind)
            return
        obj = w.decode_json(raw)
        action = obj.get('action')
        _LOGGER.debug(
            'Cosa Local: received %s on /%s/…', action if isinstance(action, str) and action.isalnum() else '?', kind
        )
        if _LOGGER.isEnabledFor(logging.DEBUG) and action == 'event' and isinstance(obj.get('event'), dict):
            ev = obj['event']
            name = ev.get('event')
            details = ev.get('details') if isinstance(ev.get('details'), dict) else {}
            reasons = {
                k: v
                for k, v in details.items()
                if k in ('bootReason', 'resetReason', 'disconnectReason') and isinstance(v, str) and len(v) < 40
            }
            _LOGGER.debug('Cosa Local: event %s %s', name if isinstance(name, str) and name.isalnum() else '?', reasons)
        if _LOGGER.isEnabledFor(logging.DEBUG) and action == 'telemetries' and isinstance(obj.get('telemetries'), dict):
            t = obj['telemetries']
            safe = {k: t[k] for k in _SAFE_FIELDS if k in t and isinstance(t[k], (str, bool, int, float))}
            _LOGGER.debug('Cosa Local: telemetry keys=%s %s', sorted(k for k in t if k.isalnum())[:40], safe)
        if not s.config_sent and self._must_wait(topic, obj):
            if len(s.waiting) >= self.MAX_WAITING:
                raise w.WireError('too many messages before startup')
            s.waiting.append((topic, raw))
            return
        if action == 'OTACheckUpdateState':
            self._update_check(s, monotonic())
        if topic == self._node_topic:
            reply = self._auto.node_reply(obj.get('node')) if action == 'nodeSetup' else None
            if reply is None:
                if action != 'nodeSetup':
                    return
                raise w.WireError('node identity mismatch')
            if not s.node_sent:
                await self._send(s, w.publish_packet(self.identity.control_topic, reply))
                s.node_sent = True
                if getattr(self._auto, 'learned', False) and self._on_state is not None:
                    self._auto.learned = False
                    self._on_state()  # keep the thermostat identity learned from the first request
            return
        if topic == self._event_topic and action == 'WeatherInfoRequest':
            value: Any = None
            if callable(self.outdoor_temperature):
                try:
                    value = self.outdoor_temperature()
                except Exception:  # an HA state problem must not drop the session
                    value = None
            if type(value) in (int, float) and -60 <= value <= 60:
                # Same shape as the vendor cloud reply.
                reply = {'action': 'WeatherInfoResponse', 'updates': {'temperature': round(float(value), 1)}}
                await self._send(
                    s, w.publish_packet(self.identity.control_topic, json.dumps(reply, separators=(',', ':')).encode())
                )
                _LOGGER.debug('Cosa Local: answered WeatherInfoRequest')
            return
        if topic != self.identity.telemetry_topic:
            # Observe nothing else from event/OTA channels, never send an OTA reply.
            return
        if action in ('telemetries', 'deviceSetTemp'):
            data = obj.get('telemetries') if action == 'telemetries' else obj
            if isinstance(data, dict) and self._auto.state.update(action, data) and self._on_state is not None:
                self._on_state()
        if action == 'telemetries' and isinstance(obj.get('telemetries'), dict):
            data = obj['telemetries']
            if 'node' in data and not s.node_sent:
                return
            self.controller.receive(s.sid, topic, action, data)
        elif action == 'deviceSetTemp':
            data = obj
            self.controller.receive(s.sid, topic, action, obj)
        else:
            return  # Unknown actions have no side effect and never refresh live state.
        self._settle()
        if s.unknown:
            s.unknown -= p.reported_fields(self.identity, action, data)
            if not s.unknown and s.report_until is not None:
                await self._send_startup(s)
        if not s.unknown:
            self._shortened_starts = 0
            if self.controller.snapshot() is not None:
                s.complete_at = None

    async def close(self) -> None:
        self._closing = True
        self._stopped = True
        accept = self._accept_task
        self._accept_task = None
        if accept is not None and accept is not asyncio.current_task():
            accept.cancel()
            await asyncio.gather(accept, return_exceptions=True)
        if self._listener is not None:
            self._listener.close()
            self._listener = None
        tasks = list(self._connections) + list(self._evicted)
        for task in tasks:
            writer = self._handlers.get(task)
            if writer is not None:
                writer.close()
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        # done callbacks normally remove these before gather completes; the
        # explicit cleanup also covers cancellation before a task first ran.
        for sock in (*self._connections.values(), *self._evicted.values()):
            sock.close()
        self._connections.clear()
        self._evicted.clear()
        self._handlers.clear()
        if self._settling is not None:
            await asyncio.gather(self._settling, return_exceptions=True)  # two short disk writes
        self._task = None
        self._session = None
