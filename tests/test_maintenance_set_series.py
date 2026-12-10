"""Rewriting the Series line in a live description leaves everything else alone."""

import unittest

import maintenance


class SetSeriesLineTests(unittest.TestCase):
    def test_replaces_the_existing_series_line(self):
        before = "Series: Natural vs Enhanced\nLearn why caffeine wrecks sleep.\n\n#caffeine"
        after = maintenance.set_series_line(before, "Head to Head")
        self.assertEqual(
            after,
            "Series: Head to Head\nLearn why caffeine wrecks sleep.\n\n#caffeine",
        )

    def test_series_line_in_the_middle_is_replaced_in_place(self):
        before = "A muscle trained twice a week grew more. Series: Gym Myth Court\n\nReferences follow."
        after = maintenance.set_series_line(before, "Head to Head")
        self.assertTrue(after.startswith("A muscle trained twice a week grew more. Series: Head to Head"))
        self.assertTrue(after.endswith("References follow."))

    def test_missing_series_line_gets_one_at_the_top(self):
        after = maintenance.set_series_line("Just a description.", "Head to Head")
        self.assertEqual(after, "Series: Head to Head\nJust a description.")

    def test_empty_description_gets_only_the_line(self):
        self.assertEqual(maintenance.set_series_line("", "Head to Head"), "Series: Head to Head")


if __name__ == "__main__":
    unittest.main()
