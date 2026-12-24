"""A factory-reset device is set up from locally generated identities (no account, no file)."""

import json
import unittest

from custom_components.cosa_local.protocol_core import protocol as p
from custom_components.cosa_local.protocol_core.bootstrap import AutoStartup, DeviceState, fresh_template

REQ = {'device': None, 'macAddress': '24:6f:28:aa:bb:cc', 'name': 'abc', 'version': '3.4.0', 'serialNo': 'SN12345'}


def build():
    template = fresh_template('Europe/Istanbul', '24:6f:28:11:22:33')
    identity = p.DeviceIdentity(**template['identity'])
    return template, AutoStartup(template, DeviceState(identity)), identity


class FreshTemplateTests(unittest.TestCase):
    def test_ids_are_random_distinct_and_consistent(self):
        a, _, ia = build()
        b, _, _ = build()
        self.assertEqual(len({ia.endpoint, ia.receiver, ia.node}), 3)
        self.assertNotEqual(a['identity'], b['identity'])
        self.assertEqual(a['config']['device']['id'], ia.receiver)
        self.assertEqual(a['config']['device']['macAddress'], '24:6f:28:11:22:33')

    def test_no_location_no_schedule_no_secrets(self):
        template, auto, _ = build()
        text = json.dumps(template).lower()
        for word in ('latitude', 'longitude', 'password', 'token', 'configschedule'):
            self.assertNotIn(word, text)
        self.assertIsNone(template['configRelaySchedule'])
        self.assertEqual(json.loads(auto.config())['endpoint']['timeZone'], 'Europe/Istanbul')

    def test_first_request_is_learned_then_pinned(self):
        template, auto, identity = build()
        request = {**REQ, 'device': identity.receiver}
        reply = json.loads(auto.node_reply(request))
        self.assertEqual(reply['node']['macAddress'], request['macAddress'])
        self.assertEqual(reply['node']['id'], identity.node)
        self.assertTrue(auto.learned)
        self.assertEqual(auto.state.to_json()['node']['serialNo'], 'SN12345')
        self.assertIsNone(auto.node_reply({**request, 'macAddress': '24:6f:28:00:00:01'}))
        self.assertIsNotNone(auto.node_reply(request))

    def test_thermostat_version_is_learned_not_assumed(self):
        template, auto, identity = build()
        # The placeholders sent in config are not reported as what the device runs.
        self.assertEqual(template['versions'], {'receiver': '', 'hardware': '', 'node': ''})
        auto.node_reply({**REQ, 'device': identity.receiver, 'version': '3.5.1'})
        self.assertEqual(auto.state.node['version'], '3.5.1')
        again = AutoStartup(template, DeviceState(identity, auto.state.to_json()))
        self.assertEqual(again.state.node['version'], '3.5.1')
        again.learned = False
        again.node_reply({**REQ, 'device': identity.receiver, 'version': '3.6.0'})
        self.assertEqual(again.state.node['version'], '3.6.0')
        self.assertTrue(again.learned)
        # An implausible version string is not kept.
        again.node_reply({**REQ, 'device': identity.receiver, 'version': '<script>'})
        self.assertEqual(again.state.node['version'], '3.6.0')

    def test_learning_needs_our_receiver_and_a_valid_identity(self):
        _, auto, identity = build()
        self.assertIsNone(auto.node_reply({**REQ, 'device': 'f' * 24}))
        self.assertIsNone(auto.node_reply({**REQ, 'device': identity.receiver, 'macAddress': 'nope'}))
        self.assertIsNone(auto.node_reply({**REQ, 'device': identity.receiver, 'serialNo': ''}))
        self.assertIsNone(auto.state.node)

    def test_learned_identity_survives_a_restart(self):
        template, auto, identity = build()
        auto.node_reply({**REQ, 'device': identity.receiver})
        again = AutoStartup(template, DeviceState(identity, auto.state.to_json()))
        self.assertIsNotNone(again.node_reply({**REQ, 'device': identity.receiver}))
        self.assertIsNone(again.node_reply({**REQ, 'device': identity.receiver, 'serialNo': 'other'}))

    def test_imported_template_never_learns(self):
        from tests.test_local_auto import bootstrap, NODE_REQ
        from custom_components.cosa_local.protocol_core.bootstrap import import_bootstrap

        template = import_bootstrap(bootstrap())
        identity = p.DeviceIdentity(**template['identity'])
        auto = AutoStartup(template, DeviceState(identity))
        self.assertIsNone(auto.node_reply({**NODE_REQ, 'macAddress': '02:00:00:00:00:99'}))
        self.assertIsNotNone(auto.node_reply(NODE_REQ))


if __name__ == '__main__':
    unittest.main()


class FinishedVentilationTests(unittest.TestCase):
    def endpoint_after(self, rollback_at):
        _, auto, _ = build()
        auto.state.endpoint.update(
            {
                'mode': 'ventilation',
                'option': 'home',
                'rollback': {'mode': 'manual', 'option': 'sleep'},
                'rollbackAt': rollback_at,
            }
        )
        return json.loads(auto.config())['endpoint']

    def test_elapsed_ventilation_is_not_replayed(self):
        endpoint = self.endpoint_after('2020-01-01T00:00:00Z')
        self.assertEqual((endpoint['mode'], endpoint['option']), ('manual', 'sleep'))
        self.assertFalse(endpoint['rollback'])
        self.assertIsNone(endpoint['rollbackAt'])

    def test_running_ventilation_is_kept(self):
        endpoint = self.endpoint_after('2999-01-01T00:00:00Z')
        self.assertEqual(endpoint['mode'], 'ventilation')
        self.assertEqual(endpoint['rollbackAt'], '2999-01-01T00:00:00Z')
