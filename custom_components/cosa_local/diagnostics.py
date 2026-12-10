"""Privacy boundary for HA's diagnostic export; fixed boolean projection only."""

# Deliberately separate from the internal runtime diagnostics contract. Future
# runtime additions must not silently extend the downloadable data.
_EXPORT_FIELDS = ('initialized', 'connected', 'live_ready', 'pending_write',
    'simulation', 'closed', 'discovery_enabled', 'discovery_peer_recent',
    'discovery_routes_observed', 'discovery_node_observed', 'discovery_active',
    'discovery_only', 'discovery_receiver_observed', 'discovery_thermostat_observed',
    'discovery_snapshot_observed',
    'startup_approved', 'startup_approval_required', 'automatic_startup',
    'pairing_open', 'paired', 'dns_running', 'clock_running', 'dns_error',
    'clock_error', 'dns_unknown_query_seen', 'clock_name_resolved', 'clock_served')


def export_diagnostics(status):
    return {key: status[key] for key in _EXPORT_FIELDS
            if key in status and type(status[key]) is bool}


async def async_get_config_entry_diagnostics(hass, entry):
    return export_diagnostics(entry.runtime_data.diagnostics())
