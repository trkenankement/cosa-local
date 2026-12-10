"""Private weekly editor data contract, independent of Home Assistant imports."""
from __future__ import annotations

import re
from .protocol_core import protocol as p
from .protocol_core.runtime import Unavailable


def program_view(runtime):
    snap = runtime.snapshot()
    if snap is None:
        return {'available': False, 'simulation': runtime.simulation, 'editable': False,
                'reason': 'unavailable'}
    controller = runtime.controller
    reason = None
    if not controller.writable:
        reason = 'pending'
    elif snap.mode not in p.TESTED_MODES or snap.open_window_state or snap.rollback or snap.rollback_at:
        reason = 'manual_required'
    elif set(snap.program.encode().replace(',', '')) - set(p.CODE_PROFILES):
        reason = 'unknown_code'
    return {'available': True, 'simulation': runtime.simulation,
            'editable': reason is None, 'reason': reason,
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
