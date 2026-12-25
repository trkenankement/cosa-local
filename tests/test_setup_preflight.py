"""Offline setup tests; all fixtures synthetic. No actual private inputs shipped."""

import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout

from tools import setup_preflight as pre
from tests.test_tls_transport import ID, PROGRAM, PROFILES, plan
from custom_components.cosa_local.protocol_core import mqtt_wire as wire


def fixture():
    old = plan()
    config = wire.decode_json(old.config)
    config['latitude'] = 0.0
    config['longitude'] = 0.0
    config['endpoint'].update({k + 'Temperature': v for k, v in PROFILES.items()})
    config['endpoint'].update(
        mode='manual',
        option='home',
        targetTemperature=PROFILES['home'],
        openWindowEnable=True,
        openWindowDuration=15,
        openWindowState=False,
        rollback={},
        rollbackAt=None,
        owner='synthetic-owner',
    )
    node = wire.decode_json(old.node_setup)
    payloads = {
        'config': config,
        'nodeSetup': node,
        'configSchedule': {'action': 'configSchedule', 'schedule': PROGRAM},
        'configRelaySchedule': {'action': 'configRelaySchedule', 'relaySchedule': PROGRAM},
        'subscription': {'action': 'subscription'},
    }
    return {
        'format': 'cosa-local-v11-bootstrap-v1',
        'profiles': dict(PROFILES),
        'topics': [
            ID.control_topic,
            '/remote/' + ID.endpoint,
            '/device/' + ID.receiver,
            '/subscription/' + ID.receiver,
        ],
        'telemetry_topic': ID.telemetry_topic,
        'node_request_topic': '/node/' + ID.endpoint,
        'node_request': node['node'],
        'messages': {
            k: {
                'topic': '/subscription/' + ID.receiver if k == 'subscription' else ID.control_topic,
                'payload': v,
                'payload_b64': base64.b64encode(json.dumps(v).encode()).decode(),
            }
            for k, v in payloads.items()
        },
    }


def repack(obj, action):
    msg = obj['messages'][action]
    msg['payload_b64'] = base64.b64encode(json.dumps(msg['payload']).encode()).decode()


class PreflightTests(unittest.TestCase):
    def test_valid_archive_never_claims_live(self):
        r = pre.inspect_backup(fixture())
        self.assertTrue(r['archive_valid'])
        self.assertTrue(r['contains_private_location_fields'])
        self.assertTrue(r['contains_private_owner_field'])
        self.assertFalse(r['live_freshness_verified'])
        self.assertFalse(r['startup_approved'])
        self.assertFalse(r['device_authentication_verified'])
        self.assertFalse(r['network_reachability_verified'])
        self.assertTrue(all(type(v) is bool for v in r.values()))

    def test_payload_mismatch(self):
        obj = fixture()
        obj['messages']['config']['payload']['endpoint']['openWindowEnable'] = 1
        with self.assertRaises(ValueError):
            pre.inspect_backup(obj)

    def test_identity_mismatch(self):
        obj = fixture()
        obj['messages']['nodeSetup']['payload']['node']['endpoint'] = 'd' * 24
        repack(obj, 'nodeSetup')
        with self.assertRaises(ValueError):
            pre.inspect_backup(obj)

    def test_route_mismatch(self):
        obj = fixture()
        obj['messages']['config']['topic'] = '/wrong'
        with self.assertRaises(ValueError):
            pre.inspect_backup(obj)

    def test_profile_mismatch(self):
        obj = fixture()
        obj['profiles']['home'] = 23
        with self.assertRaises(ValueError):
            pre.inspect_backup(obj)

    def test_bad_program(self):
        obj = fixture()
        obj['messages']['configSchedule']['payload']['schedule'] = '2'
        repack(obj, 'configSchedule')
        with self.assertRaises(ValueError):
            pre.inspect_backup(obj)

    def test_private_permissions_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'fixture.json'
            path.write_text(json.dumps(fixture()))
            path.chmod(0o600)
            self.assertTrue(pre.inspect_backup(pre.read_private_backup(path))['archive_valid'])
            link = Path(d) / 'link'
            link.symlink_to(path)
            with self.assertRaises(OSError):
                pre.read_private_backup(link)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                pre.read_private_backup(path)

    @unittest.skipUnless(hasattr(os, 'O_DIRECTORY'), 'POSIX-only private-file I/O')
    def test_output_only_booleans_no_private_values(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'fixture.json'
            path.write_text(json.dumps(fixture()))
            path.chmod(0o600)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(pre.main(['backup', str(path)]), 0)
            self.assertTrue(json.loads(out.getvalue())['valid'])
            for private in ('synthetic-owner', ID.endpoint, ID.receiver, str(path), PROGRAM):
                self.assertNotIn(private, out.getvalue())
            path.write_text('{"broken":"synthetic-owner"}')
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(pre.main(['backup', str(path)]), 1)
            self.assertNotIn('synthetic-owner', out.getvalue())
            self.assertNotIn(str(path), out.getvalue())
