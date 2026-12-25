"""HA entry-owned runtime. Pure Python adapter; no separate service."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import re
from time import monotonic
from zoneinfo import ZoneInfo

from .const import DEMO, PHYSICAL, PAIRING_SECONDS
from .demo import DemoPeer
from .device_store import DeviceStore
from .private import entry_directory, load_enrollment
from .protocol_core.pending_file import FilePendingStore
from .protocol_core.protocol import DeviceIdentity
from .protocol_core.runtime import ApprovalRequired, Unavailable
from .protocol_core.transport import LocalMQTT
from .protocol_core.bootstrap import AutoStartup, DeviceState
from .protocol_core.local_services import CLOCK_HOST, LocalServices
from .protocol_core import esptouch, native_config
from .shared_state import SharedState

_LOGGER = logging.getLogger(__name__)
_VERSION = re.compile(r'[0-9A-Za-z][0-9A-Za-z._+-]{0,31}')


class EntryRuntime(SharedState):
    def __init__(self, backend, kind, plan=None, *, auto=None, services=None, store=None, executor=None):
        self.backend = backend
        self.kind = kind
        self.plan = plan
        self.auto = auto
        self.services = services
        self.device_store = store
        self.executor = executor
        self._save_task = None
        self._state_revision = 0
        self._state_lock = asyncio.Lock()
        self._pair_task = None
        self.provisioning = None
        self.controller = backend.controller
        if auto is not None:
            self.controller.ventilation_offset = self._ventilation_offset
        self._listeners = set()
        self._last = None
        self._clock_source = None

    @property
    def simulation(self):
        return self.kind == DEMO

    def snapshot(self):
        return None if self.closed else self.controller.snapshot()

    def sensor(self, key):
        if self.closed:
            return None
        if key in ('temperature', 'humidity'):
            return self.controller.reading(key)
        return None if self.snapshot() is None else self.controller.live.sensors.get(key)

    def diagnostics(self):
        connection = {} if self.simulation else self.backend.connection_status()
        services = {}
        if self.services is not None:
            services = {k: v for k, v in self.services.status.items() if type(v) is bool}
            services['dns_unknown_query_seen'] = self.services.status['dns_unknown_queries'] > 0
            services['clock_name_resolved'] = CLOCK_HOST in self.services.last_names
            # Only a client that resolved the vendor name (the device) sends this Host.
            services['clock_served'] = self.services.status['clock_host_requests'] > 0
        return {
            **self.controller.diagnostics(),
            **connection,
            **services,
            'simulation': self.simulation,
            'closed': self.closed,
        }

    def device_versions(self):
        """(receiver firmware, thermostat firmware, hardware); each a short
        version string or None.

        From the imported startup file, which came from the device. A device set
        up without a file (``learn_node``) never reported its receiver version or
        hardware, so those are None rather than the placeholders sent in
        ``config``; the thermostat version is the one it reported itself.
        """

        def clean(value):
            return value if isinstance(value, str) and _VERSION.fullmatch(value) else None

        if self.auto is None:
            return None, None, None
        if self.auto.template.get('learn_node') is True:
            return None, clean((self.auto.state.node or {}).get('version')), None
        versions = self.auto.template.get('versions') or {}
        return clean(versions.get('receiver')), clean(versions.get('node')), clean(versions.get('hardware'))

    def diagnostic_details(self):
        """Non-identifying details for the diagnostic export (versions, counters)."""
        receiver, node, hardware = self.device_versions()
        details = {'receiver_firmware': receiver, 'thermostat_firmware': node, 'hardware_version': hardware}
        if self.services is not None:
            for key in ('dns_queries', 'dns_unknown_queries', 'clock_requests', 'clock_host_requests'):
                details[key] = self.services.status.get(key)
        return details

    def _tz_offset(self, now):
        """UTC offset in s of the device's configured time zone at ``now``.

        None when the template has no usable zone: the device clock offset is
        then unknown rather than guessed against UTC.
        """
        try:
            zone = (self.auto.template.get('config', {}).get('endpoint', {}) or {}).get('timeZone')
            if not isinstance(zone, str) or not zone:
                return None
            # Convert the instant, not the UTC wall time (DST-correct).
            return now.astimezone(ZoneInfo(zone)).utcoffset().total_seconds()
        except Exception:  # unknown or invalid zone name
            return None

    def device_clock(self):
        """(time source reported by the device, offset to HA clock in s or None)."""
        if self.auto is None:
            return None, None
        extra = self.auto.state.extra
        source = extra.get('hasTime')
        # Device-supplied string: keep only a short alphanumeric name (sensor state, log).
        source = source if isinstance(source, str) and source.isalnum() and len(source) <= 16 else None
        value = extra.get('time')
        offset = None
        if type(value) in (int, float):
            received = extra.get('time_received')
            now = (
                datetime.fromtimestamp(received, timezone.utc)
                if type(received) is float
                else datetime.now(timezone.utc)
            )
            epoch = value / 1000 if value > 1e11 else value
            zone_offset = self._tz_offset(now)
            if 1.6e9 < epoch < 4.1e9 and zone_offset is not None:
                # The device reports local wall-clock seconds in its configured
                # time zone (observed: Europe/Istanbul, +3 h), not UTC epoch.
                offset = round(epoch - now.timestamp() - zone_offset)
        return source, offset

    def _ventilation_offset(self, now):
        """Use only a recent receiver clock sample from this connection."""
        received = self.auto.state.extra.get('time_received')
        connected = self.controller.connected_at
        if type(received) is not float or connected is None or received < connected:
            return 0
        if not 0 <= now.timestamp() - received <= self.controller.telemetry_stale_after:
            return 0
        source, offset = self.device_clock()
        # Only verified with the boot clock. Never turn a clock jump or a
        # misconfigured time zone into a large change in heating suspension.
        return offset if source == 'boot' and offset is not None and abs(offset) <= 60 else 0

    def state_changed(self):
        """Debounced private save of the device's own last settings."""
        source, _offset = self.device_clock()
        if source != self._clock_source:
            # Source name only (na/boot/nuvia/...), never the time value.
            _LOGGER.info('Cosa Local: device clock source %s -> %s', self._clock_source, source)
            self._clock_source = source
        if self.device_store is None or self.closed:
            return
        self._state_revision += 1
        if self._save_task and not self._save_task.done():
            return

        async def save():
            await asyncio.sleep(2)
            while not self.closed:
                revision = self._state_revision
                try:
                    await self._write_state()
                except (OSError, ValueError) as err:
                    _LOGGER.error('Cosa Local could not save device state (%s)', type(err).__name__)
                if revision == self._state_revision:
                    break

        self._save_task = self.create_task(save(), 'cosa_local_save_state')

    async def _write_state(self):
        """One write at a time, so an older state never replaces a newer one."""
        await self._state_lock.acquire()
        try:
            write = asyncio.ensure_future(self.executor(self.device_store.save_state, self.auto.state.to_json()))
        except BaseException:
            self._state_lock.release()
            raise
        # A disk write cannot be stopped: the next one waits for it even if this
        # caller is cancelled.
        write.add_done_callback(lambda _: self._state_lock.release())
        try:
            await asyncio.shield(write)
        except asyncio.CancelledError:
            await asyncio.wait({write})  # unlike gather, never cancels the write
            raise

    async def save_unconfirmed(self, fields):
        """Controller: the settings a command may change, stored with the last reported ones."""
        state = self.auto.state
        before, state.unconfirmed = state.unconfirmed, fields
        try:
            await self._write_state()
        except ValueError:
            state.unconfirmed = before
            raise OSError('device state not saved') from None
        except BaseException:
            state.unconfirmed = before
            raise

    # HA sets this to entry.async_create_task so shutdown waits for the saves.
    create_task = staticmethod(lambda coro, name: asyncio.ensure_future(coro))

    def paired(self, auth):
        if self.device_store is None:
            return

        async def save():
            try:
                profile = await self.executor(self.device_store.load)
                profile['peer'] = {
                    'client_id': auth.client_id,
                    'credential_digest_sha256': auth.credentials_sha256.hex(),
                }
                if auth.credentials_salt is not None:
                    profile['peer']['credential_salt'] = auth.credentials_salt.hex()
                await self.executor(self.device_store.save, profile)
                _LOGGER.info('Cosa Local: device paired')
            except (OSError, ValueError) as err:
                _LOGGER.error('Cosa Local could not save device pairing (%s)', type(err).__name__)

        # Keep a reference so the task is not garbage-collected mid-save.
        self._pair_task = self.create_task(save(), 'cosa_local_save_pairing')

    def open_pairing(self, seconds=PAIRING_SECONDS):
        if self.closed or self.auto is None:
            raise ValueError('automatic device entry required')
        self.backend.open_pairing(seconds)
        self._bind_known_device()
        self.refresh()

    def _bind_known_device(self):
        """Only the device's configured LAN address may use an open pairing window."""
        if self.pairing_ip:
            self.backend.bind_pairing(self.pairing_ip)

    async def native_setup(self, ssid, password, bssid, host, timeout=90):
        """ESPTouch + local /configure, as the vendor app does, but to HA.

        Requires the device in Wi-Fi setup mode (combi unit Wi-Fi button 5 s,
        or thermostat menu P08). Opens pairing first so the next login is
        accepted. The Wi-Fi password is used once and never stored.
        """
        if self.closed or self.auto is None:
            raise ValueError('automatic device entry required')
        self.open_pairing()
        self.provisioning = 'esptouch'
        self.refresh()
        # Without a device IP the window trusts the first login from any LAN
        # address until it is bound to the device that answered. If no device
        # answered, it must not stay open unbound for the full 10 minutes.
        bound = bool(self.pairing_ip)
        try:
            try:
                found = await esptouch.provision(ssid, password, bssid, host, timeout=timeout)
            except esptouch.MultipleAnswersError:
                # Nothing is sent to either; the unbound window closes below.
                self.provisioning = 'conflict'
                return {'result': 'conflict'}
            if found is None:
                self.provisioning = 'esptouch_timeout'
                return {'result': 'esptouch_timeout'}
            # A configured device address must match the answer; never hand the
            # endpoint id to another LAN host that replied first.
            if self.pairing_ip and found.ip != self.pairing_ip:
                self.provisioning = 'esptouch_ip_mismatch'
                return {'result': 'esptouch_ip_mismatch'}
            # Only the device that answered may use the open pairing window.
            self.backend.bind_pairing(found.ip)
            bound = True
            self.provisioning = 'configure'
            ok = await native_config.configure(found.ip, self.auto.identity.endpoint, host)
            self.provisioning = 'configured' if ok else 'configure_failed'
            return {'result': self.provisioning, 'device_ip': found.ip}
        finally:
            if not bound and not self.closed:
                self.backend.close_pairing()
            self.refresh()

    def listener_failed(self):
        """The MQTT listener stopped for good; the entry stays loaded but deaf."""
        if not self.closed and self.on_listener_failed is not None:
            self.on_listener_failed()

    def add_listener(self, callback):
        self._listeners.add(callback)
        return lambda: self._listeners.discard(callback)

    def refresh(self, _now=None):
        if self.closed:
            return
        if self.simulation:
            self.backend.tick()
        self.backend.expire_pairing()
        data = (
            self.snapshot(),
            tuple(sorted(self.controller.live.sensors.items())),
            tuple(self.diagnostics().items()),
            self.controller.live.health.get('combiState'),
            self.device_clock(),
            tuple((self.flow_report or {}).items()),
        )
        if data != self._last:
            self._last = data
            for callback in tuple(self._listeners):
                try:
                    callback()
                except Exception as err:
                    # Class names only (no message, which could carry device values), but enough to find the entity.
                    _LOGGER.error(
                        'Cosa Local entity update failed (%s in %s)',
                        type(err).__name__,
                        getattr(callback, '__qualname__', '?'),
                    )

    async def guarded_manual(self, profile, permit):
        """The guard's own correction. Its profile was chosen from the state (and
        program) of this moment, so it does not wait for a program save."""
        if self.closed:
            raise RuntimeError('Entry closed')
        revision = self.controller.control_revision()
        try:
            return await self.controller.execute_if_revision(
                revision, 'manual', profile=profile, _permit=lambda: not self.closed and permit()
            )
        finally:
            self.refresh()

    def meant(self, operation, parameters):
        """What to send. While HA runs the weekly program, "weekly program" is the
        way back to it: the thermostat's own mode would be put back to manual."""
        control = self.local_control
        profile = control.running_profile() if operation == 'schedule' and control is not None else None
        return (operation, parameters) if profile is None else ('manual', {'profile': profile})

    async def execute(self, operation, **parameters):
        """A native HA service call, bound to the session and state it was made in."""
        if self.closed:
            raise RuntimeError('Entry closed')
        operation, parameters = self.meant(operation, parameters)
        try:
            return await self.controller.execute_request(operation, **parameters)
        finally:
            self.refresh()

    async def resync(self):
        """Let the thermostat reconnect and report its state after an unconfirmed
        write. False when nothing is unconfirmed. Sends no heating command."""
        if self.closed:
            raise Unavailable('Entry closed')
        if not self.simulation and self.auto is None:
            # A manually approved entry could not log in again by itself.
            raise ApprovalRequired('automatic startup mode required')
        if not self.controller.review_required:
            return False
        if self.simulation or self.controller.needs_new_session:
            await self.backend.drop_session()
        self.refresh()
        return True

    def approve(self):
        if self.closed or self.simulation or self.plan is None:
            raise ValueError('Physical entry and startup plan required')
        self.backend.approve_startup(self.plan, ttl=120)

    async def reconcile(self):
        if self.closed:
            raise RuntimeError('Entry closed')
        await self.controller.reconcile()
        self.refresh()

    async def close(self):
        self.closed = True
        if self.remove_tick:
            self.remove_tick()
            self.remove_tick = None
        if self.remove_control_tick:
            self.remove_control_tick()
            self.remove_control_tick = None
        if self.remove_flow_tick:
            self.remove_flow_tick()
            self.remove_flow_tick = None
        try:
            try:
                await self.backend.close()
            finally:
                # MQTT, local helpers and persistence own separate resources.
                # A failure (or cancellation) in one must not skip the others.
                try:
                    if self.services is not None:
                        await self.services.close()
                finally:
                    if self._pair_task is not None and not self._pair_task.done():
                        await asyncio.wait({self._pair_task}, timeout=5)  # do not lose a pairing
                    if self.device_store is not None and self.auto is not None:
                        if self._save_task and not self._save_task.done():
                            # Let an active write finish before the final save.
                            if not self._state_lock.locked():
                                self._save_task.cancel()
                            await asyncio.gather(self._save_task, return_exceptions=True)
                        try:
                            await self._write_state()
                        except (OSError, ValueError) as err:
                            _LOGGER.error('Cosa Local could not save device state (%s)', type(err).__name__)
        finally:
            self._listeners.clear()


def p_identity(template):
    return DeviceIdentity(**template['identity'])


async def create_runtime(config_dir, data, executor):
    """Load existing entry storage; automatic mode restates last reported state."""
    if data.get('kind') not in (DEMO, PHYSICAL):
        raise ValueError('Unknown configuration kind')
    path = await executor(entry_directory, config_dir, data['storage'])
    store = FilePendingStore(path)
    if data['kind'] == DEMO:
        backend = DemoPeer(store)
        runtime = EntryRuntime(backend, DEMO)
        try:
            await backend.start()
        except BaseException:
            await runtime.close()
            raise
    elif data.get('format') == 3:
        device_store = DeviceStore(path)
        profile = await executor(device_store.load)
        stored_state = await executor(device_store.load_state)
        context = await executor(device_store.tls_context)
        template = profile['template']
        auto = AutoStartup(template, DeviceState(p_identity(template), stored_state))
        auth = DeviceStore.peer_auth(profile)
        holder = {}
        backend = LocalMQTT(
            auto.identity,
            auth,
            context,
            store,
            auto=auto,
            # Unpaired with no device IP: pairing opens only from the admin step.
            pairing_until=None if auth or not profile['services']['clients'] else monotonic() + PAIRING_SECONDS,
            on_paired=lambda a: holder['runtime'].paired(a),
            on_state=lambda: holder['runtime'].state_changed(),
            on_fatal=lambda: holder['runtime'].listener_failed(),
            auto_reconcile=True,
        )
        backend.controller.combi_fallback = auto.combi_settings
        svc = profile['services']
        services = (
            LocalServices(profile['host'], dns=svc['dns'], clock=svc['clock'], clients=svc['clients'])
            if svc['dns'] or svc['clock']
            else None
        )
        runtime = EntryRuntime(
            backend, PHYSICAL, None, auto=auto, services=services, store=device_store, executor=executor
        )
        runtime.pairing_ip = svc['clients'][0] if svc['clients'] else None
        if auth is None:
            runtime._bind_known_device()
        holder['runtime'] = runtime
        backend.controller.save_unconfirmed = runtime.save_unconfirmed
        try:
            await backend.start(profile['host'], profile['port'])
            if services is not None:
                # Optional helpers; a busy port is reported, MQTT keeps running.
                await services.start()
        except BaseException:
            await runtime.close()
            raise
    else:
        enrollment = await executor(load_enrollment, config_dir, data['profile'])
        holder = {}
        backend = LocalMQTT(
            enrollment.identity,
            enrollment.auth,
            enrollment.context,
            store,
            on_fatal=lambda: holder['runtime'].listener_failed(),
        )
        runtime = EntryRuntime(backend, PHYSICAL, enrollment.plan)
        holder['runtime'] = runtime
        backend.enable_discovery(enrollment.plan)
        try:
            await backend.start(enrollment.host, enrollment.port)
        except BaseException:
            await runtime.close()
            raise
    return runtime
