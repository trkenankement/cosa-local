"""Device clock offset is measured at reception, not when HA reads the sensor."""
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from custom_components.cosa_local.ha_runtime import EntryRuntime


def stub(extra, zone='Europe/Istanbul'):
    endpoint = {} if zone is None else {'timeZone': zone}
    s = SimpleNamespace(auto=SimpleNamespace(state=SimpleNamespace(extra=extra),
                        template={'config': {'endpoint': endpoint}}))
    s._tz_offset = lambda now: EntryRuntime._tz_offset(s, now)
    return s


class DeviceClockTests(unittest.TestCase):
    def test_offset_uses_reception_time(self):
        received = time.time() - 600  # report arrived 10 minutes ago
        local = datetime.fromtimestamp(received, timezone.utc).astimezone(ZoneInfo('Europe/Istanbul'))
        wall = received + local.utcoffset().total_seconds() + 25
        source, offset = EntryRuntime.device_clock(stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received}))
        self.assertEqual(source, 'boot')
        self.assertLessEqual(abs(offset - 25), 1)

    def test_missing_clock(self):
        self.assertEqual(EntryRuntime.device_clock(stub({'hasTime': 'na', 'time': 210})), ('na', None))

    def test_unknown_zone_gives_unknown_offset(self):
        received = time.time() - 60
        wall = received + 3 * 3600 + 25
        for zone in (None, '', 'Mars/Olympus', '../etc/passwd', 42):
            with self.subTest(zone=zone):
                s = stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received}, zone)
                self.assertIsNone(EntryRuntime._tz_offset(s, datetime.now(timezone.utc)))
                self.assertEqual(EntryRuntime.device_clock(s), ('boot', None))


class ClockHealthTests(unittest.TestCase):
    def test_missing_needs_ten_minutes_and_clears(self):
        from custom_components.cosa_local.clock_health import ClockHealth
        t = [0.0]; h = ClockHealth(clock=lambda: t[0])
        self.assertIsNone(h.problem('na', None))
        t[0] = 599; self.assertIsNone(h.problem('na', None))
        t[0] = 600; self.assertEqual(h.problem('na', None), 'missing')
        self.assertIsNone(h.problem('boot', 25))
        t[0] = 700; self.assertIsNone(h.problem('na', None))

    def test_drift(self):
        from custom_components.cosa_local.clock_health import ClockHealth
        h = ClockHealth(clock=lambda: 0.0)
        self.assertIsNone(h.problem('boot', 300))
        self.assertEqual(h.problem('boot', -301), 'drift')
        self.assertIsNone(h.problem(None, 9999))

    def test_unknown_offset_is_not_drift(self):
        from custom_components.cosa_local.clock_health import ClockHealth
        h = ClockHealth(clock=lambda: 0.0)
        for source in ('boot', 'nuvia'):
            self.assertIsNone(h.problem(source, None))


if __name__ == "__main__":
    unittest.main()


class ClockJumpTests(unittest.TestCase):
    def test_update_check_interval_reveals_clock_step(self):
        from custom_components.cosa_local.protocol_core.transport import LocalMQTT
        fake = SimpleNamespace(clock_jumps=[])
        session = SimpleNamespace(update_check_at=None)
        check = lambda at: LocalMQTT._update_check(fake, session, at)
        # Observed on 2026-12-08: 1799.99 s steady, then one 1973.66 s interval.
        self.assertIsNone(check(0.0))
        self.assertIsNone(check(1799.99))
        self.assertEqual(check(1799.99 + 1973.66), -174)
        self.assertIsNone(check(1799.99 + 1973.66 + 1799.995))
        self.assertIsNone(check(1799.99 + 1973.66 + 1799.995 + 9000))  # missed checks: no guess
        self.assertEqual(check(1799.99 + 1973.66 + 1799.995 + 9000 + 1000), 800)  # early: lower bound
        self.assertEqual([j for _, j in fake.clock_jumps], [-174, 800])

    def test_unproven_steps_do_not_change_reported_offset(self):
        received = time.time() - 3600
        local = datetime.fromtimestamp(received, timezone.utc).astimezone(ZoneInfo('Europe/Istanbul'))
        wall = received + local.utcoffset().total_seconds() + 199
        s = stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received})
        s.backend = SimpleNamespace(clock_jumps=[(received - 10, 500), (received + 60, -174)])
        self.assertLessEqual(abs(EntryRuntime.device_clock(s)[1] - 199), 1)
