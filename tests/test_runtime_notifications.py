"""Independent telemetry changes must reach non-polling HA entities."""
import unittest
from types import SimpleNamespace

from custom_components.cosa_local.ha_runtime import EntryRuntime


class RuntimeNotificationTests(unittest.TestCase):
    def setUp(self):
        self.live = SimpleNamespace(sensors={'temperature': 21.0}, health={'combiState': 'off'})
        controller = SimpleNamespace(live=self.live, snapshot=lambda: None,
                                     diagnostics=lambda: {'connected': True})
        backend = SimpleNamespace(controller=controller, connection_status=lambda: {}, expire_pairing=lambda: None)
        auto = SimpleNamespace(state=SimpleNamespace(extra={}), template={})
        self.runtime = EntryRuntime(backend, 'device', auto=auto)
        self.changes = []
        self.runtime.add_listener(lambda: self.changes.append(True))
        self.runtime.refresh()
        self.changes.clear()

    def test_heating_changes_notify_without_a_temperature_change(self):
        for heating in ('on', 'off'):
            self.live.health['combiState'] = heating
            self.runtime.refresh()
        self.assertEqual(len(self.changes), 2)
        self.runtime.refresh()
        self.assertEqual(len(self.changes), 2)

    def test_clock_source_changes_notify_without_other_telemetry(self):
        for source in ('boot', 'na'):
            self.runtime.auto.state.extra['hasTime'] = source
            self.runtime.refresh()
        self.assertEqual(len(self.changes), 2)
        self.runtime.refresh()
        self.assertEqual(len(self.changes), 2)

    def test_clock_offset_change_notifies(self):
        self.runtime.device_clock = lambda: ('boot', 0)
        self.runtime.refresh()
        self.runtime.device_clock = lambda: ('boot', 600)
        self.runtime.refresh()
        self.assertEqual(len(self.changes), 2)
