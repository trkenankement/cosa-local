"""Admin-only HA WebSocket bridge and locally bundled panel.

Only static JavaScript is exposed at the static URL. Program and profiles are
served only through authenticated admin WebSocket commands, never entity
attributes, logs, dashboard configuration or unauthenticated endpoints.
"""

import asyncio
import hashlib
import json
import logging
from pathlib import Path
from time import time
import probatio as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import CoreState, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import card, demo, efficiency, flow_ha, gas, gas_ha, home_report, statistics_archive, statistics_ha
from .const import DEMO, DOMAIN
from .program_editor import apply_draft
from .statistics import PREVIOUS
from .templates import TemplateError
from .control_panel import panel_view, control, ACTIONS
from .protocol_core.runtime import ApprovalRequired, StaleState, UncertainWrite, Unavailable, describe
from .protocol_core.protocol import PROFILES

_LOGGER = logging.getLogger(__name__)
PANEL_PATH = 'cosa-local'
FRONTEND = Path(__file__).parent / 'frontend'


def _fingerprint(folder):
    digest = hashlib.sha256()
    for path in sorted(folder.glob('*.js')):
        digest.update(path.name.encode() + b'\0' + path.read_bytes())
    return digest.hexdigest()[:12]


# Read once at import (HA imports integrations in an executor). The panel is a
# set of modules that must fit together, so all of them are served below an
# address that changes with their content: after an update, browsers and the
# Companion app can never combine a new module with a cached old one.
VERSION = json.loads((Path(__file__).parent / 'manifest.json').read_text('utf-8'))['version']
ASSETS_URL = f'/cosa_local_assets/{VERSION}-{_fingerprint(FRONTEND)}'


def _runtime(hass, entry_id):
    return hass.data.get(DOMAIN, {}).get('entries', {}).get(entry_id)


def _flow_status(hass, runtime):
    """Why the panel has a boiler recommendation, or has none (yet)."""
    if runtime.flow_report is not None:
        return 'ready'
    if runtime.simulation or hass.state is not CoreState.running:  # at start the weather may still be loading
        return 'waiting'
    known = flow_ha.outdoor_observation(hass, runtime.statistics_entry, time()) is not None
    return 'waiting' if known else 'no_outdoor'


def _write_error(err):
    """(code, message) of a refused or unconfirmed write; never the exception text."""
    _LOGGER.debug('Cosa Local panel request not done (%s)', describe(err))
    if isinstance(err, StaleState):
        return 'stale', 'The state changed meanwhile; nothing was sent'
    if isinstance(err, UncertainWrite):
        return 'unconfirmed', 'Sent, but the device did not confirm it; no retry'
    return 'cosa_unavailable', 'Not possible in the current device state; nothing was sent'


async def setup(hass):
    # Domain setup runs once. The folder holds only the panel's modules, no user
    # data, and Home Assistant does not list its content.
    await hass.http.async_register_static_paths([StaticPathConfig(ASSETS_URL, str(FRONTEND), True)])
    frontend.add_extra_js_url(hass, f'{ASSETS_URL}/dashboard-card.js')
    hass.data[DOMAIN] = {'entries': {}, 'panel_registered': False, 'panel_lock': asyncio.Lock()}
    for command in (
        ws_entries,
        ws_program,
        ws_control,
        ws_draft,
        ws_resync,
        ws_statistics,
        ws_home_report,
        card.ws_card,
        ws_clear_statistics,
        ws_templates,
        ws_save_template,
        ws_delete_template,
    ):
        websocket_api.async_register_command(hass, command)


async def show_panel(hass):
    """The panel is there as long as an entry exists, also while none is loaded:
    without it the browser leaves the page and an unsaved program is lost."""
    data = hass.data[DOMAIN]
    async with data['panel_lock']:
        if data['panel_registered'] or not hass.config_entries.async_entries(DOMAIN):
            return
        await panel_custom.async_register_panel(
            hass,
            webcomponent_name='cosa-local-panel',
            frontend_url_path=PANEL_PATH,
            sidebar_title='Cosa Local',
            sidebar_icon='mdi:thermostat',
            module_url=f'{ASSETS_URL}/panel.js',
            embed_iframe=False,
            require_admin=True,
        )
        data['panel_registered'] = True


async def hide_panel_after_last(hass):
    data = hass.data[DOMAIN]
    async with data['panel_lock']:
        if data['panel_registered'] and not hass.config_entries.async_entries(DOMAIN):
            frontend.async_remove_panel(hass, PANEL_PATH)
            data['panel_registered'] = False


def _entry_state(entry, runtime):
    """One entry for the panel, loaded or not, with the reason Home Assistant shows."""
    return {
        'entry_id': entry.entry_id,
        'simulation': runtime.simulation if runtime is not None else entry.data.get('kind') == DEMO,
        # The entry's name in HA (renamable there), so two devices can be told apart.
        'title': entry.title if isinstance(entry.title, str) else None,
        'state': entry.state.value,
        'disabled': entry.disabled_by is not None,
        'reason': entry.reason,  # English; the key is the one in "exceptions" of the translations
        'reason_key': entry.error_reason_translation_key,
        'reason_placeholders': entry.error_reason_translation_placeholders,
    }


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/entries'})
@callback
def ws_entries(hass, connection, msg):
    entries = [
        _entry_state(entry, _runtime(hass, entry.entry_id)) for entry in hass.config_entries.async_entries(DOMAIN)
    ]
    connection.send_result(msg['id'], sorted(entries, key=lambda entry: entry['state'] != 'loaded'))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required('type'): 'cosa_local/program/get', vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128))}
)
@callback
def ws_program(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    view = panel_view(runtime)
    view['version'] = VERSION
    action = runtime.local_control.last_action if runtime.local_control is not None else None
    if action:
        view['last_action'] = action
    if not runtime.simulation:
        view['health'] = {**runtime.controller.health_summary(), **runtime.diagnostic_details()}
    view['flow_status'] = _flow_status(hass, runtime)
    if runtime.flow_report is not None:
        view['flow'] = {**runtime.flow_report, **runtime.flow_advisor.boiler_plan()}
        registry = er.async_get(hass)

        def enabled(domain, key):
            entity_id = registry.async_get_entity_id(domain, DOMAIN, f'{msg["entry_id"]}_{key}')
            entry = registry.async_get(entity_id) if entity_id else None
            return entity_id if entry is not None and not entry.disabled else None

        # The panel edits the hand-set value and the mode through these entities.
        view['boiler_entity'] = enabled('number', 'boiler_flow_setpoint')
        view['mode_entity'] = enabled('select', 'boiler_mode')
    connection.send_result(msg['id'], view)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/control',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
        vol.Required('operation'): vol.In(ACTIONS),
        vol.Optional('profile'): vol.In(PROFILES),
        vol.Optional('value'): vol.Any(int, float),
        vol.Optional('minutes'): int,
        vol.Optional('enabled'): bool,
        vol.Optional('low'): vol.Any(int, float),
        vol.Optional('high'): vol.Any(int, float),
    }
)
@websocket_api.async_response
async def ws_control(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    params = {k: msg[k] for k in ('profile', 'value', 'minutes', 'enabled', 'low', 'high') if k in msg}
    try:
        result = await control(runtime, msg['revision'], msg['operation'], params)
    except (ValueError, OSError, RuntimeError, TypeError) as err:
        connection.send_error(msg['id'], *_write_error(err))
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/program/draft',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
        vol.Required('rows'): vol.All([vol.All(str, vol.Match(r'^[2345]{96}$'))], vol.Length(min=7, max=7)),
    }
)
@websocket_api.async_response
async def ws_draft(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    try:
        result = await apply_draft(runtime, msg['revision'], msg['rows'])
    except (ValueError, OSError, RuntimeError, TypeError) as err:
        connection.send_error(msg['id'], *_write_error(err))
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required('type'): 'cosa_local/resync', vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128))}
)
@websocket_api.async_response
async def ws_resync(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    try:
        started = await runtime.resync()
    except ApprovalRequired:
        connection.send_error(msg['id'], 'approval_required', 'A new session of this entry must be approved by hand')
        return
    except (Unavailable, OSError) as err:
        _LOGGER.debug('Cosa Local reconnect not done (%s)', describe(err))
        connection.send_error(msg['id'], 'cosa_unavailable', 'The device session cannot be renewed')
        return
    if not started:
        connection.send_error(msg['id'], 'not_needed', 'No write is unconfirmed')
        return
    connection.send_result(msg['id'], {'result': 'reconnecting'})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/statistics',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Required('days'): vol.In([1, 7, 30, 365, 'month', 'previous', 'yesterday', 'year', 'custom']),
        vol.Optional('start'): vol.All(str, vol.Length(min=10, max=10)),
        vol.Optional('end'): vol.All(str, vol.Length(min=10, max=10)),
        vol.Required('tolerance'): vol.In([0.3, 0.5, 0.7, 1.0]),
    }
)
@websocket_api.async_response
async def ws_statistics(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime and runtime.statistics_failed:
        await statistics_ha.load_again(runtime)
    stats = runtime.statistics if runtime and not runtime.closed else None
    if stats is None:
        result = {'available': False, 'simulation': bool(runtime and runtime.simulation)}
        if runtime and runtime.statistics_failed:
            result['reason'] = 'storage'
        connection.send_result(msg['id'], result)
        return
    try:
        dates = {'start': msg.get('start'), 'end': msg.get('end')}
        result = stats.summary(msg['days'], msg['tolerance'], hass.config.time_zone, **dates)
        result['recording'] = runtime.statistics_entry.options.get('history_enabled', True)
        result['hours_stored'] = len(stats.hours)
        result['simulation'] = runtime.simulation
        # Repairs asks whether the changed clock is right; nothing is added to the history until then.
        result['clock_question'] = runtime.statistics_clock_issue
        result['size_bytes'] = (
            0
            if runtime.simulation
            else await hass.async_add_executor_job(
                statistics_archive.size, runtime.statistics_store.path, hass, msg['entry_id']
            )
        )
        if runtime.closed or runtime.statistics is not stats or runtime.clearing:
            connection.send_error(msg['id'], 'history_changed', 'History changed during read')
            return
        if msg['days'] in PREVIOUS:
            other = stats.summary(PREVIOUS[msg['days']], msg['tolerance'], hass.config.time_zone)
            result['comparison'] = {
                **{k: other[k] for k in ('heat', 'coverage', 'room', 'target')},
                'same_part': stats.same_part(msg['days'], hass.config.time_zone),
            }
        if msg['days'] == 'year':
            result['years'] = stats.years(hass.config.time_zone)
    except (ValueError, TypeError, OverflowError):
        connection.send_error(msg['id'], 'invalid_format', 'Invalid statistics range')
        return
    entry = hass.config_entries.async_get_entry(msg['entry_id'])
    try:
        result['efficiency'] = _efficiency(runtime, entry, stats, msg['days'], hass.config.time_zone, result, dates)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, KeyError) as err:
        _LOGGER.warning('Cosa Local savings estimate failed (%s)', type(err).__name__)
        result['efficiency'] = {'available': False, 'reason': 'error'}
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required('type'): 'cosa_local/home_report', vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128))}
)
@websocket_api.async_response
async def ws_home_report(hass, connection, msg):
    """The home's heat report. It only reads; a forecast is told, never carried out."""
    runtime = _runtime(hass, msg['entry_id'])
    stats = runtime.statistics if runtime and not runtime.closed else None
    if stats is None:
        connection.send_result(msg['id'], {'available': False})
        return
    try:
        source = await _gas(hass, runtime, stats)
    except Exception as err:  # the Energy page or the recorder: the rest of the report does not need them
        _LOGGER.warning('Cosa Local could not read the gas source (%s)', type(err).__name__)
        source = {'status': 'error', 'factor': gas.KWH_PER_M3, 'periods': []}
    if runtime.closed or runtime.statistics is not stats:
        connection.send_error(msg['id'], 'history_changed', 'History changed during read')
        return
    south = (hass.config.latitude or 0) < 0
    try:
        result = home_report.report(
            stats,
            hass.config.time_zone,
            time(),
            source.pop('periods'),
            (12, 1, 2, 3) if south else (6, 7, 8, 9),
        )
        result['forecast'] = _forecast(runtime, stats)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, KeyError) as err:
        _LOGGER.warning('Cosa Local home report failed (%s)', type(err).__name__)
        connection.send_result(msg['id'], {'available': False, 'reason': 'error'})
        return
    connection.send_result(msg['id'], {'available': True, 'simulation': runtime.simulation, 'gas': source, **result})


async def _gas(hass, runtime, stats):
    if runtime.simulation:
        return {
            'status': 'ready',
            'factor': gas.KWH_PER_M3,
            'unit': 'm³',
            'per_kwh': 1 / gas.KWH_PER_M3,
            'converted': True,
            'currency': hass.config.currency,
            'periods': demo.bills(stats, time(), dt_util.DEFAULT_TIME_ZONE),
        }
    return await gas_ha.read(hass, runtime.statistics_entry.options)


def _forecast(runtime, stats):
    """When the home will be warm after the weekly program's next rise, while that program runs."""
    snap = runtime.snapshot()
    if snap is None:
        return None
    control = runtime.local_control
    if snap.mode != 'schedule' and (control is None or control.running_profile() is None):
        return None
    average = runtime.flow_advisor.recorded_outdoor if runtime.flow_advisor is not None else None
    outdoor = runtime.backend.outdoor() if runtime.simulation else average.value if average is not None else None
    return home_report.forecast(
        stats, snap.program, snap.profiles, runtime.sensor('temperature'), outdoor, dt_util.now()
    )


def _efficiency(runtime, entry, stats, days, zone, summary, dates):
    """Estimated savings for the statistics range (docs/verim-ve-tasarruf.md)."""
    if entry is None:
        return {'available': False, 'reason': 'entry'}
    snap = runtime.snapshot()
    return efficiency.for_boiler(
        stats.hourly(days, zone, **dates),
        entry.options,
        runtime.flow_report,
        runtime.boiler_set,
        snap.profiles['home'] if snap is not None else None,
        summary.get('cycle'),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/statistics/clear',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Required('confirm'): vol.All(bool, True),
    }
)
@websocket_api.async_response
async def ws_clear_statistics(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if not runtime or runtime.closed or runtime.statistics is None:
        connection.send_error(msg['id'], 'not_found', 'Statistics unavailable')
        return
    try:
        await statistics_ha.clear(runtime)
    except (OSError, RuntimeError) as err:
        _LOGGER.warning('Cosa Local statistics could not be cleared (%s)', type(err).__name__)
        connection.send_error(msg['id'], 'clear_failed', 'Statistics could not be cleared')
        return
    connection.send_result(msg['id'], {'cleared': True})


async def _answer_templates(hass, connection, msg, request):
    """The list after ``request(templates)``, or why it was not done."""
    runtime = _runtime(hass, msg['entry_id'])
    try:
        if runtime is None or runtime.closed:
            raise TemplateError('not_found')
        connection.send_result(msg['id'], {'templates': await request(runtime.templates)})
    except TemplateError as err:
        connection.send_error(msg['id'], err.code, 'Program templates not available or not changed')


# Name, rows and id are checked in templates.py: every wrong value gets the same answer, 'invalid'.
# ``id`` is taken by the number of the WebSocket message, so a template is named by ``template_id``.
@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/templates/list',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    }
)
@websocket_api.async_response
async def ws_templates(hass, connection, msg):
    await _answer_templates(hass, connection, msg, lambda templates: templates.list())


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/templates/save',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Optional('name'): object,
        vol.Optional('rows'): object,
        vol.Optional('template_id'): object,
    }
)
@websocket_api.async_response
async def ws_save_template(hass, connection, msg):
    await _answer_templates(
        hass,
        connection,
        msg,
        lambda templates: templates.save(msg.get('name'), msg.get('rows'), msg.get('template_id')),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required('type'): 'cosa_local/templates/delete',
        vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
        vol.Optional('template_id'): object,
    }
)
@websocket_api.async_response
async def ws_delete_template(hass, connection, msg):
    await _answer_templates(hass, connection, msg, lambda templates: templates.delete(msg.get('template_id')))
