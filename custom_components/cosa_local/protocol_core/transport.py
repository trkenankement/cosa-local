"""HA-process local-only MQTT/TLS listener; one explicitly enrolled device.

Not a general MQTT broker: it serves the one paired Cosa device (verified on
hardware, see docs/dogrulama.md) and nothing else. Authenticated, bounded
discovery can observe a pre-enrolled peer without sending application
messages. Never automatically replay captured mutable config on reconnect.
Bootstrap approval is private, one-shot, expiring, and must be from a trusted
HA layer.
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
import re
import ssl
import socket
import struct
from time import monotonic
import time as _time
from typing import Any

from . import mqtt_wire as w
from . import protocol as p
from .credential_keys import has_credential_key
from .runtime import Controller, LiveState, PendingStore, Unavailable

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
    """Explicit local enrollment; a client ID alone is NOT authentication."""

    client_id: str
    certificate_sha256: bytes | None = field(default=None, repr=False)
    credentials_sha256: bytes | None = field(default=None, repr=False)
    # Random per-entry key: the stored digest is HMAC-SHA256 instead of a bare hash.
    credentials_salt: bytes | None = field(default=None, repr=False)

    def __post_init__(self):
        if not isinstance(self.client_id, str) or not self.client_id or len(self.client_id) > 128:
            raise ValueError('invalid enrollment')
        for digest in (self.certificate_sha256, self.credentials_sha256):
            if digest is not None and (type(digest) is not bytes or len(digest) != 32):
                raise ValueError('invalid enrollment digest')
        if self.certificate_sha256 is None and self.credentials_sha256 is None:
            raise ValueError('peer authentication required')
        if self.credentials_salt is not None and (
            type(self.credentials_salt) is not bytes
            or len(self.credentials_salt) != 32
            or self.credentials_sha256 is None
        ):
            raise ValueError('invalid enrollment salt')

    @staticmethod
    def digest_credentials(username: str | None, password: bytes | None, salt: bytes | None = None) -> bytes:
        # Use a high-entropy locally enrolled password. Never print or persist it.
        if not username or not isinstance(password, bytes) or not password:
            raise ValueError('credentials required')
        data = w.text_field(username) + w.field_bytes(password)
        return hmac.new(salt, data, hashlib.sha256).digest() if salt is not None else hashlib.sha256(data).digest()

    @classmethod
    def enroll(cls, connect: w.Connect, certificate_sha256: bytes | None = None) -> 'PeerAuth':
        """Salted enrollment of a login that was already accepted."""
        salt = os.urandom(32)
        return cls(
            connect.client_id,
            certificate_sha256=certificate_sha256,
            credentials_sha256=cls.digest_credentials(connect.username, connect.password, salt),
            credentials_salt=salt,
        )

    def accepts(self, connect: w.Connect, certificate: bytes | None) -> bool:
        if not hmac.compare_digest(connect.client_id.encode(), self.client_id.encode()):
            return False
        if self.certificate_sha256 is not None:
            if not certificate or not hmac.compare_digest(
                hashlib.sha256(certificate).digest(), self.certificate_sha256
            ):
                return False
        if self.credentials_sha256 is not None:
            if not connect.username or not connect.password:
                return False
            try:
                digest = self.digest_credentials(connect.username, connect.password, self.credentials_salt)
            except ValueError:
                return False
            if not hmac.compare_digest(digest, self.credentials_sha256):
                return False
        return True


def server_context(certfile: str, keyfile: str, *, client_ca: str | None = None) -> ssl.SSLContext:
    """No built-in keys, no outbound client, no trust bypass."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.set_ciphers('ECDHE+AESGCM')
    context.load_cert_chain(certfile, keyfile)
    if client_ca is not None:
        context.load_verify_locations(cafile=client_ca)
        context.verify_mode = ssl.CERT_REQUIRED
    return context


_NODE_KEYS = ('device', 'macAddress', 'name', 'version', 'serialNo')


def _node_fields(node: Any) -> tuple[str, ...]:
    if not isinstance(node, dict) or not all(
        isinstance(node.get(k), str) and 0 < len(node[k]) <= 128 for k in _NODE_KEYS
    ):
        raise ValueError('invalid node identity')
    if not re.fullmatch(r'[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}', node['macAddress']):
        raise ValueError('invalid node identity')
    return tuple(node[k].lower() if k == 'macAddress' else node[k] for k in _NODE_KEYS)


@dataclass(frozen=True, repr=False)
class StartupPlan:
    """Private operator-reviewed config + nodeSetup, never a public payload API."""

    identity: p.DeviceIdentity
    config: bytes = field(repr=False)
    node_setup: bytes = field(repr=False)

    def __post_init__(self):
        c, n = w.decode_json(self.config), w.decode_json(self.node_setup)
        dev, node, ep = c.get('device'), n.get('node'), c.get('endpoint')
        if (
            c.get('action') != 'config'
            or n.get('action') != 'nodeSetup'
            or not isinstance(dev, dict)
            or not isinstance(ep, dict)
            or not isinstance(node, dict)
            or dev.get('id') != self.identity.receiver
            or node.get('device') != self.identity.receiver
            or node.get('endpoint') != self.identity.endpoint
            or node.get('id') != self.identity.node
            or dev.get('hardwareVersion') != 'KKU1_230V'
            or dev.get('version') != '3.4.0'
            or node.get('version') != '3.4.0'
            or ep.get('operationMode') != 'heating'
        ):
            raise ValueError('unvalidated startup scope or identity')
        _node_fields(node)
        # Reject credential-like keys in the imported startup material; location
        # and existing device settings may be required by firmware, never log them.
        if has_credential_key([c, n]):
            raise ValueError('credential field in startup material')

    def matches_request(self, request: Any) -> bool:
        try:
            return _node_fields(request) == _node_fields(w.decode_json(self.node_setup)['node'])
        except (ValueError, KeyError, TypeError):
            return False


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
class _Probe:
    """Disposable state of one observed login; never a Controller session."""

    observed: LiveState
    plan: Any
    subscriptions: set[str] = field(default_factory=set)
    sequence: int = 0


@dataclass(repr=False)
class _Session:
    writer: asyncio.StreamWriter
    sid: str
    plan: Any
    approved_until: float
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
    boot_complete: bool = False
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
        packet_timeout: float = 95,
        connect_timeout: float = 10,
        command_timeout: float = 8,
        startup_timeout: float = 30,
        auto: Any = None,
        pairing_until: float | None = None,
        on_paired: Any = None,
        on_state: Any = None,
        auto_reconcile: bool = False,
        on_fatal: Any = None,
    ):
        if (
            context.protocol != ssl.PROTOCOL_TLS_SERVER
            or context.minimum_version < ssl.TLSVersion.TLSv1_2
            or (auth is not None and auth.certificate_sha256 is not None and context.verify_mode != ssl.CERT_REQUIRED)
        ):
            raise ValueError('secure TLS server context required')
        # Automatic mode may start unpaired with the pairing window closed (no
        # device IP set): every login is refused until open_pairing().
        if auth is None and auto is None:
            raise ValueError('peer authentication required')
        if auto is not None and auto.identity != identity:
            raise ValueError('startup identity mismatch')
        # Automatic mode: the HA entry owns a reviewed template and re-states
        # the device's own last reported settings on every connection.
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
        self._evicted: dict = {}  # cancelled pre-auth connections still shutting down
        self._on_paired = on_paired
        self._on_state = on_state
        # Called once when the listener stops for good (not on a normal close),
        # so the HA layer can tell the owner and reload instead of sitting idle.
        self._on_fatal = on_fatal
        if not 0 < packet_timeout <= 120 or not 0 < connect_timeout <= 30 or not 0 < startup_timeout <= 120:
            raise ValueError('invalid connection timeouts')
        self.identity, self.auth, self.context = identity, auth, context
        self.packet_timeout, self.connect_timeout = packet_timeout, connect_timeout
        self.startup_timeout = startup_timeout
        self.controller = Controller(
            identity,
            self,
            store,
            timeout=command_timeout,
            ready_check=self._routes_ready,
            auto_reconcile=auto_reconcile,
        )
        if auto is not None:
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
        self._approval: tuple[StartupPlan, float] | None = None
        self._discovery_plan: StartupPlan | None = None
        self._discovery_enabled = False
        self._probe_writer: asyncio.StreamWriter | None = None
        self._probe_last: float | None = None
        self._probe_routes = False
        self._probe_node = False
        self._probe_receiver = False
        self._probe_thermostat = False
        self._probe_snapshot = False
        self._probe_retry_after = 0.0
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
        """Automatic mode, paired, and the same source address as the live session.

        After a silent drop (Wi-Fi blip) the device reconnects before the old
        TCP session times out. The address alone is not trusted: the newcomer
        must still complete TLS and pass the paired device's credentials.
        """
        s = self._session
        return bool(
            self._auto is not None
            and self.auth is not None
            and s is not None
            and s.task is self._task
            and s.peer is not None
            and peer == s.peer
        )

    def _takeover_ok(self, connect: w.Connect, cert, peer: str | None) -> bool:
        """A live session yields only to the paired device itself (MQTT 3.1.1 §3.1.4-2).

        Unlike _login_ok this never pairs, restores a previous pairing or
        upgrades a digest: during a pairing window no takeover happens.
        """
        return self.auth is not None and self._takeover_candidate(peer) and self.auth.accepts(connect, cert)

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
        """Close the device's connection; it reconnects by itself and reports its
        full state. Only in automatic mode, where a login needs no approval."""
        s, task = self._session, self._task
        if self._auto is None:
            raise Unavailable('automatic startup mode required')
        if s is None or task is None or s.task is not task:
            return
        _LOGGER.info('Cosa Local: closing the device session to read its state again')
        await self._end_session(s, task)

    def _routes_ready(self) -> bool:
        s = self._session
        return bool(s and s.config_sent and s.node_sent and self._subscriptions <= s.subscriptions)

    def enable_discovery(self, plan: StartupPlan | None) -> None:
        """Observe only an explicitly enrolled peer; never send startup or control.

        Without a bootstrap only CONNECT is visible, not the full device
        identity or telemetry. Discovery is not first-time provisioning.
        """
        if (
            self._closing
            or self._stopped
            or (plan is not None and plan.identity != self.identity)
            or (plan is None and (self._approval or self._session))
            or (self._discovery_enabled and self._discovery_plan is None and plan is not None)
        ):
            raise ValueError('invalid discovery scope')
        self._discovery_plan = plan
        self._discovery_enabled = True

    @property
    def pairing(self) -> bool:
        return self.auth is None and self._pairing_until is not None and monotonic() <= self._pairing_until

    def open_pairing(self, seconds: float) -> None:
        """Explicit admin action: accept the next device login once (TOFU)."""
        if self._auto is None or not 0 < seconds <= 3600:
            raise ValueError('pairing requires automatic startup mode')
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

    def _login_ok(self, connect: w.Connect, cert, peer) -> bool:
        self._restore_expired_pairing()
        if self.auth is not None:
            ok = self.auth.accepts(connect, cert)
            if ok and peer:
                self._trusted_peer = peer
            if (
                ok
                and self.auth.credentials_salt is None
                and self.auth.credentials_sha256 is not None
                and self._on_paired is not None
            ):
                # One-time upgrade of an unsalted digest, using the login just verified.
                try:
                    self.auth = PeerAuth.enroll(connect, self.auth.certificate_sha256)
                    self._on_paired(self.auth)
                except ValueError:
                    pass
            return ok
        if self._previous_auth is not None and self._previous_auth.accepts(connect, cert):
            # The paired device came back during a re-pair window: keep it.
            self.auth, self._previous_auth, self._pairing_until = self._previous_auth, None, None
            self._trusted_peer = peer or self._trusted_peer
            return True
        return self._pair(connect, peer)

    def bind_pairing(self, ip: str) -> None:
        """Accept the pairing login only from this LAN address (the provisioned device)."""
        self._pairing_peer = str(ipaddress.IPv4Address(ip))
        self._trusted_peer = self._pairing_peer

    def _pair(self, connect: w.Connect, peer: str | None = None) -> bool:
        """Trust on first use, scoped to the enrolled endpoint and a time window.

        The device logs in with its endpoint id as user name and a device
        secret. Only a SHA-256 digest is kept; the secret is never stored.
        """
        if not self.pairing or not connect.username or not connect.password:
            return False
        if self._pairing_peer is not None and peer != self._pairing_peer:
            # Most often the device got a new address from DHCP: say how to fix it.
            _LOGGER.warning(
                'Cosa Local: pairing login refused from another LAN address; '
                'if the device IP changed, update it in the integration options'
            )
            return False
        if not hmac.compare_digest(connect.username.encode(), self.identity.endpoint.encode()):
            return False
        try:
            auth = PeerAuth.enroll(connect)
        except ValueError:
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
        now = monotonic()
        approved = bool(self._approval and now <= self._approval[1])
        recent = self._probe_last is not None and now - self._probe_last <= 120
        # Fixed booleans only; neither peer identity nor occupancy is exported.
        return {
            'discovery_enabled': self._discovery_enabled and not self._stopped,
            'discovery_only': self._discovery_enabled and self._discovery_plan is None and not self._stopped,
            'discovery_peer_recent': bool(recent),
            'discovery_routes_observed': bool(recent and self._probe_routes),
            'discovery_node_observed': bool(recent and self._probe_node),
            'discovery_receiver_observed': bool(recent and self._probe_receiver),
            'discovery_thermostat_observed': bool(recent and self._probe_thermostat),
            'discovery_snapshot_observed': bool(recent and self._probe_snapshot),
            'discovery_active': self._probe_writer is not None,
            'startup_approved': approved,
            'automatic_startup': self._auto is not None,
            # A read changes nothing: an expired re-pair counts as paired
            # until the tick or the next login restores it.
            'pairing_open': self.pairing,
            'paired': (self.auth is not None or self._pairing_expired()) and not self._stopped,
            'startup_approval_required': bool(
                self._discovery_plan is not None and not self._stopped and self._session is None and not approved
            ),
        }

    async def _observe(self, reader, writer, plan):
        """Bounded MQTT control packets only; no config, nodeSetup or writes.

        No Controller session is created. The probe cannot make entities ready,
        clear a pending write, or accept an arbitrary topic. An authenticated
        connection remains a limited observation, not proof of operation.
        """
        self._probe_last = monotonic()
        self._probe_routes = False
        self._probe_node = False
        self._probe_receiver = False
        self._probe_thermostat = False
        self._probe_snapshot = False
        if self._probe_last < self._probe_retry_after:
            await self._refuse(writer)
            return
        self._probe_retry_after = self._probe_last + 30
        self._probe_writer = writer
        deadline = monotonic() + 16
        probe = _Probe(LiveState(self.identity), plan)
        budget = self._budget()
        try:
            writer.write(w.packet(0x20, b'\x00\x00'))
            await asyncio.wait_for(writer.drain(), 2)
            for _ in range(32):
                remaining = deadline - monotonic()
                if remaining <= 0 or self._closing or self._approval:
                    return
                head, body = await asyncio.wait_for(w.read_packet(reader), remaining)
                budget.consume(len(body))
                if head == 0xE0 and not body:
                    return
                reply = self._probe_packet(probe, head, body)
                if reply is not None:
                    writer.write(reply)
                    await asyncio.wait_for(writer.drain(), min(2, max(0.01, deadline - monotonic())))
        finally:
            if self._probe_writer is writer:
                self._probe_writer = None

    def _probe_packet(self, probe: _Probe, head: int, body: bytes) -> bytes | None:
        """Look at one packet of a probed device; the MQTT answer to send, if any."""
        if head == 0x82:
            reply = self._subscribed(probe.subscriptions, body)
            self._probe_routes = self._subscriptions <= probe.subscriptions
            return reply
        if head >> 4 == 3:
            topic, raw = w.parse_publish(head, body)
            if topic not in (self._node_topic, self.identity.telemetry_topic, self._event_topic, self._update_topic):
                raise w.WireError('unexpected discovery topic')
            if topic == self._node_topic:
                self._probe_node_request(probe, w.decode_json(raw))
            elif topic == self.identity.telemetry_topic:
                self._probe_telemetry(probe, topic, w.decode_json(raw))
            # Event/update payloads are ignored; no application reply.
            return None
        if head == 0xC0 and not body:
            return w.packet(0xD0)
        raise w.WireError('unsupported discovery packet')

    def _probe_node_request(self, probe: _Probe, request) -> None:
        node = request.get('node')
        if (
            request.get('action') != 'nodeSetup'
            or not isinstance(node, dict)
            or node.get('device') != self.identity.receiver
        ):
            raise w.WireError('node identity mismatch')
        _node_fields(node)
        if probe.plan is not None:
            if not probe.plan.matches_request(node):
                raise w.WireError('node identity mismatch')
            self._probe_node = True

    def _probe_telemetry(self, probe: _Probe, topic: str, message) -> None:
        action = message.get('action')
        data = message.get('telemetries') if action == 'telemetries' else message
        if action not in ('telemetries', 'deviceSetTemp') or not isinstance(data, dict):
            return
        probe.sequence += 1
        if not probe.observed.ingest(p.Telemetry('probe', probe.sequence, topic, action, data)):
            return
        if action == 'telemetries':
            if self.identity.receiver_echo(data) and p.CONTROL_FIELDS <= data.keys():
                self._probe_receiver = True
            if (
                data.get('node') == self.identity.node
                and p.number(data.get('temperature'), -30, 60)
                and p.number(data.get('humidity'), 0, 100)
            ):
                self._probe_thermostat = True
        self._probe_snapshot = probe.observed.snapshot() is not None

    def approve_startup(self, plan: StartupPlan, *, ttl: float = 120) -> None:
        """Explicitly authorize one config send (may change device settings)."""
        if (
            self._closing
            or self._stopped
            or self._session
            or plan.identity != self.identity
            or (self._discovery_enabled and self._discovery_plan is None)
            or not 0 < ttl <= 300
        ):
            raise ValueError('invalid startup approval')
        self._approval = (plan, monotonic() + ttl)
        # A probe never becomes a writable session. Close it and require a
        # fresh authenticated CONNECT for the one-shot startup approval.
        if self._probe_writer is not None:
            self._probe_writer.close()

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

    async def _send(self, session: _Session, data: bytes, *, startup: bool = False) -> None:
        async with session.send_lock:
            if self._closing or self._session is not session or session.writer.is_closing():
                raise ConnectionError('session closed')
            if startup and monotonic() >= session.approved_until:
                raise w.WireError('startup approval expired')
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
            # No await between claiming the sole authenticated slot and
            # consuming the one-shot approval. Concurrent peers cannot replace it.
            if not self._claim_slot():
                return
            approval = self._take_approval()
            if approval is None:
                del connect, body
                if self._discovery_enabled:
                    await self._observe(reader, writer, self._discovery_plan)
                else:
                    await self._refuse(writer)
                return
            plan, until = approval
            session = _Session(
                writer,
                self.controller.connected(),
                plan,
                min(until, monotonic() + self.startup_timeout),
                peer=peer,
                task=self._task,
            )
            self._session = session
            await self._send(session, w.packet(0x20, b'\x00\x00'))
            keepalive = connect.keepalive
            _LOGGER.info('Cosa Local: device connected (keepalive %ss)', keepalive)
            del connect, body, approval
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
        cert = tls.getpeercert(binary_form=True) if tls else None
        # A live session is never displaced by an unauthenticated or
        # differently authenticated login, nor by a pairing login.
        live = bool(self._task and not self._task.done())
        if tls and (self._takeover_ok(connect, cert, peer) if live else self._login_ok(connect, cert, peer)):
            # Live: the paired device logged in again from the same address;
            # its previous connection is dead or about to be.
            return await self._take_over() if live else True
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

    def _take_approval(self) -> tuple[Any, float] | None:
        """(startup plan, valid until). A one-shot approval cannot be used again,
        even if the connection ends before the startup settings are sent."""
        # Automatic mode: every authenticated connection gets the startup sequence.
        approval = self._approval if self._auto is None else (self._auto, monotonic() + self.startup_timeout)
        self._approval = None
        return approval if approval and monotonic() <= approval[1] else None

    async def _serve(
        self, session: _Session, reader: asyncio.StreamReader, budget: _PacketBudget, keepalive: int
    ) -> None:
        """Answer the device's packets until it logs out."""
        timeout = min(self.packet_timeout, max(2, 1.5 * keepalive)) if keepalive else self.packet_timeout
        while not self._closing:
            remaining = session.approved_until - monotonic()
            if not session.boot_complete and remaining <= 0:
                self._startup_expired(session)
                continue
            # Automatic mode never ends a session because a slow node (e.g.
            # a battery thermostat after power-on) reports late.
            wait = timeout if session.boot_complete or self._auto is not None else min(timeout, remaining)
            head, body = await self._next_packet(session, reader, wait)
            budget.consume(len(body))
            if not session.boot_complete and monotonic() >= session.approved_until:
                # A late packet (e.g. the thermostat's nodeSetup) must not be sent as startup.
                self._startup_expired(session)
            if head == 0xE0 and not body:
                _LOGGER.info('Cosa Local: device disconnected')
                return
            await self._packet(session, head, body)
            if not session.boot_complete and self.controller.snapshot() is not None:
                session.boot_complete = True

    def _startup_expired(self, session: _Session) -> None:
        if self._auto is None:
            raise w.WireError('startup approval expired')
        # Automatic mode keeps the device session; entities stay
        # unavailable until a coherent fresh state is reported.
        session.boot_complete = True

    async def _packet(self, session: _Session, head: int, body: bytes) -> None:
        if head == 0x82:
            await self._send(session, self._subscribed(session.subscriptions, body))
            if self.identity.control_topic in session.subscriptions and not session.config_sent:
                await self._send_config(session)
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

    async def _send_config(self, session: _Session) -> None:
        if self._auto is not None:
            await self._begin_startup(session)
            return
        await self.controller.mark_startup_pending(session.sid)
        await self._send(session, w.publish_packet(self.identity.control_topic, session.plan.config), startup=True)
        session.config_sent = True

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
        if (
            self._auto is None
            or s.report_until is not None
            or s.subscription_sent
            or self._auto.subscription_topic not in s.subscriptions
        ):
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
        if topic == self._node_topic and self._auto is not None:
            reply = self._auto.node_reply(obj.get('node')) if action == 'nodeSetup' else None
            if reply is None:
                if action != 'nodeSetup':
                    return
                raise w.WireError('node identity mismatch')
            if not s.node_sent:
                await self._send(s, w.publish_packet(self.identity.control_topic, reply), startup=not s.boot_complete)
                s.node_sent = True
                if getattr(self._auto, 'learned', False) and self._on_state is not None:
                    self._auto.learned = False
                    self._on_state()  # keep the thermostat identity learned from the first request
            return
        if topic == self._node_topic:
            if action != 'nodeSetup' or not s.plan.matches_request(obj.get('node')):
                raise w.WireError('node identity mismatch')
            if not s.node_sent:
                await self._send(s, w.publish_packet(self.identity.control_topic, s.plan.node_setup), startup=True)
                s.node_sent = True
            return
        if topic == self._event_topic and action == 'WeatherInfoRequest' and self._auto is not None:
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
        if self._auto is not None and action in ('telemetries', 'deviceSetTemp'):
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
        self._approval = None
        self._discovery_plan = None
        self._discovery_enabled = False
        self._probe_last = None
        self._probe_routes = False
        self._probe_node = False
        self._probe_receiver = False
        self._probe_thermostat = False
        self._probe_snapshot = False
        if self._probe_writer is not None:
            self._probe_writer.close()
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
