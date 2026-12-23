"""Native HA configuration flow. No raw secrets or protocol messages in UI data."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from time import time

import probatio as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from . import flow
from .bootstrap_file import read_bootstrap
from .const import DOMAIN, DEMO, PHYSICAL, DEFAULT_BOOTSTRAP
from .private import create_entry_directory, entry_directory
from .protocol_core.addresses import lan_ipv4
from .protocol_core.pending_file import FilePendingStore
from .protocol_core.bootstrap import TemplateError
from .network_preflight import check_ports


# Words for result codes, mapped before they fill a translation placeholder:
# placeholders are shown verbatim, so raw codes would reach the user.
_WORDS = {
    'tr': {'available': 'boş ✓', 'in_use': 'kullanımda', 'denied': 'izin yok',
           'address_unavailable': 'adres yok', 'error': 'hata',
           'tcp_open': 'açık ✓', 'refused': 'reddetti', 'unreachable': 'ulaşılamıyor',
           'timeout': 'yanıt yok', 'not_tested': 'denenmedi',
           'live': 'Kontrol edilebilir', 'connected': 'Giriş yaptı',
           'pairing': 'İlk giriş bekleniyor', 'waiting': 'Cihaz yok',
           'approved': 'Başlangıç onaylandı', 'authenticated': 'Giriş yaptı'},
    'en': {'available': 'free ✓', 'in_use': 'in use', 'denied': 'not permitted',
           'address_unavailable': 'address not available', 'error': 'error',
           'tcp_open': 'open ✓', 'refused': 'refused', 'unreachable': 'unreachable',
           'timeout': 'no answer', 'not_tested': 'not tested',
           'live': 'Controllable', 'connected': 'Logged in',
           'pairing': 'Waiting for first login', 'waiting': 'No device',
           'approved': 'Startup approved', 'authenticated': 'Logged in'},
}


def _word(hass, code: str) -> str:
    """Display word for a status code in HA's language (Turkish or English)."""
    language = str(getattr(hass.config, 'language', '') or '').lower()
    words = _WORDS['tr' if language.startswith('tr') else 'en']
    return words.get(code, words['error'])


def _bootstrap_error(err: Exception) -> str:
    """Form error key for a start file that could not be imported.

    Only a missing file gets its own message; anything else (wrong place,
    not a regular file, invalid content) means the file is not usable.
    """
    return 'bootstrap_missing' if isinstance(err, FileNotFoundError) else 'bootstrap_invalid'


def _private_ipv4(value: str) -> str:
    """An address the user typed: RFC 1918 only (see protocol_core.addresses)."""
    return lan_ipv4(value)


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


async def _new_host_errors(hass, host: str, services: dict, *, per_service: bool = False) -> dict:
    """Form errors for a new HA address: it must belong to this host, the
    MQTT port 8883 must be free there, and so must the ports of the enabled
    DNS/clock helpers (on their own fields when per_service is set)."""
    try:
        status = await hass.async_add_executor_job(check_ports, host)
    except (ValueError, OSError):
        return {'host': 'address_check_failed'}
    if 'address_unavailable' in status.values():
        return {'host': 'address_not_on_host'}
    if status.get('mqtt') != 'available':
        # Another MQTT broker, or another Cosa Local entry on this address.
        return {'host': 'mqtt_port_busy' if status.get('mqtt') == 'in_use' else 'address_check_failed'}
    errors = _service_errors(status, bool(services.get('dns')), bool(services.get('clock')))
    if errors and not per_service:
        return {'host': 'port_busy'}
    return errors


def _typed_ip(user_input: dict) -> str:
    """The optional Cosa address; a cleared field is missing from the input."""
    return (user_input.get('device_ip') or '').strip()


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
    except Exception:  # network helper unavailable: user enters the address
        return ''


# Outdoor temperature source: a temperature sensor or a weather entity (for
# example the Norwegian Meteorological Institute integration).
_OUTDOOR_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(
    filter=[selector.EntityFilterSelectorConfig(domain='sensor', device_class='temperature'),
            selector.EntityFilterSelectorConfig(domain='weather')]))

HISTORY_MINUTES = (15, 30, 60, 120)
HISTORY_DAYS = (7, 30, 90, 180, 367)


def _number_choice(key: str, numbers: tuple[int, ...]) -> selector.SelectSelector:
    """A choice of numbers with their unit, translated under ``selector.<key>``.

    The dialog marks a choice as selected only when its value is a text, so the
    form works with texts; the numbers are stored (see _history_options).
    """
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=[str(number) for number in numbers], translation_key=key, mode=selector.SelectSelectorMode.LIST))


def _retention_cutoff(now: float, days: int) -> int:
    """Oldest hour that LocalStatistics.prune() keeps."""
    return int(now // 3600) * 3600 - days * 86400


def _history_options(user_input: dict) -> dict:
    return {**user_input, 'history_minutes': int(user_input['history_minutes']),
            'history_days': int(user_input['history_days'])}


class CosaLocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        """First step: a menu with translated labels instead of raw kind codes."""
        return self.async_show_menu(step_id='user', menu_options=['fresh', PHYSICAL, DEMO, 'network_check'])

    async def async_step_simulation(self, user_input=None):
        await self.async_set_unique_id(DEMO)
        self._abort_if_unique_id_configured()
        return await self._create(DEMO)

    async def async_step_network_check(self, user_input=None):
        errors = {}
        typed = user_input or {}
        if user_input is not None:
            try:
                status = await self.hass.async_add_executor_job(check_ports, user_input['host'], user_input.get('device') or None)
                status.setdefault('device_http', 'not_tested')
                self._network_result = {key: _word(self.hass, status.get(key, 'error'))
                                        for key in ('mqtt', 'dns_udp', 'dns_tcp', 'clock', 'device_http')}
                return await self.async_step_network_result()
            except (ValueError, KeyError, TypeError):
                errors['base'] = 'invalid_address'
        return self.async_show_form(step_id='network_check',
            data_schema=vol.Schema({vol.Required('host', default=typed.get('host') or await _source_ip(self.hass)): str,
                                    _optional_text('device', typed.get('device')): str}), errors=errors)

    async def async_step_network_result(self, user_input=None):
        """Results in words; the user can go on with the setup or check again."""
        return self.async_show_menu(step_id='network_result', menu_options=['user', 'network_check'],
                                    description_placeholders=getattr(self, '_network_result', None) or {})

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
        if not errors:
            # Same checks as a new address in Reconfigure: on this host, 8883 free.
            errors.update(await _new_host_errors(self.hass, host, {'dns': user_input['dns'], 'clock': user_input['clock']},
                                                 per_service=True))
        return host, clients, errors

    async def async_step_device(self, user_input=None):
        errors = {}
        if user_input is not None:
            host, clients, errors = await self._network_input(user_input)
            if not errors:
                try:
                    template = await self.hass.async_add_executor_job(read_bootstrap, self.hass.config.config_dir, user_input['bootstrap'])
                except (OSError, TemplateError, ValueError) as err:
                    errors['bootstrap'] = _bootstrap_error(err)
                else:
                    await self.async_set_unique_id(template['identity']['endpoint'])
                    self._abort_if_unique_id_configured()
                    return await self._create_device(template, host, user_input['dns'], user_input['clock'], clients,
                                                     Path(user_input['bootstrap']).name,
                                                     {'outdoor_entity': user_input['outdoor_entity']} if user_input.get('outdoor_entity') else None)
        defaults = user_input or {}
        schema = vol.Schema({
            vol.Required('bootstrap', default=defaults.get('bootstrap', DEFAULT_BOOTSTRAP)): str,
            vol.Required('host', default=defaults.get('host') or await _source_ip(self.hass)): str,
            _optional_text('device_ip', defaults.get('device_ip')): str,
            vol.Required('dns', default=defaults.get('dns', False)): bool,
            vol.Required('clock', default=defaults.get('clock', False)): bool,
            vol.Optional('outdoor_entity', description={'suggested_value': defaults.get('outdoor_entity')}): _OUTDOOR_SELECTOR,
        })
        name = str(defaults.get('bootstrap') or DEFAULT_BOOTSTRAP)
        return self.async_show_form(step_id='device', data_schema=schema, errors=errors,
                                    description_placeholders={'file': name[:120]})

    async def async_step_reconfigure(self, user_input=None):
        """Change the HA LAN address (new TLS certificate, profile host) and reload."""
        entry = self._get_reconfigure_entry()
        if entry.data.get('kind') != PHYSICAL or entry.data.get('format') != 3:
            return self.async_abort(reason='reconfigure_unsupported')
        from .device_store import DeviceStore
        try:
            path = await self.hass.async_add_executor_job(entry_directory, self.hass.config.config_dir, entry.data['storage'])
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
                    entry, reason='reconfigure_successful' if changed else 'reconfigure_unchanged')
        default = (user_input or {}).get('host') or profile['host']
        return self.async_show_form(step_id='reconfigure', errors=errors,
                                    data_schema=vol.Schema({vol.Required('host', default=default): str}))

    async def async_step_fresh(self, user_input=None):
        """A new or factory-reset device: ids are generated here, no startup file is needed."""
        errors = {}
        if user_input is not None:
            host, clients, errors = await self._network_input(user_input)
            if not errors:
                from .protocol_core.bootstrap import fresh_template
                template = fresh_template(self.hass.config.time_zone or 'UTC')
                await self.async_set_unique_id(template['identity']['endpoint'])
                self._abort_if_unique_id_configured()
                return await self._create_device(template, host, user_input['dns'], user_input['clock'], clients,
                                                 None, {'outdoor_entity': user_input['outdoor_entity']}
                                                 if user_input.get('outdoor_entity') else None)
        defaults = user_input or {}
        schema = vol.Schema({
            vol.Required('host', default=defaults.get('host') or await _source_ip(self.hass)): str,
            _optional_text('device_ip', defaults.get('device_ip')): str,
            vol.Required('dns', default=defaults.get('dns', False)): bool,
            vol.Required('clock', default=defaults.get('clock', False)): bool,
            vol.Optional('outdoor_entity', description={'suggested_value': defaults.get('outdoor_entity')}): _OUTDOOR_SELECTOR,
        })
        return self.async_show_form(step_id='fresh', data_schema=schema, errors=errors)

    async def _create_device(self, template, host, dns, clock, clients, bootstrap=DEFAULT_BOOTSTRAP, options=None):
        from .device_store import DeviceStore
        try:
            token = await self.hass.async_add_executor_job(create_entry_directory, self.hass.config.config_dir)
            path = await self.hass.async_add_executor_job(entry_directory, self.hass.config.config_dir, token)
            await self.hass.async_add_executor_job(lambda: DeviceStore(path).create(template, host, dns=dns, clock=clock, clients=clients))
            store = FilePendingStore(path)
            await store.provision_new()
            await store.save_pending(False)
        except (OSError, ValueError, RuntimeError, ImportError):
            return self.async_abort(reason='storage_error')
        # The startup file's name only, to remind the owner to delete it (Repairs).
        return self.async_create_entry(title='Cosa Local', data={'kind': PHYSICAL, 'storage': token, 'format': 3,
                                                                 'bootstrap': bootstrap}, options=options)

    async def _create(self, kind, profile=None):
        # Only this new-entry flow creates a new private marker. Setup/reload
        # never repairs a lost marker or silently clears an uncertain write.
        try:
            token = await self.hass.async_add_executor_job(create_entry_directory, self.hass.config.config_dir)
            path = await self.hass.async_add_executor_job(entry_directory, self.hass.config.config_dir, token)
            store = FilePendingStore(path)
            await store.provision_new()
            if kind == DEMO:
                await store.save_pending(False)
        except (OSError, ValueError, RuntimeError):
            return self.async_abort(reason='storage_error')
        data = {'kind': kind, 'storage': token}
        if profile is not None:
            data['profile'] = profile
        return self.async_create_entry(title=self._simulation_title() if kind == DEMO else 'Cosa Local', data=data)

    def _simulation_title(self) -> str:
        """Entry title in HA's language (Turkish or English)."""
        language = str(getattr(self.hass.config, 'language', '') or '').lower()
        return 'Cosa Local (Simülasyon)' if language.startswith('tr') else 'Cosa Local (Simulation)'

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return CosaLocalOptionsFlow()


class CosaLocalOptionsFlow(config_entries.OptionsFlow):
    """Admin-only HA options. Automatic entries: pairing, native setup, services."""

    def __init__(self):
        self._task = None
        self._native = None
        self._result = None
        self._history = None  # chosen but not yet saved statistics settings
        self._history_cutoff = None

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        if entry.state != ConfigEntryState.LOADED:
            return self.async_abort(reason='entry_unavailable')
        runtime = entry.runtime_data
        if getattr(runtime, 'auto', None) is not None:
            return self.async_show_menu(step_id='init', menu_options=['native', 'pair', 'services', 'control', 'outdoor', 'flow', 'history'],
                                        description_placeholders={'connection': _word(self.hass, self._connection(runtime))})
        return await self.async_step_legacy(user_input)

    @staticmethod
    def _connection(runtime):
        status = runtime.diagnostics()
        return ('live' if status.get('live_ready') else 'connected' if status.get('connected')
                else 'pairing' if status.get('pairing_open') else 'waiting')

    async def async_step_pair(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None:
            return self.async_abort(reason='entry_unavailable')
        # Without a device IP the window trusts the first device that logs in:
        # the same step, shown with that warning.
        step_id = 'pair' if getattr(runtime, 'pairing_ip', None) else 'pair_unbound'
        if user_input is not None:
            if user_input.get('confirm') is True:
                runtime.open_pairing()
                return self.async_abort(reason='pairing_open')
            return self.async_show_form(step_id=step_id, data_schema=vol.Schema({vol.Required('confirm', default=False): bool}),
                                        errors={'base': 'acknowledge_required'})
        return self.async_show_form(step_id=step_id, data_schema=vol.Schema({vol.Required('confirm', default=False): bool}))

    async def async_step_pair_unbound(self, user_input=None):
        return await self.async_step_pair(user_input)

    def _loaded_runtime(self):
        """Runtime of a still loaded entry; None if it unloaded during the flow."""
        entry = self.config_entry
        return entry.runtime_data if entry.state == ConfigEntryState.LOADED else None

    async def async_step_services(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None:
            return self.async_abort(reason='entry_unavailable')
        store = runtime.device_store
        try:
            profile = await self.hass.async_add_executor_job(store.load)
        except (OSError, ValueError, KeyError):
            return self.async_abort(reason='storage_error')
        errors = {}
        if user_input is not None:
            try:
                clients = [_private_ipv4(typed)] if (typed := _typed_ip(user_input)) else []
            except ValueError:
                errors['device_ip'] = 'invalid_address'
            else:
                # Only helpers being switched on now: running ones hold their own port.
                old = profile['services']
                errors = await _busy_ports(self.hass, profile['host'], user_input['dns'] and not old['dns'],
                                           user_input['clock'] and not old['clock'])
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
        svc = profile['services']
        shown = user_input or {'device_ip': (svc['clients'] or [''])[0], 'dns': svc['dns'], 'clock': svc['clock']}
        return self.async_show_form(step_id='services', errors=errors, data_schema=vol.Schema({
            _optional_text('device_ip', shown.get('device_ip')): str,
            vol.Required('dns', default=shown['dns']): bool,
            vol.Required('clock', default=shown['clock']): bool}))

    async def async_step_history(self, user_input=None):
        options = {**self.config_entry.options, **(self._history or {})}
        if user_input is not None:
            self._history = _history_options(user_input)
            self._history_cutoff = self._deleted_before(self._history['history_days'])
            if self._history_cutoff is not None:
                return await self.async_step_history_confirm()
            return await self.async_step_history_apply()
        return self.async_show_form(step_id='history', data_schema=vol.Schema({
            vol.Required('history_enabled', default=options.get('history_enabled', True)): bool,
            vol.Required('history_outdoor', default=options.get('history_outdoor', True)): bool,
            vol.Required('history_minutes', default=str(options.get('history_minutes', 15))):
                _number_choice('history_minutes', HISTORY_MINUTES),
            vol.Required('history_days', default=str(options.get('history_days', 367))):
                _number_choice('history_days', HISTORY_DAYS),
        }))

    def _deleted_before(self, days: int) -> datetime | None:
        """Start of what a shorter retention keeps; None when no record is older."""
        if days >= self.config_entry.options.get('history_days', 367):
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
            step_id='history_confirm', menu_options=['history_apply', 'history'],
            description_placeholders={'date': self._history_cutoff.strftime('%Y-%m-%d %H:%M')})

    async def async_step_history_apply(self, user_input=None):
        return self.async_create_entry(data={**self.config_entry.options, **self._history})

    async def async_step_control(self, user_input=None):
        """HA-side control authority (opt-in). Takes effect without a reload."""
        entry = self.config_entry
        if user_input is not None:
            options = {**entry.options, 'manual_guard': bool(user_input.get('manual_guard')),
                       'ha_schedule': bool(user_input.get('ha_schedule'))}
            return self.async_create_entry(data=options)
        return self.async_show_form(step_id='control', data_schema=vol.Schema({
            vol.Required('manual_guard', default=bool(entry.options.get('manual_guard'))): bool,
            vol.Required('ha_schedule', default=bool(entry.options.get('ha_schedule'))): bool}))

    async def async_step_outdoor(self, user_input=None):
        """Where the outdoor temperature comes from (efficiency and flow recommendation; read only)."""
        options = dict(self.config_entry.options)
        if user_input is not None:
            options.pop('outdoor_entity', None)
            if user_input.get('outdoor_entity'):
                options['outdoor_entity'] = user_input['outdoor_entity']
            return self.async_create_entry(data=options)
        return self.async_show_form(step_id='outdoor', data_schema=vol.Schema({
            vol.Optional('outdoor_entity', description={'suggested_value': options.get('outdoor_entity')}): _OUTDOOR_SELECTOR}))

    async def async_step_flow(self, user_input=None):
        """Boiler flow temperature curve and optional output entity."""
        errors = {}
        options = dict(self.config_entry.options)
        from homeassistant.helpers import entity_registry
        registry = entity_registry.async_get(self.hass)
        excluded = [e.entity_id for e in registry.entities.values()
                    if e.platform == DOMAIN and e.entity_id.startswith('number.')]
        entities = {'flow_modulation_entity': ['sensor'],
                    'flow_output_entity': ['number']}
        if user_input is not None:
            cfg = flow.settings(user_input)
            output = user_input.get('flow_output_entity')
            state = self.hass.states.get(output) if output else None
            # The load span (20 - gains - design outdoor) must stay wide enough,
            # otherwise the curve is flat or saturates already in mild weather.
            if not (cfg['min_flow'] < cfg['max_flow'] and cfg['design_return'] < cfg['design_flow']
                    and 20 - cfg['gains'] - cfg['design_outdoor'] >= 10):
                errors['base'] = 'invalid_flow_range'
            elif not output and flow.hand_limits(cfg) is None:
                errors['base'] = 'invalid_hand_range'
            elif output and (output in excluded or not output.startswith('number.') or
                             (state is not None and state.state not in ('unavailable', 'unknown')
                              and flow.output_limits(cfg, state.attributes) is None)):
                errors['base'] = 'invalid_flow_output'
            else:
                for key in entities:
                    options.pop(key, None)
                options.update({k: v for k, v in user_input.items() if v not in (None, '')})
                return self.async_create_entry(data=options)
        values = user_input or options
        current = flow.settings(values)
        ranges = {'design_outdoor': (-30, 15), 'design_flow': (30, 80), 'design_return': (20, 70),
                  'slope': (0.1, 3.5), 'level': (-15, 15), 'min_flow': (20, 60), 'max_flow': (30, 80),
                  'room_gain': (0, 6), 'gains': (0, 8)}
        schema = {
            vol.Required('flow_method', default=current['method']): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(flow.METHODS), translation_key='flow_method')),
            vol.Required('flow_emitter', default=current['emitter']): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(flow.EMITTERS), translation_key='flow_emitter')),
        }
        for key, (low, high) in ranges.items():
            schema[vol.Required('flow_' + key, default=current[key])] = vol.All(
                vol.Coerce(float), vol.Range(min=low, max=high))
        schema[vol.Required('flow_learn', default=current['learn'])] = bool
        for key, domains in entities.items():
            schema[vol.Optional(key, description={'suggested_value': values.get(key)})] = selector.EntitySelector(
                selector.EntitySelectorConfig(
                    domain=domains, exclude_entities=excluded if key == "flow_output_entity" else []))
        return self.async_show_form(step_id='flow', data_schema=vol.Schema(schema), errors=errors)

    async def async_step_native(self, user_input=None):
        runtime = self._loaded_runtime()
        if runtime is None and self._task is None:
            return self.async_abort(reason='entry_unavailable')
        errors = {}
        if user_input is not None and self._task is None:
            if user_input.get('confirm') is not True:
                errors['base'] = 'acknowledge_required'
            elif not user_input.get('ssid') or len(user_input['ssid'].encode()) > 32 or len(user_input.get('password', '').encode()) > 64:
                errors['base'] = 'invalid_wifi'
            else:
                try:
                    profile = await self.hass.async_add_executor_job(runtime.device_store.load)
                except (OSError, ValueError, KeyError):
                    return self.async_abort(reason='storage_error')
                try:
                    esp_bssid = user_input['bssid']
                    from .protocol_core.esptouch import _parse_bssid
                    _parse_bssid(esp_bssid)
                except ValueError:
                    errors['bssid'] = 'invalid_bssid'
                else:
                    self._task = self.hass.async_create_task(runtime.native_setup(
                        user_input['ssid'], user_input.get('password', ''), esp_bssid, profile['host']))
        if self._task is not None:
            if not self._task.done():
                return self.async_show_progress(step_id='native', progress_action='native_setup', progress_task=self._task)
            from .protocol_core.esptouch import MultipleAnswersError
            try:
                self._result = self._task.result()
            except MultipleAnswersError:
                self._result = {'result': 'conflict'}
            except Exception:  # any other failure is shown as the generic native error
                self._result = {'result': 'error'}
            self._task = None
            return self.async_show_progress_done(next_step_id='native_done')
        # A rejected form keeps what was typed, except the password: it is never sent back to the browser.
        kept = user_input or {}
        return self.async_show_form(step_id='native', errors=errors, data_schema=vol.Schema({
            vol.Required('ssid', default=kept.get('ssid', '')): str,
            vol.Optional('password', default=''): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
            vol.Required('bssid', default=kept.get('bssid', '')): str,
            vol.Required('confirm', default=False): bool}))

    async def async_step_native_done(self, user_input=None):
        result = (self._result or {}).get('result', 'error')
        return self.async_abort(reason='native_' + result)

    async def async_step_legacy(self, user_input=None):
        entry = self.config_entry
        runtime = entry.runtime_data
        errors = {}
        if not runtime.simulation and runtime.plan is None:
            return self.async_abort(reason='discovery_only')
        actions = ['reconcile'] if runtime.simulation else ['approve_startup', 'reconcile']
        if user_input is not None:
            if user_input['confirm'] is not True:
                errors['base'] = 'acknowledge_required'
            elif user_input['action'] in actions:
                try:
                    if user_input['action'] == 'approve_startup':
                        runtime.approve()
                        return self.async_abort(reason='startup_approved')
                    await runtime.reconcile()
                    return self.async_abort(reason='reconciled')
                except (OSError, RuntimeError, ValueError):
                    errors['base'] = 'action_unavailable'
        status = runtime.diagnostics()
        connection = ('live' if status.get('live_ready') else
                      'approved' if status.get('startup_approved') else
                      'authenticated' if status.get('discovery_peer_recent') else 'waiting')
        return self.async_show_form(step_id='legacy', data_schema=vol.Schema({vol.Required('action', default=actions[0]): vol.In(actions), vol.Required('confirm', default=False): bool}), errors=errors, description_placeholders={'connection': _word(self.hass, connection)})
