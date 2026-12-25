"""The simulation behaves like a heated flat, so the whole panel can be tried without a device."""

from datetime import datetime, timedelta, timezone
import unittest

from custom_components.cosa_local import demo
from custom_components.cosa_local.protocol_core.runtime import Controller

MONDAY = datetime(2026, 12, 21, 7, 0, tzinfo=timezone.utc)
PROFILES = {'home': 22.0, 'sleep': 19.0, 'away': 17.0, 'custom': 23.0}


class Journal:
    pending = False

    async def load_pending(self):
        return self.pending

    async def save_pending(self, value):
        self.pending = value


class LiveSimulationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.elapsed = 0.0
        self.peer = demo.DemoPeer(Journal())
        self.peer.controller = Controller(
            self.peer.identity, self.peer, Journal(), timeout=1, clock=lambda: self.elapsed, now=self.now
        )
        self.controller = self.peer.controller
        await self.peer.start()
        self.peer.live(demo.House(21.9), self.now)

    def now(self):
        return MONDAY + timedelta(seconds=self.elapsed)

    def run_for(self, hours):
        """[(profile, target, room, burner)] once a minute."""
        seen = []
        for _ in range(int(hours * 60)):
            self.elapsed += 60
            self.peer.tick()
            snap = self.controller.snapshot()
            seen.append(
                (
                    snap.option,
                    snap.target,
                    self.controller.reading('temperature'),
                    self.controller.live.health['combiState'] == 'on',
                )
            )
        return seen

    def test_room_follows_the_burner_and_the_burner_follows_the_target(self):
        seen = self.run_for(1.4)
        self.assertEqual({row[:2] for row in seen}, {('home', 22.0)})
        self.assertEqual({row[3] for row in seen}, {True, False})
        self.assertGreater(len({row[2] for row in seen}), 2)
        self.assertTrue(all(21.6 <= row[2] <= 22.2 for row in seen), seen)

    def test_weekly_program_advances(self):
        profiles = [row[0] for row in self.run_for(17)]
        order = [profile for n, profile in enumerate(profiles) if n == 0 or profile != profiles[n - 1]]
        self.assertEqual(order, ['home', 'away', 'home', 'sleep'])
        self.assertEqual(self.controller.snapshot().mode, 'schedule')

    async def test_commands_change_the_flat(self):
        self.run_for(0.5)
        self.assertEqual((await self.controller.execute('manual', profile='custom')).result, 'confirmed')
        self.assertEqual(self.controller.live.health['combiState'], 'on')  # 23 °C asked: heats at once
        self.assertGreater(self.run_for(1)[-1][2], 22.4)
        await self.controller.execute('ventilation_on')
        self.assertEqual({row[3] for row in self.run_for(0.2)}, {False})  # heating rests
        self.run_for(0.1)
        self.assertEqual(self.controller.snapshot().mode, 'manual')  # over after 15 minutes

    def test_past_fills_every_part_of_the_statistics(self):
        house, stats, cold = demo.past(PROFILES, MONDAY.timestamp(), timezone.utc)
        week = stats.summary(7, 0.5, 'UTC', now=MONDAY.timestamp())
        self.assertGreater(week['coverage'], 0.99)
        self.assertTrue(0.1 < week['ratio'] < 0.6, week['ratio'])
        self.assertGreater(week['starts'], 20)
        self.assertGreater(stats.summary('previous', 0.5, 'UTC', now=MONDAY.timestamp())['coverage'], 0.99)
        self.assertEqual(len(cold), 168)
        self.assertTrue(18 < house.room < 23)


if __name__ == '__main__':
    unittest.main()
