import unittest
from datetime import datetime, timezone

import choose_look


class LookChoice(unittest.TestCase):
    def test_middle_slot_builds_the_cinematic_look(self):
        now = datetime(2026, 12, 9, 11, 20, tzinfo=timezone.utc)
        self.assertEqual(choose_look.look_for(now), choose_look.CINEMATIC)

    def test_morning_slot_builds_the_lib_a_look(self):
        now = datetime(2026, 12, 9, 5, 20, tzinfo=timezone.utc)
        self.assertEqual(choose_look.look_for(now), choose_look.LIBA)

    def test_evening_slot_builds_the_lib_a_look(self):
        now = datetime(2026, 12, 9, 17, 20, tzinfo=timezone.utc)
        self.assertEqual(choose_look.look_for(now), choose_look.LIBA)

    def test_only_one_slot_a_day_is_cinematic(self):
        looks = [
            choose_look.look_for(datetime(2026, 12, 9, hour, 20, tzinfo=timezone.utc))
            for hour in range(24)
        ]
        cinematic_hours = [hour for hour, look in enumerate(looks) if look == choose_look.CINEMATIC]
        # The 11:17 slot holds until the 17:17 slot takes over.
        self.assertEqual(cinematic_hours, [11, 12, 13, 14, 15, 16])

    def test_force_overrides_the_slot(self):
        morning = datetime(2026, 12, 9, 5, 20, tzinfo=timezone.utc)
        middle = datetime(2026, 12, 9, 11, 20, tzinfo=timezone.utc)
        self.assertEqual(choose_look.look_for(morning, forced="cinematic"), choose_look.CINEMATIC)
        self.assertEqual(choose_look.look_for(middle, forced="paper"), choose_look.PAPER)
        self.assertEqual(choose_look.look_for(morning, forced=""), choose_look.LIBA)
        self.assertEqual(choose_look.look_for(middle, forced="lib_a"), choose_look.LIBA)

    def test_assembly_stays_on_for_every_look(self):
        for look in (choose_look.LIBA, choose_look.PAPER, choose_look.CINEMATIC):
            self.assertIn("MERGED_LOOK=1", choose_look.env_lines(look))
        self.assertIn("CINEMATIC_LOOK=0", choose_look.env_lines(choose_look.LIBA))
        self.assertIn("CINEMATIC_LOOK=0", choose_look.env_lines(choose_look.PAPER))
        self.assertIn("CINEMATIC_LOOK=1", choose_look.env_lines(choose_look.CINEMATIC))
        self.assertIn("LOOK=lib_a", choose_look.env_lines(choose_look.LIBA))


if __name__ == "__main__":
    unittest.main()
