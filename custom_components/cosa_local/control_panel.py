"""Restricted, session-bound panel contract. No network, raw data or identity export."""

from __future__ import annotations

from .local_control import LocalControl
from .program_editor import program_view
from .protocol_core import protocol as p
from .protocol_core.runtime import Unavailable

ACTIONS = (
    'schedule',
    'manual',
    'temperature',
    'manual_target',
    'window_detection',
    'window_duration',
    'ventilation_on',
    'ventilation_off',
    'pid_window',
)
FIELDS = {
    'schedule': set(),
    'manual': {'profile'},
    'temperature': {'profile', 'value'},
    'manual_target': {'value'},
    'window_detection': {'enabled'},
    'window_duration': {'minutes'},
    'ventilation_on': set(),
    'ventilation_off': set(),
    'pid_window': {'low', 'high'},
}


def _room_readings(controller):
    """Current-session readings, independent of the control snapshot."""
    readings = {}
    for key in ('temperature', 'humidity'):
        value = controller.reading(key)
        if value is not None:
            readings[key] = value
    return readings


def panel_view(runtime):
    view = program_view(runtime)
    controller = runtime.controller
    diagnostics = runtime.diagnostics()
    # Explicit boolean allowlist, never echo internal diagnostic or config data.
    view['status'] = {
        k: diagnostics.get(k) is True for k in ('initialized', 'connected', 'live_ready', 'pending_write')
    }
    view['room'] = {} if runtime.closed else _room_readings(controller)
    snap = runtime.snapshot()
    if snap is None or not view.get('available'):
        return view
    normal = snap.mode in p.TESTED_MODES and not snap.open_window_state and not snap.rollback and not snap.rollback_at
    writable = controller.writable
    mode_change = (
        snap.mode in (*p.TESTED_MODES, 'station', 'auto')
        and not snap.open_window_state
        and not snap.rollback
        and not snap.rollback_at
    )
    can_cancel = p.can_stop_ventilation(snap)
    sensors = {k: runtime.sensor(k) for k in ('temperature', 'humidity', 'rssi', 'powerSource')}
    # Defense in depth: bounded fields even if the adapter changes in future.
    for key, lo, hi in (('temperature', -30, 60), ('humidity', 0, 100), ('rssi', -150, 0)):
        if not p.number(sensors[key], lo, hi):
            sensors[key] = None
    if sensors['powerSource'] not in ('battery', 'adapter', 'plugged', 'unplugged', 'mains', 'charging', 'discharging'):
        sensors['powerSource'] = None
    view['pid'] = _pid_window(runtime)
    view['control'] = {
        **sensors,
        'target': snap.target,
        'option': snap.option,
        'heating': controller.live.health.get('combiState') == 'on',
        'child_lock': snap.child_lock,
        'detection': snap.open_window_enabled,
        'window_detected': snap.open_window_state,
        'duration': snap.open_window_duration,
        # Where a new target goes: None = Custom and manual mode, else this profile.
        'target_profile': p.target_profile(snap) if p.can_adjust_manual_target(snap) else None,
        **_program_state(runtime, snap),
        'ventilation': snap.mode == 'ventilation',
        'rollback_at': snap.rollback_at if snap.mode == 'ventilation' else None,
        'ventilation_estimate': controller.live.ventilation_estimate if snap.mode == 'ventilation' else None,
        'capabilities': {
            'normal': bool(writable and normal),
            'mode_change': bool(writable and mode_change),
            'manual_target': bool(writable and p.can_adjust_manual_target(snap)),
            'ventilation_on': bool(writable and p.can_start_ventilation(snap)),
            'ventilation_off': bool(writable and can_cancel),
        },
    }
    return view


def _program_state(runtime, snap):
    """Who runs the weekly program, its next change, and how long a new target lasts."""
    running = runtime.local_control.running_profile() if runtime.local_control is not None else None
    by_ha = running is not None
    by_thermostat = 'schedule' in (snap.mode, (snap.rollback or {}).get('mode'))
    change = snap.program.next_change(*LocalControl.slot(runtime.local_now())) if by_ha or by_thermostat else None
    if not p.can_adjust_manual_target(snap):
        lasts = None
    elif p.target_profile(snap) is not None:
        lasts = 'always'
    else:  # Custom and manual: only the program of Home Assistant goes on by itself
        lasts = 'next_change' if by_ha and change else 'by_hand'
    return {
        'program_by_ha': by_ha,
        # Something else was chosen by hand; it stays until the next change.
        'program_hold': by_ha and snap.mode == 'manual' and snap.option != running,
        'next_change': dict(zip(('day', 'slot', 'profile'), change)) if change else None,
        'target_lasts': lasts,
    }


def _pid_window(runtime):
    """Thermostat on/off band as last reported by the device (read only)."""
    auto = runtime.auto
    combi = getattr(getattr(auto, 'state', None), 'endpoint', {}).get('combiSettings') if auto else None
    if not isinstance(combi, dict):
        return None
    out = {k: combi.get(k) for k in ('pidWindowLow', 'pidWindowHigh')}
    out = {k: float(v) if p.number(v, 0, 5) else None for k, v in out.items()}
    return out if any(v is not None for v in out.values()) else None


async def control(runtime, revision, operation, parameters):
    if runtime.closed:
        raise Unavailable('entry closed')
    if (
        not isinstance(operation, str)
        or operation not in FIELDS
        or type(parameters) is not dict
        or set(parameters) != FIELDS[operation]
    ):
        raise ValueError('unsupported operation or parameters')
    # Do not accept a boolean as a numeric value. Protocol builders further
    # constrain the allowed ranges, modes and exact field sets.
    if 'profile' in parameters and (type(parameters['profile']) is not str or parameters['profile'] not in p.PROFILES):
        raise ValueError('invalid profile')
    if 'value' in parameters and not p.number(parameters['value'], p.MIN_TEMP, p.MAX_TEMP):
        raise ValueError('invalid temperature')
    if 'minutes' in parameters and (type(parameters['minutes']) is not int or parameters['minutes'] not in p.DURATIONS):
        raise ValueError('invalid duration')
    if 'enabled' in parameters and type(parameters['enabled']) is not bool:
        raise ValueError('invalid detection setting')
    if any(k in parameters and not p.pid_value(parameters[k]) for k in ('low', 'high')):
        raise ValueError('invalid band')
    operation, parameters = runtime.meant(operation, parameters)
    try:
        result = await runtime.controller.execute_if_revision(revision, operation, **parameters)
        return {'result': result.result}
    finally:
        runtime.refresh()
