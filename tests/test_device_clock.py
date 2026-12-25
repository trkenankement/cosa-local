"""Device clock offset is measured at reception, not when HA reads the sensor."""

import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from custom_components.cosa_local.ha_runtime import EntryRuntime


def stub(extra, zone='Europe/Istanbul'):
    endpoint = {} if zone is None else {'timeZone': zone}
    s = SimpleNamespace(
        auto=SimpleNamespace(state=SimpleNamespace(extra=extra), template={'config': {'endpoint': endpoint}})
    )
    s._tz_offset = lambda now: EntryRuntime._tz_offset(s, now)
    return s


class DeviceClockTests(unittest.TestCase):
    def test_ventilation_uses_only_recent_small_boot_offset_in_this_session(self):
        now = datetime(2026, 12, 25, 12, 25, 23, tzinfo=timezone.utc)
        for source, offset, age, expected in [
            ('boot', 22, 5, 22),
            ('boot', -22, 5, -22),
            ('boot', 61, 5, 0),
            ('boot', -198, 5, 0),
            ('na', 22, 5, 0),
            ('nuvia', 22, 5, 0),
            ('boot', 22, -5, 0),
            ('boot', 22, 21601, 0),
            ('boot', 22, 30000, 0),
        ]:
            with self.subTest(source=source, offset=offset, age=age):
                received = now.timestamp() - age
                s = stub({'time_received': received, 'time': received + 10800 + offset, 'hasTime': source})
                s.controller = SimpleNamespace(connected_at=now.timestamp() - 25000, telemetry_stale_after=21600)
                s.device_clock = lambda: EntryRuntime.device_clock(s)
                self.assertEqual(EntryRuntime._ventilation_offset(s, now), expected)

    def test_offset_uses_reception_time(self):
        received = time.time() - 600  # report arrived 10 minutes ago
        local = datetime.fromtimestamp(received, timezone.utc).astimezone(ZoneInfo('Europe/Istanbul'))
        wall = received + local.utcoffset().total_seconds() + 25
        source, offset = EntryRuntime.device_clock(
            stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received})
        )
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


class TimeZoneEdgeTests(unittest.TestCase):
    """The device reports local wall-clock seconds; the zone offset is taken
    at the instant the report was received (DST-correct)."""

    def offset_at(self, received, zone='Europe/Berlin', ahead=25):
        local = datetime.fromtimestamp(received, timezone.utc).astimezone(ZoneInfo(zone))
        wall = received + local.utcoffset().total_seconds() + ahead
        return EntryRuntime.device_clock(stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received}, zone))[
            1
        ]

    def test_berlin_spring_forward(self):
        switch = datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc).timestamp()  # 02:00 CET -> 03:00 CEST
        for delta in (-3600, -1, 0, 1, 3600):
            with self.subTest(delta=delta):
                self.assertLessEqual(abs(self.offset_at(switch + delta) - 25), 1)
        # A clock still on winter time just after the switch is one hour behind.
        received = switch + 60
        wall = received + 3600 + 25
        s = stub({'hasTime': 'boot', 'time': int(wall), 'time_received': received}, 'Europe/Berlin')
        self.assertLessEqual(abs(EntryRuntime.device_clock(s)[1] - (25 - 3600)), 1)

    def test_berlin_fall_back(self):
        switch = datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc).timestamp()  # 03:00 CEST -> 02:00 CET
        for delta in (-3600, -1, 0, 1, 3600):
            with self.subTest(delta=delta):
                self.assertLessEqual(abs(self.offset_at(switch + delta) - 25), 1)

    def test_zone_offsets(self):
        now = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
        for zone, hours in (('Europe/Berlin', 2), ('Europe/Istanbul', 3), ('UTC', 0), ('America/St_Johns', -2.5)):
            with self.subTest(zone=zone):
                self.assertEqual(EntryRuntime._tz_offset(stub({}, zone), now), hours * 3600)

    def test_millisecond_and_out_of_range_values(self):
        received = time.time() - 30
        local = datetime.fromtimestamp(received, timezone.utc).astimezone(ZoneInfo('Europe/Istanbul'))
        wall = received + local.utcoffset().total_seconds() + 10
        s = stub({'hasTime': 'nuvia', 'time': int(wall * 1000), 'time_received': received})
        self.assertLessEqual(abs(EntryRuntime.device_clock(s)[1] - 10), 1)
        for value in (0, 1_000, 5e9, -1, '1700000000', None, True):
            with self.subTest(value=value):
                s = stub({'hasTime': 'boot', 'time': value, 'time_received': received})
                self.assertEqual(EntryRuntime.device_clock(s), ('boot', None))

    def test_device_supplied_source_is_sanitized(self):
        for source in ('boot ', 'x' * 17, '<b>', 5):
            with self.subTest(source=source):
                self.assertIsNone(EntryRuntime.device_clock(stub({'hasTime': source}))[0])


class ClockHealthTests(unittest.TestCase):
    def test_missing_needs_ten_minutes_and_clears(self):
        from custom_components.cosa_local.clock_health import ClockHealth

        t = [0.0]
        h = ClockHealth(clock=lambda: t[0])
        self.assertIsNone(h.problem('na', None))
        t[0] = 599
        self.assertIsNone(h.problem('na', None))
        t[0] = 600
        self.assertEqual(h.problem('na', None), 'missing')
        self.assertIsNone(h.problem('boot', 25))
        t[0] = 700
        self.assertIsNone(h.problem('na', None))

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


if __name__ == '__main__':
    unittest.main()


class ClockJumpTests(unittest.TestCase):
    def test_update_check_interval_reveals_clock_step(self):
        from custom_components.cosa_local.protocol_core.transport import LocalMQTT

        fake = SimpleNamespace(clock_jumps=[])
        session = SimpleNamespace(update_check_at=None)

        def check(at):
            return LocalMQTT._update_check(fake, session, at)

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
