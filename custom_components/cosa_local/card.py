"""What the dashboard card shows beyond the climate entity: today's program and heating time.

The program tells when nobody is home, so like in the panel only administrators
get it. For everyone else the card works with the climate entity alone.
"""

from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
import probatio as vol

from .const import DOMAIN
from .control_panel import program_state


def view(runtime, zone) -> dict:
    snap = runtime.snapshot()
    if snap is None:
        return {'available': False}
    state = program_state(runtime, snap)
    heat = None
    if runtime.statistics is not None:
        heat = runtime.statistics.summary(1, 0.5, zone)['heat']
    return {
        'available': True,
        'today': snap.program.rows[runtime.local_now().weekday()],
        'profiles': dict(snap.profiles),
        'profile': snap.option,
        'next_change': state['next_change'],
        'program': not state['program_hold'] if state['program_by_ha'] else snap.mode == 'schedule',
        'program_by_ha': state['program_by_ha'],
        'ventilation_minutes': snap.open_window_duration,
        'ventilation_estimate': runtime.controller.live.ventilation_estimate if snap.mode == 'ventilation' else None,
        'heat_today': heat,
    }


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required('type'): 'cosa_local/card', vol.Required('entity_id'): vol.All(str, vol.Length(min=1, max=255))}
)
@callback
def ws_card(hass, connection, msg):
    entity = er.async_get(hass).async_get(msg['entity_id'])
    known = entity is not None and entity.platform == DOMAIN and entity.domain == 'climate'
    runtime = hass.data[DOMAIN]['entries'].get(entity.config_entry_id) if known else None
    if runtime is None or runtime.closed:
        connection.send_error(msg['id'], 'not_found', 'Cosa entry unavailable')
        return
    connection.send_result(msg['id'], view(runtime, hass.config.time_zone))
