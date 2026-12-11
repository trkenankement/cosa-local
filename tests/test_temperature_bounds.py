"""Device write bounds for profile temperatures (5.0-32.0 C, 0.1 C step)."""
from datetime import datetime, timezone
import unittest

from custom_components.cosa_local.protocol_core import protocol as p
from tests.test_protocol import BASE

NOW = datetime(2026, 12, 5, 22, 0, tzinfo=timezone.utc)


def written(value, profile='home'):
    return p.temperature_command(BASE, profile, value, NOW).updates()[profile + 'Temperature']


class TemperatureBoundTests(unittest.TestCase):
    def test_exact_bounds_are_accepted(self):
        self.assertEqual(written(5.0), 5.0)
        self.assertEqual(written(32.0), 32.0)
        self.assertEqual(written(5), 5.0)      # int input
        self.assertEqual(written(32), 32.0)

    def test_outside_bounds_are_refused(self):
        for value in (4.99, 4.95, 32.01, 32.05, -1, 0, 100, float('nan'), float('inf'), True, '22', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                written(value)

    def test_rounding_to_device_step(self):
        # Rule: value / 0.1 is rounded with Python's round() (ties to even), then
        # to one decimal. Binary floats make 22.25 / 0.1 == 222.5 (tie -> 222)
        # and 22.35 / 0.1 == 223.5 (tie -> 224). So 22.25 is written as 22.2
        # and 22.35 as 22.4. HA's own UI and the panel only send 0.1 steps.
        self.assertEqual(written(22.25), 22.2)
        self.assertEqual(written(22.35), 22.4)
        self.assertEqual(written(22.24), 22.2)
        self.assertEqual(written(22.26), 22.3)
        self.assertEqual(written(22.3), 22.3)
        # Near the bounds the step rounding never leaves the device range.
        self.assertEqual(written(5.04), 5.0)
        self.assertEqual(written(31.96), 32.0)

    def test_every_profile_and_unchanged_others(self):
        for profile in p.PROFILES:
            with self.subTest(profile=profile):
                updates = p.temperature_command(BASE, profile, 32.0, NOW).updates()
                self.assertEqual(updates[profile + 'Temperature'], 32.0)
                for other in set(p.PROFILES) - {profile}:
                    self.assertEqual(updates[other + 'Temperature'], BASE.profiles[other])
        with self.assertRaises(ValueError):
            p.temperature_command(BASE, 'party', 22.0, NOW)


if __name__ == '__main__':
    unittest.main()
