import unittest
from datetime import datetime, timezone

import choose_look


class LookChoice(unittest.TestCase):
    """Owner's instruction, 2026-12-10: the showman is the base look for every slot."""

    def test_every_slot_builds_the_showman_look(self):
        for hour in (5, 11, 17, 23):
            now = datetime(2026, 12, 10, hour, 20, tzinfo=timezone.utc)
            self.assertEqual(choose_look.look_for(now), choose_look.SHOWMAN)

    def test_no_slot_is_cinematic_on_its_own_any_more(self):
        looks = [
            choose_look.look_for(datetime(2026, 12, 10, hour, 20, tzinfo=timezone.utc))
            for hour in range(24)
        ]
        self.assertEqual(set(looks), {choose_look.SHOWMAN})

    def test_force_overrides_the_slot(self):
        morning = datetime(2026, 12, 10, 5, 20, tzinfo=timezone.utc)
        self.assertEqual(choose_look.look_for(morning, forced="cinematic"), choose_look.CINEMATIC)
        self.assertEqual(choose_look.look_for(morning, forced="paper"), choose_look.PAPER)
        self.assertEqual(choose_look.look_for(morning, forced="lib_a"), choose_look.LIBA)
        self.assertEqual(choose_look.look_for(morning, forced="showman"), choose_look.SHOWMAN)
        self.assertEqual(choose_look.look_for(morning, forced=""), choose_look.SHOWMAN)

    def test_assembly_stays_on_for_every_look(self):
        for look in (choose_look.LIBA, choose_look.PAPER, choose_look.CINEMATIC, choose_look.SHOWMAN):
            self.assertIn("MERGED_LOOK=1", choose_look.env_lines(look))
        self.assertIn("CINEMATIC_LOOK=0", choose_look.env_lines(choose_look.SHOWMAN))
        self.assertIn("LOOK=showman", choose_look.env_lines(choose_look.SHOWMAN))


if __name__ == "__main__":
    unittest.main()
