import unittest
from datetime import datetime, timezone

import series_engine as s


class DietSeries(unittest.TestCase):
    def at(self, day, hour, uploads=()):
        return s._diet_episode(list(uploads), datetime(2026, 12, day, hour, 20, tzinfo=timezone.utc))

    def test_waits_for_the_start_date(self):
        self.assertIsNone(self.at(9, 5))

    def test_takes_the_normal_slots_from_the_start(self):
        self.assertEqual(self.at(10, 5)[:2], ("Diet Basics", 1))
        self.assertEqual(self.at(10, 17)[:2], ("Diet Basics", 1))

    def test_leaves_the_cinematic_slot_alone(self):
        self.assertIsNone(self.at(10, 11))

    def test_ends_after_fifteen(self):
        done = [{"series": "Diet Basics"}] * 15
        self.assertIsNone(self.at(20, 5, done))

    def test_every_episode_has_a_hook_and_a_drawing(self):
        self.assertEqual(len(s.SERIES["Diet Basics"]), 15)
        self.assertEqual(len(s.DIET_HOOKS), 15)
        from pathlib import Path
        for n in range(1, 16):
            self.assertTrue((Path("merged_look/drawings") / ("hook_%02d.png" % n)).exists())


if __name__ == "__main__":
    unittest.main()
