"""Setup and Configure dialogs. No raw secrets or protocol messages in UI data."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from time import monotonic, time
from typing import Any

import probatio as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState, FlowType
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from . import flow_options, gas_ha, outdoor_choice, wifi_scan
from .bootstrap_file import StartupFileError, read_bootstrap
from .const import DEFAULT_BOOTSTRAP, DEMO, DOMAIN, PAIRING_SECONDS, PHYSICAL
from .device_store import DeviceStore
from .network_preflight import check_ports
from .private import create_entry_directory, entry_directory, remove_entry_directory
from .protocol_core.addresses import lan_ipv4
from .protocol_core.bootstrap import fresh_template
from .protocol_core.esptouch import MultipleAnswersError
from .protocol_core.pending_file import FilePendingStore
from .statistics import UNLIMITED, kept_days

_PASSWORD_SELECTOR = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))

HISTORY_MINUTES = (15, 30, 60, 120)
HISTORY_DAYS = (7, 30, 90, 180, UNLIMITED)

# After the Wi-Fi setup the device restarts its network and logs in by itself.
CONNECT_SECONDS = 3 * 60
# A device that logged in but reports no complete state yet still counts.
REPORT_SECONDS = 30
# Shorter than the pairing window: once that has closed, a device that was
# connected all along would look like the answer.
PAIRING_WAIT_SECONDS = PAIRING_SECONDS - 10

FROM_SETUP = {'source': 'setup'}  # starts the options dialog at "connect your Cosa"

# Placeholders are shown as they are, in whatever language the user reads.
YES, NO, UNKNOWN = '✓', '✗', '–'


# ---- addresses and ports --------------------------------------------------


def _private_ipv4(value: str) -> str:
    """An address the user typed: RFC 1918 only (see protocol_core.addresses)."""
    return lan_ipv4(value)


def _typed_ip(user_input: dict, key: str = 'device_ip') -> str:
    """The optional Cosa address; a cleared field is missing from the input."""
    return (user_input.get(key) or '').strip()


def _optional_text(key: str, value: str | None) -> vol.Optional:
    """Optional text field filled with ``value`` that the user can also clear.

    Not a default: the dialog leaves out an empty field, and a default would
    then silently put the old value back.
    """
    return vol.Optional(key, description={'suggested_value': value or ''})


async def _source_ip(hass) -> str:
    try:
        from homeassistant.components.network import async_get_source_ip

        return await async_get_source_ip(hass) or ''
    except Exception:  # network helper unavailable: the user enters the address
        return ''


async def _other_entries(hass, own_id: str | None = None) -> list[tuple[Any, dict]]:
    """(entry, device profile) of the other Cosa entries; unreadable ones are left out."""

    def load(entry):
        return DeviceStore(entry_directory(hass.config.config_dir, entry.data['storage'])).load()

    found = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == own_id or entry.data.get('format') != 3:
            continue
        try:
            found.append((entry, await hass.async_add_executor_job(load, entry)))
        except (OSError, ValueError, KeyError):
            continue
    return found


async def _device_ip_error(hass, device_ip: str, host: str, own_id: str | None = None) -> str | None:
    """Why this cannot be the address of the Cosa, or None."""
    if device_ip == host:
        return 'own_address'
    if any(device_ip in profile['services']['clients'] for _entry, profile in await _other_entries(hass, own_id)):
        return 'address_in_other_entry'
    return None


async def _own_services(hass, host: str) -> set[str]:
    """Which of the checked ports the running Cosa Local entries hold on this address."""
    held = set()
    for entry, profile in await _other_entries(hass):
        if profile['host'] != host or entry.state is not ConfigEntryState.LOADED:
            continue
        held.add('mqtt')
        services = entry.runtime_data.services
        if services is not None:
            held |= {'dns_udp', 'dns_tcp'} if services.status['dns_running'] else set()
            held |= {'clock'} if services.status['clock_running'] else set()
    return held


async def _port_status(hass, host: str, device: str | None = None) -> dict[str, str]:
    """check_ports(), with 'own' for ports that Cosa Local itself uses."""
    status = await hass.async_add_executor_job(check_ports, host, device)
    if 'in_use' in status.values():
        for name in await _own_services(hass, host):
            if status.get(name) == 'in_use':
                status[name] = 'own'
    return status


def _service_errors(status: dict, dns: bool, clock: bool) -> dict:
    """Field errors for enabled DNS/clock helpers whose port is taken."""
    errors = {}
    if dns and (status.get('dns_udp') != 'available' or status.get('dns_tcp') != 'available'):
        errors['dns'] = 'port_busy'
    if clock and status.get('clock') != 'available':
        errors['clock'] = 'port_busy'
    return errors


async def _busy_ports(hass, host: str, dns: bool, clock: bool) -> dict:
    """Form errors for enabled helpers whose port is already taken on host.

    Point-in-time bind test only (released at once); a free port can still be
    taken later, which the runtime then reports as a Repairs issue.
    """
    if not (dns or clock):
        return {}
    try:
        status = await hass.async_add_executor_job(check_ports, host)
    except (ValueError, OSError):
        return {}
    return _service_errors(status, dns, clock)


async def _new_host_errors(hass, host: str, services: dict | None = None) -> dict:
    """Form errors for a new Home Assistant address: it must belong to this
    machine, the MQTT port 8883 must be free there, and so must the ports of
    the enabled DNS/clock helpers."""
    try:
        status = await _port_status(hass, host)
    except (ValueError, OSError):
        return {'host': 'address_check_failed'}
    if 'address_unavailable' in status.values():
        return {'host': 'address_not_on_host'}
    mqtt = {'available': None, 'in_use': 'mqtt_port_busy', 'own': 'host_in_other_entry'}.get(
        status.get('mqtt'), 'address_check_failed'
    )
    if mqtt is not None:
        return {'host': mqtt}
    services = services or {}
    if _service_errors(status, bool(services.get('dns')), bool(services.get('clock'))):
        return {'host': 'port_busy'}
    return {}


# ---- statistics settings --------------------------------------------------


def _number_choice(key: str, numbers: tuple[int, ...]) -> selector.SelectSelector:
    """A choice of numbers with their unit, translated under ``selector.<key>``.

    The dialog marks a choice as selected only when its value is a text, so the
    form works with texts; the numbers are stored (see _history_options).
    """
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[str(number) for number in numbers], translation_key=key, mode=selector.SelectSelectorMode.LIST
        )
    )


def _chosen_days(options) -> int:
    days = kept_days(options)
    return int(days) if days in HISTORY_DAYS else UNLIMITED


def _retention_cutoff(now: float, days: int) -> int:
    """Oldest hour that LocalStatistics.prune() keeps."""
    return int(now // 3600) * 3600 - days * 86400


def _history_options(user_input: dict) -> dict:
    return {
        **user_input,
        'history_minutes': int(user_input['history_minutes']),
        'history_days': int(user_input['history_days']),
    }


# ---- setup ----------------------------------------------------------------


class CosaLocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._checked: dict[str, str] = {}  # last addresses of the network check
        self._check_result: dict[str, str] = {}

    async def async_step_user(self, user_input=None):
        """First step: a menu with translated labels instead of raw kind codes."""
        return self.async_show_menu(step_id='user', menu_options=['fresh', PHYSICAL, DEMO, 'network_check'])

    async def async_step_simulation(self, user_input=None):
        await self.async_set_unique_id(DEMO)
        self._abort_if_unique_id_configured()
        return await self._create_simulation()

    # ---- network check ----

    async def async_step_network_check(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._checked = user_input
            errors, status = await self._check_network(user_input)
            if not errors:
                return self._network_result(status)
        return self.async_show_form(
            step_id='network_check',
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required('host', default=self._checked.get('host') or await _source_ip(self.hass)): str,
                    _optional_text('device', self._checked.get('device')): str,
                }
            ),
        )

    async def _check_network(self, user_input) -> tuple[dict, dict]:
        errors, addresses = {}, {}
        for key in ('host', 'device'):
            typed = _typed_ip(user_input, key)
            try:
                addresses[key] = _private_ipv4(typed) if typed or key == 'host' else None
            except ValueError:
                errors[key] = 'invalid_address'
        if errors:
            return errors, {}
        if addresses['device'] == addresses['host']:
            return {'device': 'own_address'}, {}
        try:
            status = await _port_status(self.hass, addresses['host'], addresses['device'])
        except (ValueError, OSError):
            return {'host': 'address_check_failed'}, {}
        if 'address_unavailable' in status.values():
            return {'host': 'address_not_on_host'}, {}
        return {}, status

    def _network_result(self, status: dict):
        """The verdict in one sentence; the rest as marks that need no language."""

        def mark(*names):
            return YES if all(status.get(name) in ('available', 'own') for name in names) else NO

        device = status.get('device_http')
        self._check_result = {
            'dns': mark('dns_udp', 'dns_tcp'),
            'clock': mark('clock'),
            'device': UNKNOWN if device is None else YES if device == 'tcp_open' else NO,
        }
        verdict = {'available': 'network_ok', 'own': 'network_own', 'in_use': 'network_busy'}
        return self._network_menu(verdict.get(status.get('mqtt'), 'network_failed'))

    def _network_menu(self, step_id: str):
        return self.async_show_menu(
            step_id=step_id, menu_options=['user', 'network_check'], description_placeholders=self._check_result
        )

    async def async_step_network_ok(self, user_input=None):
        return self._network_menu('network_ok')

    async def async_step_network_own(self, user_input=None):
        return self._network_menu('network_own')

    async def async_step_network_busy(self, user_input=None):
        return self._network_menu('network_busy')

    async def async_step_network_failed(self, user_input=None):
        return self._network_menu('network_failed')

    # ---- a real device ----

    async def _network_input(self, user_input):
        """Validated (host, device addresses) of a setup form, or the field errors."""
        errors = {}
        host = None
        clients = []
        try:
            host = _private_ipv4(user_input['host'])
        except ValueError:
            errors['host'] = 'invalid_address'
        try:
            clients = [_private_ipv4(typed)] if (typed := _typed_ip(user_input)) else []
        except ValueError:
            errors['device_ip'] = 'invalid_address'
        errors |= outdoor_choice.errors(self.hass, user_input.get('outdoor_entity'))
        if not errors and clients:
            if error := await _device_ip_error(self.hass, clients[0], host):
                errors['device_ip'] = error
        if not errors:
            errors = await _new_host_errors(self.hass, host)
        return host, clients, errors

    async def _network_fields(self, shown: dict) -> dict:
        """Form fields that both ways of setting up a real device have."""
        return {
            vol.Required('host', default=shown.get('host') or await _source_ip(self.hass)): str,
            _optional_text('device_ip', shown.get('device_ip')): str,
            vol.Optional(
                'outdoor_entity', description={'suggested_value': shown.get('outdoor_entity')}
            ): outdoor_choice.picker(self.hass),
        }

    async def async_step_device(self, user_input=None):
        """A device with a startup file from its earlier setup."""
        errors = {}
        shown = user_input or {}
        name = str(shown.get('bootstrap') or DEFAULT_BOOTSTRAP).strip()
        if user_input is not None:
            host, clients, errors = await self._network_input(user_input)
            if not errors:
                try:
                    template = await self.hass.async_add_executor_job(read_bootstrap, self.hass.config.config_dir, name)
                except FileNotFoundError:
                    errors['bootstrap'] = 'bootstrap_missing'
                except OSError:
                    errors['bootstrap'] = 'bootstrap_unreadable'
                except StartupFileError as err:
                    errors['bootstrap'] = err.reason
                except ValueError:
                    errors['bootstrap'] = 'bootstrap_invalid'
                else:
                    return await self._create_device(template, host, clients, user_input, Path(name).name)
        schema = vol.Schema({vol.Required('bootstrap', default=name): str, **await self._network_fields(shown)})
        return self.async_show_form(
            step_id='device', data_schema=schema, errors=errors, description_placeholders={'file': name[:120]}
        )

    async def async_step_fresh(self, user_input=None):
        """A new or factory-reset device: ids are generated here, no startup file is needed."""
        errors = {}
        if user_input is not None:
            host, clients, errors = await self._network_input(user_input)
            if not errors:
                template = fresh_template(self.hass.config.time_zone or 'UTC')
                return await self._create_device(template, host, clients, user_input, None)
        return self.async_show_form(
            step_id='fresh', errors=errors, data_schema=vol.Schema(await self._network_fields(user_input or {}))
        )

    async def _create_device(self, template, host, clients, user_input, bootstrap):
        await self.async_set_unique_id(template['identity']['endpoint'])
        self._abort_if_unique_id_configured()
        try:
            token = await self._new_directory(lambda path: DeviceStore(path).create(template, host, clients=clients))
        except (OSError, ValueError, RuntimeError, ImportError):
            return self.async_abort(reason='storage_error')
        source = user_input.get('outdoor_entity')
        return self.async_create_entry(
            title=self._free_title(),
            # The startup file's name only, to remind the owner to delete it (Repairs).
            data={'kind': PHYSICAL, 'storage': token, 'format': 3, 'bootstrap': bootstrap},
            options={'outdoor_entity': source} if source else None,
        )

    async def _create_simulation(self):
        try:
            token = await self._new_directory()
        except (OSError, ValueError, RuntimeError):
            return self.async_abort(reason='storage_error')
        return self.async_create_entry(title=self._simulation_title(), data={'kind': DEMO, 'storage': token})

    async def _new_directory(self, fill: Callable[[Path], Any] | None = None) -> str:
        """The private files of a new entry, complete or not there at all."""
        run, config_dir = self.hass.async_add_executor_job, self.hass.config.config_dir
        token = await run(create_entry_directory, config_dir)
        try:
            path = await run(entry_directory, config_dir, token)
            if fill is not None:
                await run(fill, path)
            await self._new_marker(path)
        except BaseException:
            with suppress(OSError, ValueError):
                await run(remove_entry_directory, config_dir, token)
            raise
        return token

    @staticmethod
    async def _new_marker(path) -> None:
        # Only this new-entry flow creates a new private marker. Setup/reload
        # never repairs a lost marker or silently clears an uncertain write.
        store = FilePendingStore(path)
        await store.provision_new()
        await store.save_pending(False)

    def _free_title(self) -> str:
        """``Cosa Local``, then ``Cosa Local 2``: two devices must not look the same."""
        used = {entry.title for entry in self.hass.config_entries.async_entries(DOMAIN)}
        title, number = 'Cosa Local', 2
        while title in used:
            title, number = f'Cosa Local {number}', number + 1
        return title

    def _simulation_title(self) -> str:
        """Entry title in HA's language (Turkish or English)."""
        language = str(getattr(self.hass.config, 'language', '') or '').lower()
        return 'Cosa Local (Simülasyon)' if language.startswith('tr') else 'Cosa Local (Simulation)'

    async def async_on_create_entry(self, result):
        """Go on with connecting the device: a new entry alone does nothing yet."""
        entry = result['result']
        runtime = getattr(entry, 'runtime_data', None)
        if entry.state is ConfigEntryState.LOADED and runtime is not None and runtime.auto is not None:
            options = await self.hass.config_entries.options.async_init(entry.entry_id, context=FROM_SETUP)
            result['next_flow'] = (FlowType.OPTIONS_FLOW, options['flow_id'])
        return result

    # ---- change of the Home Assistant address ----

    async def async_step_reconfigure(self, user_input=None):
        """Change the HA LAN address (new TLS certificate, profile host) and reload."""
        entry = self._get_reconfigure_entry()
        if entry.data.get('kind') != PHYSICAL or entry.data.get('format') != 3:
            return self.async_abort(reason='reconfigure_unsupported')
        try:
            path = await self.hass.async_add_executor_job(
                entry_directory, self.hass.config.config_dir, entry.data['storage']
            )
            store = DeviceStore(path)
            profile = await self.hass.async_add_executor_job(store.load)
        except (OSError, ValueError, KeyError):
            return self.async_abort(reason='reconfigure_failed')
        errors = {}
        if user_input is not None:
            try:
                host = _private_ipv4(user_input['host'])
            except ValueError:
                errors['host'] = 'invalid_address'
            else:
                if host != profile['host']:
                    errors.update(await _new_host_errors(self.hass, host, profile['services']))
            changed = not errors and host != profile['host']
            if changed:
                # Only a new address needs a new TLS certificate.
                try:
                    await self.hass.async_add_executor_job(store.change_host, host)
                except (OSError, ValueError):
                    return self.async_abort(reason='reconfigure_failed')
            if not errors:
                # The same address keeps its certificate: say so instead of "changed".
                return self.async_update_reload_and_abort(
                    entry, reason='reconfigure_successful' if changed else 'reconfigure_unchanged'
                )
        default = (user_input or {}).get('host') or profile['host']
        return self.async_show_form(
            step_id='reconfigure', errors=errors, data_schema=vol.Schema({vol.Required('host', default=default): str})
        )

    # ---- options ----

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry) -> bool:
        """The simulation has nothing to configure: no button for it."""
        return config_entry.data.get('kind') != DEMO

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return CosaLocalOptionsFlow()


# ---- Configure ------------------------------------------------------------


class CosaLocalOptionsFlow(config_entries.OptionsFlow):
    """Admin-only options. Automatic entries: connecting the device, services, preferences."""

    CONNECTION_STEPS = ['native', 'pair', 'services']
    PREFERENCE_STEPS = ['outdoor', 'gas', 'flow', 'control', 'history']

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None  # Wi-Fi setup, or waiting for the device
        self._wifi_result = ''
        self._wifi_error: dict[str, str] = {}  # why the last attempt failed
        self._pairing_runtime = None  # its pairing window was opened by this dialog
        self._wifi_typed: dict[str, str] = {}
        self._networks: list[wifi_scan.Network] | None = None
        self._wait_seconds = CONNECT_SECONDS
        self._connected = False
        self._history: dict | None = None  # chosen but not yet saved statistics settings
        self._history_cutoff: datetime | None = None

    def _loaded_runtime(self):
        """Runtime of a still loaded entry; None if it unloaded during the flow."""
        entry = self.config_entry
        return entry.runtime_data if entry.state is ConfigEntryState.LOADED else None

    @callback
    def async_remove(self) -> None:
        """The dialog is over: end the permission to connect that it gave.

        Until then the thermostat's former login would be refused. A device that
        has received the new address keeps the permission: it is about to use it.
        """
        runtime = self._pairing_runtime
        if runtime is not None and not runtime.closed and not self._connected and self._wifi_result != 'configured':
            runtime.backend.close_pairing()
            runtime.refresh()

    # ---- first page ----

    async def async_step_init(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None:
            return self.async_abort(reason='entry_unavailable')
        if runtime.auto is None:
            return await self.async_step_legacy(user_input)
        follows_setup, status = self._follows_setup(), runtime.diagnostics()
        if follows_setup and not status.get('connected'):
            return await self.async_step_connect()
        if status.get('live_ready'):
            return await self.async_step_init_ready()
        if status.get('connected'):
            return await self.async_step_init_starting()
        return await self.async_step_init_waiting()

    def _follows_setup(self) -> bool:
        """Whether this dialog opened right after the entry was created.

        The frontend is told to continue the dialog that setup prepared, but it
        starts a new one instead; that one then takes the prepared one's place.
        """
        if self.context.get('source') == FROM_SETUP['source']:
            return True
        manager = self.hass.config_entries.options
        prepared = [
            flow['flow_id']
            for flow in manager.async_progress_by_handler(self.config_entry.entry_id)
            if flow['context'].get('source') == FROM_SETUP['source']
        ]
        for flow_id in prepared:
            manager.async_abort(flow_id)
        return bool(prepared)

    # One page per connection state, because only whole texts are translated.

    async def async_step_init_ready(self, user_input=None):
        return self.async_show_menu(step_id='init_ready', menu_options=self.PREFERENCE_STEPS + self.CONNECTION_STEPS)

    async def async_step_init_starting(self, user_input=None):
        return self.async_show_menu(step_id='init_starting', menu_options=self.PREFERENCE_STEPS + self.CONNECTION_STEPS)

    async def async_step_init_waiting(self, user_input=None):
        return self.async_show_menu(step_id='init_waiting', menu_options=self.CONNECTION_STEPS + self.PREFERENCE_STEPS)

    # ---- connecting the device ----

    async def async_step_connect(self, user_input=None):
        """Second part of the setup, right after the entry was created."""
        return self.async_show_menu(step_id='connect', menu_options=['native', 'pair', 'connect_later'])

    async def async_step_connect_later(self, user_input=None):
        return self.async_abort(reason='connect_later')

    async def async_step_pair(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None:
            return self.async_abort(reason='entry_unavailable')
        # Without a device IP the window trusts the first device that logs in:
        # the same step, shown with that warning.
        step_id = 'pair' if runtime.pairing_ip else 'pair_unbound'
        errors = {}
        if user_input is not None:
            if user_input.get('confirm') is True:
                self._pairing_runtime, self._wifi_result = runtime, ''
                runtime.open_pairing()
                self._wait_seconds = PAIRING_WAIT_SECONDS
                return await self.async_step_wait_pairing()
            errors['base'] = 'acknowledge_required'
        return self.async_show_form(
            step_id=step_id, errors=errors, data_schema=vol.Schema({vol.Required('confirm', default=False): bool})
        )

    async def async_step_pair_unbound(self, user_input=None):
        return await self.async_step_pair(user_input)

    async def async_step_wait_pairing(self, user_input=None):
        return await self._wait('wait_pairing')

    async def async_step_wait_device(self, user_input=None):
        return await self._wait('wait_device')

    async def _wait(self, step_id: str):
        """Progress page until the device has logged in or the time is over."""
        runtime = self._loaded_runtime()
        if self._task is None:
            if runtime is None:
                return self.async_abort(reason='entry_unavailable')
            self._task = self.hass.async_create_background_task(
                _device_connected(runtime, self._wait_seconds), 'cosa_local_wait_for_device'
            )
        if not self._task.done():
            return self.async_show_progress(step_id=step_id, progress_action=step_id, progress_task=self._task)
        self._connected = not self._task.cancelled() and self._task.exception() is None and self._task.result()
        self._task = None
        return self.async_show_progress_done(next_step_id='wait_done')

    async def async_step_wait_done(self, user_input=None):
        if self._connected:
            return self.async_abort(reason='connected')
        return await self.async_step_not_connected()

    async def async_step_not_connected(self, user_input=None):
        return self.async_show_menu(step_id='not_connected', menu_options=['native', 'pair', 'connect_later'])

    async def async_step_native(self, user_input=None):
        """Wi-Fi setup: hand the device the network and this Home Assistant's address."""
        if self._task is None:
            # Reloading the page leaves the sending behind: show that one again.
            self._task = _wifi_tasks(self.hass).get(self.config_entry.entry_id)
        runtime = self._loaded_runtime()
        if self._task is None:
            if runtime is None:
                return self.async_abort(reason='entry_unavailable')
            if user_input is None:
                return await self._wifi_form(self._wifi_error)
            if errors := self._wifi_errors(user_input):
                return await self._wifi_form(self._password_again(errors))
            try:
                profile = await self.hass.async_add_executor_job(runtime.device_store.load)
            except (OSError, ValueError, KeyError):
                return self.async_abort(reason='storage_error')
            self._wifi_error = {}
            self._start_wifi_setup(runtime, user_input.get('password', ''), profile['host'])
        self._pairing_runtime = runtime
        if not self._task.done():
            return self.async_show_progress(step_id='native', progress_action='native_setup', progress_task=self._task)
        self._wifi_result = _wifi_outcome(self._task)
        self._task = None
        return self.async_show_progress_done(next_step_id='native_done')

    def _start_wifi_setup(self, runtime, password: str, host: str) -> None:
        tasks, entry_id = _wifi_tasks(self.hass), self.config_entry.entry_id
        self._task = tasks[entry_id] = self.hass.async_create_background_task(
            runtime.native_setup(self._wifi_typed['ssid'], password, self._wifi_typed['bssid'], host),
            'cosa_local_wifi_setup',
        )
        self._task.add_done_callback(lambda _task: tasks.pop(entry_id, None))

    def _wifi_errors(self, user_input: dict) -> dict[str, str]:
        """Checks the form and keeps what was typed, except the password:
        it is never sent back to the browser."""
        name, bssid = user_input.get('ssid', ''), user_input.get('bssid', '')
        password, open_network = user_input.get('password', ''), user_input.get('open_network') is True
        self._wifi_typed = {'ssid': name, 'bssid': bssid, 'open_network': open_network}
        if not name or len(name.encode()) > 32:
            return {'ssid': 'invalid_wifi'}
        if len(password.encode()) > 64:
            return {'password': 'invalid_wifi_password'}
        if bool(password) == open_network:
            return {'password': 'password_not_expected' if password else 'password_missing'}
        try:
            self._wifi_typed['bssid'] = wifi_scan.clean_bssid(bssid)
        except ValueError:
            return {'bssid': 'invalid_bssid'}
        if user_input.get('confirm') is not True:
            return {'base': 'wifi_mode_required'}
        return {}

    def _password_again(self, errors: dict[str, str]) -> dict[str, str]:
        """The form comes back without the password: say so at the field."""
        if self._wifi_typed.get('open_network'):
            return errors
        return {'password': 'retype_password', **errors}

    async def _wifi_form(self, errors: dict[str, str]):
        if self._networks is None:
            self._networks = await wifi_scan.nearby_networks(self.hass)
        bssid = str
        if self._networks:
            bssid = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value=network.bssid, label=f'{network.name} ({network.bssid})')
                        for network in self._networks
                    ],
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )
        typed = self._wifi_typed
        return self.async_show_form(
            step_id='native',
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required('ssid', default=typed.get('ssid', '')): str,
                    vol.Optional('password', default=''): _PASSWORD_SELECTOR,
                    vol.Required('open_network', default=typed.get('open_network', False)): bool,
                    vol.Required('bssid', default=typed.get('bssid', '')): bssid,
                    vol.Required('confirm', default=False): bool,
                }
            ),
        )

    async def async_step_native_done(self, user_input=None):
        if self._wifi_result == 'configured':
            self._wait_seconds = CONNECT_SECONDS
            return await self.async_step_wait_device()
        # Back to the form with the reason: usually one field needs correcting.
        self._wifi_error = self._password_again({'base': 'native_' + self._wifi_result})
        return await self._wifi_form(self._wifi_error)

    # ---- local DNS and clock ----

    async def async_step_services(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None:
            return self.async_abort(reason='entry_unavailable')
        store = runtime.device_store
        try:
            profile = await self.hass.async_add_executor_job(store.load)
        except (OSError, ValueError, KeyError):
            return self.async_abort(reason='storage_error')
        old = profile['services']
        errors = {}
        if user_input is not None:
            clients, errors = await self._services_input(user_input, profile)
            if not errors:
                profile['services'] = {'dns': user_input['dns'], 'clock': user_input['clock'], 'clients': clients}
                try:
                    await self.hass.async_add_executor_job(store.save, profile)
                except (OSError, ValueError):
                    return self.async_abort(reason='storage_error')
                self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
                # OptionsFlow results replace entry.options: keep the flow and
                # control settings, only the device profile changed here.
                return self.async_create_entry(data=dict(self.config_entry.options))
        shown = user_input or {'device_ip': (old['clients'] or [''])[0], 'dns': old['dns'], 'clock': old['clock']}
        return self.async_show_form(
            step_id='services',
            errors=errors,
            data_schema=vol.Schema(
                {
                    _optional_text('device_ip', shown.get('device_ip')): str,
                    vol.Required('dns', default=shown['dns']): bool,
                    vol.Required('clock', default=shown['clock']): bool,
                }
            ),
        )

    async def _services_input(self, user_input: dict, profile: dict) -> tuple[list[str], dict]:
        """Validated device addresses, or the field errors."""
        old = profile['services']
        try:
            clients = [_private_ipv4(typed)] if (typed := _typed_ip(user_input)) else []
        except ValueError:
            return [], {'device_ip': 'invalid_address'}
        if clients and clients != old['clients']:
            error = await _device_ip_error(self.hass, clients[0], profile['host'], self.config_entry.entry_id)
            if error:
                return [], {'device_ip': error}
        # Only helpers being switched on now: running ones hold their own port.
        errors = await _busy_ports(
            self.hass, profile['host'], user_input['dns'] and not old['dns'], user_input['clock'] and not old['clock']
        )
        return clients, errors

    # ---- statistics ----

    async def async_step_history(self, user_input=None):
        options = {**self.config_entry.options, **(self._history or {})}
        if user_input is not None:
            self._history = _history_options(user_input)
            self._history_cutoff = self._deleted_before(self._history['history_days'])
            if self._history_cutoff is not None:
                return await self.async_step_history_confirm()
            return await self.async_step_history_apply()
        return self.async_show_form(
            step_id='history',
            data_schema=vol.Schema(
                {
                    vol.Required('history_enabled', default=options.get('history_enabled', True)): bool,
                    vol.Required('history_outdoor', default=options.get('history_outdoor', True)): bool,
                    vol.Required('history_minutes', default=str(options.get('history_minutes', 15))): _number_choice(
                        'history_minutes', HISTORY_MINUTES
                    ),
                    vol.Required('history_days', default=str(_chosen_days(options))): _number_choice(
                        'history_days', HISTORY_DAYS
                    ),
                }
            ),
        )

    def _deleted_before(self, days: int) -> datetime | None:
        """Start of what a shorter retention keeps; None when no record is older."""
        if kept_days({'history_days': days}) >= kept_days(self.config_entry.options):
            return None
        statistics = getattr(self._loaded_runtime(), 'statistics', None)
        now = time()
        if statistics is None:  # not readable now: ask rather than delete unseen
            return dt_util.as_local(dt_util.utc_from_timestamp(_retention_cutoff(now, days)))
        # Records may be ahead of a clock that is still wrong after a restart.
        cutoff = _retention_cutoff(max(now, statistics.through or 0), days)
        if min(statistics.hours, default=cutoff) >= cutoff:
            return None
        return dt_util.as_local(dt_util.utc_from_timestamp(cutoff))

    async def async_step_history_confirm(self, user_input=None):
        """Shorter retention deletes records: nothing is saved before a yes."""
        return self.async_show_menu(
            step_id='history_confirm',
            menu_options=['history_apply', 'history'],
            description_placeholders={'date': self._history_cutoff.strftime('%Y-%m-%d %H:%M')},
        )

    async def async_step_history_apply(self, user_input=None):
        return self.async_create_entry(data={**self.config_entry.options, **self._history})

    # ---- preferences ----

    async def async_step_control(self, user_input=None):
        """HA-side control authority (opt-in). Takes effect without a reload."""
        options = dict(self.config_entry.options)
        if user_input is not None:
            options['manual_guard'] = bool(user_input.get('manual_guard'))
            options['ha_schedule'] = bool(user_input.get('ha_schedule'))
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id='control',
            data_schema=vol.Schema(
                {
                    vol.Required('manual_guard', default=bool(options.get('manual_guard'))): bool,
                    vol.Required('ha_schedule', default=bool(options.get('ha_schedule'))): bool,
                }
            ),
        )

    async def async_step_outdoor(self, user_input=None):
        """Where the outdoor temperature comes from (efficiency and flow recommendation; read only)."""
        options = dict(self.config_entry.options)
        # Also when the page opens: an older choice may be one that is refused now.
        shown = options if user_input is None else user_input
        errors = outdoor_choice.errors(self.hass, shown.get('outdoor_entity'))
        if user_input is not None and not errors:
            options.pop('outdoor_entity', None)
            if user_input.get('outdoor_entity'):
                options['outdoor_entity'] = user_input['outdoor_entity']
            return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id='outdoor',
            errors=errors,
            description_placeholders={'source': outdoor_choice.in_use(self.hass, options.get('outdoor_entity'))},
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        'outdoor_entity', description={'suggested_value': shown.get('outdoor_entity')}
                    ): outdoor_choice.picker(self.hass)
                }
            ),
        )

    async def async_step_gas(self, user_input=None):
        """Where the gas use comes from: the Energy page of Home Assistant (read only)."""
        options = dict(self.config_entry.options)
        if user_input is not None:
            return self.async_create_entry(data=gas_ha.merged(options, user_input))
        return self.async_show_form(
            step_id='gas',
            description_placeholders={'source': await gas_ha.in_use(self.hass, options)},
            data_schema=await gas_ha.form(self.hass, options),
        )

    async def async_step_flow(self, user_input=None):
        """Boiler flow temperature curve and optional output entity."""
        excluded = outdoor_choice.own_entities(self.hass, 'number')
        options = dict(self.config_entry.options)
        errors, limits, values = {}, {}, options
        if user_input is not None:
            values = flow_options.flatten(user_input)
            output = values.get(flow_options.OUTPUT)
            errors, limits = flow_options.check(values, self.hass.states.get(output) if output else None, excluded)
            if not errors:
                for key in (flow_options.OUTPUT, flow_options.MODULATION):
                    options.pop(key, None)
                options.update({key: value for key, value in values.items() if value not in (None, '')})
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id='flow',
            errors=errors,
            description_placeholders=limits,
            data_schema=flow_options.form(values, excluded),
        )

    # ---- entries of the first versions, approved by hand ----

    async def async_step_legacy(self, user_input=None):
        runtime = self.config_entry.runtime_data
        if runtime.plan is None:
            return self.async_abort(reason='discovery_only')
        actions = ['approve_startup', 'reconcile']
        errors = {}
        if user_input is not None:
            if user_input['confirm'] is not True:
                errors['base'] = 'acknowledge_required'
            else:
                try:
                    if user_input['action'] == 'approve_startup':
                        runtime.approve()
                        return self.async_abort(reason='startup_approved')
                    await runtime.reconcile()
                    return self.async_abort(reason='reconciled')
                except (OSError, RuntimeError, ValueError):
                    errors['base'] = 'action_unavailable'
        ready = runtime.diagnostics().get('live_ready')
        return self.async_show_form(
            step_id='legacy',
            errors=errors,
            description_placeholders={'connection': YES if ready else NO},
            data_schema=vol.Schema(
                {
                    vol.Required('action', default=actions[0]): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=actions, translation_key='legacy_action', mode=selector.SelectSelectorMode.LIST
                        )
                    ),
                    vol.Required('confirm', default=False): bool,
                }
            ),
        )


# ---- background work of the options dialog --------------------------------


def _wifi_tasks(hass) -> dict[str, asyncio.Task]:
    """Running Wi-Fi setups by entry id. They outlive a reloaded page."""
    return hass.data.setdefault(DOMAIN, {}).setdefault('wifi_setup', {})


def _wifi_outcome(task: asyncio.Task) -> str:
    if task.cancelled():
        return 'cancelled'
    error = task.exception()
    if isinstance(error, MultipleAnswersError):
        return 'conflict'
    return 'error' if error is not None else task.result()['result']


async def _device_connected(runtime, seconds: float) -> bool:
    """Wait until the device has logged in and reported its state."""
    deadline = monotonic() + seconds
    logged_in = None
    while monotonic() < deadline and not runtime.closed:
        status = runtime.diagnostics()
        # While the pairing window is open, a connection is still the old one.
        if status.get('connected') and not status.get('pairing_open'):
            logged_in = logged_in or monotonic()
            if status.get('live_ready') or monotonic() - logged_in > REPORT_SECONDS:
                return True
        else:
            logged_in = None
        await asyncio.sleep(1)
    return False
