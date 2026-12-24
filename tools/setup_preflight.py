#!/usr/bin/env python3
"""Offline developer/administrator preflight. No device or network I/O.

Run from the source root with Python 3.11+. Never print imported values,
exceptions, paths, identities, credentials or packet contents. Does not enroll,
create certificates, copy files, approve a startup, or claim live compatibility.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from custom_components.cosa_local.private import load_enrollment, _read_private
from custom_components.cosa_local.protocol_core import mqtt_wire as wire
from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.transport import StartupPlan

BOOT_ACTIONS = ('config', 'configSchedule', 'configRelaySchedule', 'subscription', 'nodeSetup')


def read_private_backup(path: Path) -> dict:
    dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Only the fixed input chosen by the local operator is read; no search.
        raw = _read_private(dfd, path.name, 256 * 1024)
    finally:
        os.close(dfd)
    # The wrapper includes both encoded and decoded payloads, so it can exceed
    # the MQTT frame limit. Apply the same duplicate-key and nonfinite checks.
    obj = json.loads(raw.decode('utf-8'), object_pairs_hook=wire._unique, parse_constant=wire._constant)
    if not isinstance(obj, dict):
        raise ValueError('backup object required')
    return obj


def inspect_backup(obj: dict) -> dict:
    """Validate the known V11 archive, not the freshness of its contents."""
    if obj.get('format') != 'cosa-local-v11-bootstrap-v1':
        raise ValueError('unknown archive')
    messages = obj['messages']
    if not isinstance(messages, dict) or set(messages) != set(BOOT_ACTIONS):
        raise ValueError('unexpected startup messages')
    raw, decoded = {}, {}
    for action in BOOT_ACTIONS:
        msg = messages[action]
        raw[action] = base64.b64decode(msg['payload_b64'], validate=True)
        decoded[action] = wire.decode_json(raw[action])

        # Compare canonical JSON (not Python bool/int equality).
        def canonical(value):
            return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)

        if canonical(decoded[action]) != canonical(msg['payload']) or decoded[action].get('action') != action:
            raise ValueError('message mismatch')
    config, node = decoded['config'], decoded['nodeSetup']['node']
    identity = p.DeviceIdentity(node['endpoint'], config['device']['id'], node['id'])
    plan = StartupPlan(identity, raw['config'], raw['nodeSetup'])
    topics = {
        identity.control_topic,
        '/remote/' + identity.endpoint,
        '/device/' + identity.receiver,
        '/subscription/' + identity.receiver,
    }
    if (
        not isinstance(obj['topics'], list)
        or len(obj['topics']) != 4
        or set(obj['topics']) != topics
        or obj['node_request_topic'] != '/node/' + identity.endpoint
        or obj['telemetry_topic'] != identity.telemetry_topic
        or any(messages[k]['topic'] != identity.control_topic for k in BOOT_ACTIONS if k != 'subscription')
        or messages['subscription']['topic'] != '/subscription/' + identity.receiver
        or not plan.matches_request(obj['node_request'])
    ):
        raise ValueError('identity or route mismatch')
    program = p.WeeklyProgram.decode(decoded['configSchedule']['schedule'])
    p.WeeklyProgram.decode(decoded['configRelaySchedule']['relaySchedule'])
    endpoint = config['endpoint']
    profiles = {key: endpoint[key + 'Temperature'] for key in p.PROFILES}
    if (
        not isinstance(obj['profiles'], dict)
        or set(obj['profiles']) != set(p.PROFILES)
        or any(not p.same_temp(obj['profiles'][k], profiles[k]) for k in p.PROFILES)
    ):
        raise ValueError('profile mismatch')
    state = p.Snapshot(
        endpoint['mode'],
        endpoint['option'],
        endpoint['operationMode'],
        endpoint['targetTemperature'],
        profiles,
        program,
        endpoint['openWindowEnable'],
        endpoint['openWindowDuration'],
        endpoint['openWindowState'],
        None,
        endpoint.get('rollback'),
        endpoint.get('rollbackAt'),
    )
    # Inspect only; station is readable but not a tested writable normal mode.
    return {
        'archive_valid': True,
        'known_device_scope': True,
        'identity_and_routes_match': True,
        'two_startup_messages_valid': True,
        'program_shape_valid': True,
        'historical_state_consistent': True,
        'historical_normal_write_scope': state.mode in p.TESTED_MODES
        and not (state.open_window_state or state.rollback or state.rollback_at),
        'program_codes_supported': not bool(set(program.encode().replace(',', '')) - set(p.CODE_PROFILES)),
        'contains_private_location_fields': 'latitude' in config or 'longitude' in config,
        'contains_private_owner_field': 'owner' in endpoint,
        'live_freshness_verified': False,
        'device_authentication_verified': False,
        'device_server_trust_verified': False,
        'network_reachability_verified': False,
        'startup_approved': False,
    }


def inspect_enrollment(config: str, profile: str) -> dict:
    enrollment = load_enrollment(config, profile)
    config_message = wire.decode_json(enrollment.plan.config) if enrollment.plan is not None else {}
    ep = config_message.get('endpoint', {})
    # Presence of a valid SSLContext confirms key/cert pair and local file
    # validity only, not the thermostat's trust in that certificate.
    return {
        'enrollment_files_valid': True,
        'local_tls_context_valid': True,
        'mqtt_credential_check_configured': enrollment.auth.credentials_sha256 is not None,
        'client_certificate_check_configured': enrollment.auth.certificate_sha256 is not None,
        'discovery_only': enrollment.plan is None,
        'contains_private_location_fields': any(k in config_message for k in ('latitude', 'longitude')),
        'contains_private_owner_field': 'owner' in ep,
        'live_freshness_verified': False,
        'device_authentication_verified': False,
        'device_server_trust_verified': False,
        'network_reachability_verified': False,
        'startup_approved': False,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    b = sub.add_parser('backup', help='validate an existing private research archive')
    b.add_argument('path', type=Path)
    e = sub.add_parser('enrollment', help='validate a prepared HA-local profile')
    e.add_argument('--config', required=True)
    e.add_argument('--profile', required=True)
    args = parser.parse_args(argv)
    try:
        result = (
            inspect_backup(read_private_backup(args.path))
            if args.command == 'backup'
            else inspect_enrollment(args.config, args.profile)
        )
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError, AttributeError):
        print(json.dumps({'valid': False, 'startup_approved': False, 'error': 'private_input_invalid_or_unsupported'}))
        return 1
    print(json.dumps({'valid': True, **result}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
