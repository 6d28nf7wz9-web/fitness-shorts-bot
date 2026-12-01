"""Regression tests: never replace unfilmable scene keywords with generic stock searches."""

import unittest

from gen_script import repair_keywords
from relevance import keyword_is_relevant


class ScriptKeywordRepairTests(unittest.TestCase):
    def test_keeps_specific_authored_keywords(self):
        data = {"scenes": [{"narration": "Protein supports muscle repair.", "keyword": "protein shake preparation | chicken breast meal"}]}
        repaired = repair_keywords(data)
        self.assertEqual(
            repaired["scenes"][0]["keyword"],
            "protein shake preparation | chicken breast meal",
        )

    def test_does_not_inject_generic_training_or_food_keywords(self):
        data = {"scenes": [{"narration": "Hormone signals regulate testosterone.", "keyword": ""}]}
        repaired = repair_keywords(data)
        self.assertEqual(repaired["scenes"][0]["keyword"], "")

    def test_filters_unrelated_keywords_without_generic_replacement(self):
        data = {"scenes": [{"narration": "Insulin is a hormone signal.", "keyword": "ancient castle | night sky"}]}
        repaired = repair_keywords(data)
        self.assertEqual(repaired["scenes"][0]["keyword"], "")

    def test_keeps_weak_keyword_when_scene_context_makes_it_relevant(self):
        data = {
            "scenes": [{
                "narration": "Hydration supports performance during workout training.",
                "keyword": "water bottle hydration",
            }]
        }
        repaired = repair_keywords(data)
        self.assertEqual(
            repaired["scenes"][0]["keyword"],
            "water bottle hydration",
        )

    def test_keeps_science_specific_queries_when_the_scene_names_the_subject(self):
        data = {
            "scenes": [{
                "narration": "Testosterone affects male fertility and sperm production.",
                "visual_title": "Hormone signals",
                "visual_instruction": "A scientific illustration of testosterone signaling and sperm production.",
                "keyword": "testosterone hormone medical illustration | sperm production anatomy diagram",
            }]
        }
        repaired = repair_keywords(data)
        self.assertEqual(
            repaired["scenes"][0]["keyword"],
            "testosterone hormone medical illustration | sperm production anatomy diagram",
        )

    def test_science_specific_term_must_match_the_scene_context(self):
        self.assertFalse(
            keyword_is_relevant(
                "testosterone hormone medical illustration",
                "Protein supports muscle repair.",
            )
        )


if __name__ == "__main__":
    unittest.main()
