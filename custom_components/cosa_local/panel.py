"""Admin-only HA WebSocket bridge and locally bundled panel.

Only static JavaScript is exposed at the static URL. Program and profiles are
served only through authenticated admin WebSocket commands, never entity
attributes, logs, dashboard configuration or unauthenticated endpoints.
"""
import asyncio
import json
from pathlib import Path
import probatio as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .program_editor import apply_range, apply_draft
from .control_panel import panel_view, control, copy_day, ACTIONS
from .protocol_core.runtime import Unavailable
from .protocol_core.protocol import PROFILES

PANEL_PATH = 'cosa-local'
# Read once at import (HA imports integrations in an executor). The versioned
# route makes browsers and the Companion app fetch the new panel after an update.
VERSION = json.loads((Path(__file__).parent / 'manifest.json').read_text('utf-8'))['version']
ASSET_URL = f'/cosa_local_assets/{VERSION}/weekly-panel.js'


def _runtime(hass, entry_id):
    return hass.data.get(DOMAIN, {}).get('entries', {}).get(entry_id)


async def setup(hass):
    # Domain setup runs once. A static file (not a directory) prevents browsing
    # configuration or other integration files. No user data in this file.
    await hass.http.async_register_static_paths([
        StaticPathConfig(ASSET_URL, str(Path(__file__).parent / 'frontend' / 'weekly-panel.js'), False)
    ])
    hass.data[DOMAIN] = {'entries': {}, 'panel_registered': False, 'panel_lock': asyncio.Lock()}
    for command in (ws_entries, ws_program, ws_apply, ws_control, ws_copy_day, ws_draft, ws_statistics, ws_clear_statistics):
        websocket_api.async_register_command(hass, command)


async def add_entry(hass, entry):
    data = hass.data[DOMAIN]
    async with data['panel_lock']:
        if not data['panel_registered']:
            await panel_custom.async_register_panel(
                hass, webcomponent_name='cosa-local-panel', frontend_url_path=PANEL_PATH,
                sidebar_title='Cosa Local', sidebar_icon='mdi:thermostat',
                module_url=ASSET_URL, embed_iframe=False, require_admin=True,
            )
            data['panel_registered'] = True
        data['entries'][entry.entry_id] = entry.runtime_data


async def remove_entry(hass, entry):
    data = hass.data[DOMAIN]
    async with data['panel_lock']:
        data['entries'].pop(entry.entry_id, None)
        if not data['entries'] and data['panel_registered']:
            frontend.async_remove_panel(hass, PANEL_PATH)
            data['panel_registered'] = False


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/entries'})
@callback
def ws_entries(hass, connection, msg):
    entries = hass.data.get(DOMAIN, {}).get('entries', {})

    def title(entry_id):
        # The entry's name in HA (renamable there), so two devices can be told apart.
        entry = hass.config_entries.async_get_entry(entry_id)
        return entry.title if entry is not None and isinstance(entry.title, str) else None
    connection.send_result(msg['id'], [{'entry_id': key, 'simulation': runtime.simulation, 'title': title(key)}
                                     for key, runtime in entries.items() if not runtime.closed])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/program/get',
                                  vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128))})
@callback
def ws_program(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    view = panel_view(runtime)
    view['version'] = VERSION
    action = getattr(getattr(runtime, 'local_control', None), 'last_action', None)
    if action:
        view['last_action'] = action
    if not runtime.simulation:
        view['health'] = {**runtime.controller.health_summary(), **runtime.diagnostic_details()}
    if getattr(runtime, 'flow_report', None) is not None:
        view['flow'] = runtime.flow_report
        registry = er.async_get(hass)

        def enabled(domain, key):
            entity_id = registry.async_get_entity_id(domain, DOMAIN, f"{msg['entry_id']}_{key}")
            entry = registry.async_get(entity_id) if entity_id else None
            return entity_id if entry is not None and not entry.disabled else None
        # The panel edits the hand-set value and the mode through these entities.
        view['boiler_entity'] = enabled('number', 'boiler_flow_setpoint')
        view['mode_entity'] = enabled('select', 'boiler_mode')
    connection.send_result(msg['id'], view)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/program/apply',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
    vol.Required('day'): int, vol.Required('start'): int, vol.Required('end'): int,
    vol.Required('profile'): vol.In(PROFILES)})
@websocket_api.async_response
async def ws_apply(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    try:
        result = await apply_range(runtime, **{key: msg[key] for key in
                                    ('revision', 'day', 'start', 'end', 'profile')})
    except (ValueError, Unavailable, OSError, RuntimeError, TypeError):
        connection.send_error(msg['id'], 'cosa_unavailable', 'Reload and review device state before editing')
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/control',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
    vol.Required('operation'): vol.In(ACTIONS),
    vol.Optional('profile'): vol.In(PROFILES), vol.Optional('value'): vol.Any(int, float),
    vol.Optional('minutes'): int, vol.Optional('enabled'): bool,
    vol.Optional('low'): vol.Any(int, float), vol.Optional('high'): vol.Any(int, float)})
@websocket_api.async_response
async def ws_control(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    params = {k: msg[k] for k in ('profile', 'value', 'minutes', 'enabled', 'low', 'high') if k in msg}
    try:
        result = await control(runtime, msg['revision'], msg['operation'], params)
    except (ValueError, Unavailable, OSError, RuntimeError, TypeError):
        connection.send_error(msg['id'], 'cosa_unavailable', 'Reload and review device state; no retry')
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/program/copy_day',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
    vol.Required('source'): int, vol.Required('destination'): int})
@websocket_api.async_response
async def ws_copy_day(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    try:
        result = await copy_day(runtime, msg['revision'], msg['source'], msg['destination'])
    except (ValueError, Unavailable, OSError, RuntimeError, TypeError):
        connection.send_error(msg['id'], 'cosa_unavailable', 'Reload and review program before editing')
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/program/draft',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('revision'): vol.All(str, vol.Length(min=64, max=64)),
    vol.Required('rows'): vol.All([vol.All(str, vol.Match(r'^[2345]{96}$'))], vol.Length(min=7, max=7))})
@websocket_api.async_response
async def ws_draft(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    try:
        result = await apply_draft(runtime, msg['revision'], msg['rows'])
    except (ValueError, Unavailable, OSError, RuntimeError, TypeError):
        connection.send_error(msg['id'], 'cosa_unavailable', 'Review current program; no automatic retry')
        return
    connection.send_result(msg['id'], result)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/statistics',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('days'): vol.In([1, 7, 30, 365, 'month', 'previous', 'yesterday', 'custom']),
    vol.Optional('start'): vol.All(str, vol.Length(min=10, max=10)),
    vol.Optional('end'): vol.All(str, vol.Length(min=10, max=10)),
    vol.Required('tolerance'): vol.In([0.3, 0.5, 0.7, 1.0])})
@websocket_api.async_response
async def ws_statistics(hass, connection, msg):
    runtime = _runtime(hass, msg['entry_id'])
    stats = getattr(runtime, 'statistics', None) if runtime and not runtime.closed else None
    if stats is None:
        connection.send_result(msg['id'], {'available': False, 'simulation': bool(runtime and runtime.simulation)})
        return
    try:
        dates = {'start': msg.get('start'), 'end': msg.get('end')}
        result = stats.summary(msg['days'], msg['tolerance'], hass.config.time_zone, **dates)
        result['recording'] = runtime.statistics_entry.options.get('history_enabled', True)
        result['hours_stored'] = len(stats.hours)
        result['size_bytes'] = await hass.async_add_executor_job(_file_size, runtime.statistics_store.path)
        if runtime.closed or runtime.statistics is not stats or getattr(runtime, 'clearing', False):
            connection.send_error(msg['id'], 'history_changed', 'History changed during read')
            return
        if msg['days'] in (1, 'month'):
            prior = 'yesterday' if msg['days'] == 1 else 'previous'
            other = stats.summary(prior, msg['tolerance'], hass.config.time_zone)
            result['comparison'] = {k: other[k] for k in ('heat', 'coverage', 'room', 'target')}
    except (ValueError, TypeError, OverflowError):
        connection.send_error(msg['id'], 'invalid_format', 'Invalid statistics range')
        return
    entry = hass.config_entries.async_get_entry(msg['entry_id'])
    try:
        result['efficiency'] = _efficiency(runtime, entry, stats, msg['days'], hass.config.time_zone, result, dates)
    except (ValueError, TypeError, ZeroDivisionError, OverflowError, KeyError):
        result['efficiency'] = {'available': False, 'reason': 'error'}
    connection.send_result(msg['id'], result)


def _file_size(path):
    try:
        return Path(path).stat().st_size
    except OSError:
        return 0


def _efficiency(runtime, entry, stats, days, zone, summary, dates):
    """Estimated savings for the statistics range (docs/verim-ve-tasarruf.md)."""
    from . import efficiency, flow
    if entry is None:
        return {'available': False, 'reason': 'entry'}
    cfg = flow.settings(entry.options)
    report = getattr(runtime, 'flow_report', None) or {}
    offset = report.get('trim', 0.0) if isinstance(report.get('trim'), (int, float)) else 0.0
    snap = runtime.snapshot()
    comfort = snap.profiles['home'] if snap is not None else None
    # The hand value is the boiler's own flow only without an output entity.
    current = None if entry.options.get('flow_output_entity') else getattr(runtime, 'boiler_set', None)
    return efficiency.estimate(
        stats.hourly(days, zone, **dates), cfg, lambda room, out: flow.calculate(cfg, room, out, None, offset)['flow'],
        comfort, current, summary.get('cycle'))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required('type'): 'cosa_local/statistics/clear',
    vol.Required('entry_id'): vol.All(str, vol.Length(min=1, max=128)),
    vol.Required('confirm'): vol.All(bool, True)})
@websocket_api.async_response
async def ws_clear_statistics(hass, connection, msg):
    from .statistics_ha import clear
    runtime = _runtime(hass, msg['entry_id'])
    if not runtime or runtime.closed or getattr(runtime, 'statistics', None) is None:
        connection.send_error(msg['id'], 'not_found', 'Statistics unavailable')
        return
    try:
        await clear(runtime)
    except (OSError, RuntimeError):
        connection.send_error(msg['id'], 'clear_failed', 'Statistics could not be cleared')
        return
    connection.send_result(msg['id'], {'cleared': True})
