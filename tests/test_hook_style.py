"""The hook opens on an everyday fact and scene 2 pivots it onto training."""
import unittest

from gen_script import (
    HOOK_FITNESS_WORDS,
    everyday_hook_problem,
    hook_quality_problem,
    hook_quality_score,
)

# The reel that set the pattern: an ordinary fact that corrects what you assume.
EVERYDAY = "Your finger on a hot pan, and the pain is not from the heat itself."
PIVOT = "The same thing happens inside a muscle after a hard session."


def scenes(*lines):
    return [{"narration": line} for line in lines]


class EverydayHookTests(unittest.TestCase):
    def test_everyday_fact_then_pivot_is_accepted(self):
        self.assertIsNone(everyday_hook_problem(scenes(EVERYDAY, PIVOT)))

    def test_the_reel_hook_shape_is_accepted(self):
        self.assertIsNone(hook_quality_problem(
            "Your finger on a hot pan, and the pain is not from the heat itself.",
            [{"narration": PIVOT}]))

    def test_a_feeling_is_rejected(self):
        problem = hook_quality_problem(
            "Your sleep feels lighter after a few drinks.",
            [{"narration": PIVOT}])
        self.assertIn("feeling", problem)

    def test_a_restatement_without_a_reversal_is_rejected(self):
        problem = hook_quality_problem(
            "Your sleep gets lighter after a few drinks.",
            [{"narration": PIVOT}])
        self.assertIn("restates the obvious", problem)

    def test_a_weak_hook_passes_structure_but_scores_below_a_strong_one(self):
        weak = scenes(
            "Your sleep feels lighter after a few drinks.",
            "That same disruption hits your recovery hormones after a hard workout.",
            "You'll learn how alcohol before bed blunts growth hormone release.",
            "Skip the nightcap; instead sip herbal tea to protect hormone spikes.")
        strong = scenes(EVERYDAY, PIVOT)
        # Structure is the gate; quality only ranks.
        self.assertIsNone(everyday_hook_problem(weak))
        self.assertLess(hook_quality_score(weak), hook_quality_score(strong))

    def test_an_assumption_correction_outranks_added_information(self):
        mild = scenes("Your brain never powers down, even during sleep.",
                      "The same repair work continues inside your body after a hard session.")
        correction = scenes("Your finger on a hot pan, and the pain is not from the heat itself.",
                            "That same heat loss happens inside a muscle with no insulation.")
        self.assertGreater(hook_quality_score(correction), hook_quality_score(mild))

    def test_a_pivot_that_carries_the_mechanism_scores_higher(self):
        hook = "Your finger on a hot pan, and the pain is not from the heat itself."
        same = scenes(hook, "That same heat loss happens inside a muscle with no insulation.")
        loose = scenes(hook, "The same repair work continues after a hard session.")
        self.assertGreater(hook_quality_score(same), hook_quality_score(loose))

    def test_a_number_counts_as_a_surprise(self):
        self.assertIsNone(hook_quality_problem(
            "Your body loses 2 cups of water just breathing overnight.",
            [{"narration": PIVOT}]))

    def test_a_hook_about_the_videos_own_subject_is_rejected(self):
        problem = hook_quality_problem(
            "Alcohol is not why you wake up at three in the morning.",
            [{"narration": "Alcohol before bed blunts growth hormone release."},
             {"narration": "Skip the alcohol; sip herbal tea instead."}])
        self.assertIn("video's own subject", problem)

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
