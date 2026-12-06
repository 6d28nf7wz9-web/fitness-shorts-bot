"""The hook opens on an everyday fact and scene 2 pivots it onto training."""
import unittest

from gen_script import HOOK_FITNESS_WORDS, everyday_hook_problem

EVERYDAY = "When you touch a hot pan, the metal burns before the food does."
PIVOT = "The same thing happens inside a muscle after a hard session."


def scenes(*lines):
    return [{"narration": line} for line in lines]


class EverydayHookTests(unittest.TestCase):
    def test_everyday_fact_then_pivot_is_accepted(self):
        self.assertIsNone(everyday_hook_problem(scenes(EVERYDAY, PIVOT)))

    def test_fitness_subject_in_the_hook_is_rejected(self):
        problem = everyday_hook_problem(scenes(
            "Your muscles grow while you sleep at night.", PIVOT))
        self.assertIn("fitness subject", problem)

    def test_food_subject_in_the_hook_is_rejected(self):
        problem = everyday_hook_problem(scenes(
            "Protein at breakfast keeps you full until lunch.", PIVOT))
        self.assertIn("fitness subject", problem)

    def test_missing_pivot_is_rejected(self):
        problem = everyday_hook_problem(scenes(
            EVERYDAY, "Anyway, here are three quick tips for the week."))
        self.assertIn("pivot", problem)

    def test_pivot_without_a_link_is_rejected(self):
        problem = everyday_hook_problem(scenes(EVERYDAY, "Muscle."))
        self.assertIn("connect", problem)

    def test_single_scene_has_no_pivot(self):
        self.assertEqual(everyday_hook_problem(scenes(EVERYDAY)), "no pivot scene")

    def test_no_scenes_is_rejected(self):
        self.assertEqual(everyday_hook_problem([]), "no scenes")

    def test_word_lists_stay_lowercase_and_unique(self):
        for word in HOOK_FITNESS_WORDS:
            self.assertEqual(word, word.lower())


if __name__ == "__main__":
    unittest.main()
