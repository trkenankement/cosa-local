"""Privacy boundary for HA's diagnostic export; fixed allow-list projection only."""

from collections.abc import Mapping
import re

from .const import DOMAIN

# Deliberately separate from the internal runtime diagnostics contract. Future
# runtime additions must not silently extend the downloadable data.
_EXPORT_FIELDS = (
    'initialized',
    'connected',
    'live_ready',
    'pending_write',
    'simulation',
    'closed',
    'discovery_enabled',
    'discovery_peer_recent',
    'discovery_routes_observed',
    'discovery_node_observed',
    'discovery_active',
    'discovery_only',
    'discovery_receiver_observed',
    'discovery_thermostat_observed',
    'discovery_snapshot_observed',
    'startup_approved',
    'startup_approval_required',
    'automatic_startup',
    'pairing_open',
    'paired',
    'dns_running',
    'clock_running',
    'dns_error',
    'clock_error',
    'dns_unknown_query_seen',
    'clock_name_resolved',
    'clock_served',
)

# Non-identifying details: software/hardware versions, the entry's kind and
# storage format, and plain counters. Never IDs, IPs, MACs, serials, names,
# temperatures or programs.
_VERSION = re.compile(r'[0-9A-Za-z][0-9A-Za-z._+-]{0,31}')
_VERSION_FIELDS = ('integration_version', 'receiver_firmware', 'thermostat_firmware', 'hardware_version')
_ENTRY_KINDS = ('device', 'simulation')
_COUNTERS = ('dns_queries', 'dns_unknown_queries', 'clock_requests', 'clock_host_requests')


def export_diagnostics(status):
    return {key: status[key] for key in _EXPORT_FIELDS if key in status and type(status[key]) is bool}


def export_details(details):
    """Allow-listed, type- and shape-checked versions, entry kind/format and counters."""
    out = {}
    for key in _VERSION_FIELDS:
        value = details.get(key)
        if isinstance(value, str) and _VERSION.fullmatch(value):
            out[key] = value
    if details.get('entry_kind') in _ENTRY_KINDS:
        out['entry_kind'] = details['entry_kind']
    if type(details.get('entry_format')) is int and 1 <= details['entry_format'] <= 99:
        out['entry_format'] = details['entry_format']
    for key in _COUNTERS:
        value = details.get(key)
        if type(value) is int and 0 <= value < 2**53:
            out[key] = value
    return out


async def _integration_version(hass):
    if hass is None:
        return None
    try:
        from homeassistant.loader import async_get_integration  # the rest also runs without HA

        return str((await async_get_integration(hass, DOMAIN)).version)
    except Exception:  # loader unavailable: leave the version out
        return None


async def async_get_config_entry_diagnostics(hass, entry):
    runtime = entry.runtime_data
    result = export_diagnostics(runtime.diagnostics())
    details = {}
    data = getattr(entry, 'data', None)
    if isinstance(data, Mapping):  # HA's ConfigEntry.data is a read-only mapping, not a dict
        details['entry_kind'] = data.get('kind')
        details['entry_format'] = data.get('format')
    collect = getattr(runtime, 'diagnostic_details', None)
    if collect is not None:
        details.update(collect())
    details['integration_version'] = await _integration_version(hass)
    result.update(export_details(details))
    return result
