"""Private weekly editor data contract, independent of Home Assistant imports."""
from __future__ import annotations

import re
from .protocol_core import protocol as p
from .protocol_core.runtime import Unavailable


def _lock_reason(controller, snap):
    """Why the program is read-only, for a specific panel message.

    Finer than the legacy 'reason' ('pending' / 'manual_required'), which is
    kept unchanged for API compatibility.
    """
    if not controller.writable:
        return 'pending'
    if snap.open_window_state:
        return 'window'
    if snap.mode == 'ventilation' or snap.rollback or snap.rollback_at:
        return 'ventilation'
    if snap.mode not in p.TESTED_MODES:
        return 'mode'
    return None


def program_view(runtime):
    snap = runtime.snapshot()
    if snap is None:
        return {'available': False, 'simulation': runtime.simulation, 'editable': False,
                'reason': 'unavailable'}
    controller = runtime.controller
    reason = None
    lock = _lock_reason(controller, snap)
    if lock == 'pending':
        reason = 'pending'
    elif lock is not None:
        reason = 'manual_required'
    elif set(snap.program.encode().replace(',', '')) - set(p.CODE_PROFILES):
        reason = 'unknown_code'
    return {'available': True, 'simulation': runtime.simulation,
            'editable': reason is None, 'reason': reason, 'lock_reason': lock,
            'revision': controller.program_revision(), 'rows': list(snap.program.rows),
            'profiles': dict(snap.profiles), 'mode': snap.mode,
            'weekday_mapping_verified': [5, 6]}


async def apply_range(runtime, revision, day, start, end, profile):
    if runtime.closed:
        raise Unavailable('entry unloaded')
    if not isinstance(revision, str) or re.fullmatch(r'[0-9a-f]{64}', revision) is None:
        raise ValueError('invalid revision')
    try:
        return await runtime.controller.apply_program_range(revision, day, start, end, profile)
    finally:
        runtime.refresh()


async def apply_draft(runtime, revision, rows):
    if runtime.closed:
        raise Unavailable('entry unloaded')
    if not isinstance(revision, str) or re.fullmatch(r'[0-9a-f]{64}', revision) is None:
        raise ValueError('invalid revision')
    try:
        return await runtime.controller.apply_program_draft(revision, rows)
    finally:
        runtime.refresh()
