"""Comparisons are the format from 2026-12-10, and both sides must be cited."""

import json
import os
import tempfile
import unittest

import comparisons
import quality_check


PAIRS = {
    "pairs": [
        {"rank": 2, "topic": "Free Weights vs Machines", "family": "training", "a": "free weights", "b": "machines", "pmids": ["37582807"]},
        {"rank": 1, "topic": "Morning vs Evening Training", "family": "training", "a": "morning training", "b": "evening training", "pmids": ["30704301"]},
        {"rank": 3, "topic": "Fasting vs Calorie Restriction", "family": "weight loss", "a": "intermittent fasting", "b": "calorie restriction", "pmids": ["35565749"]},
    ]
}


def side_script(**overrides):
    script = {
        "title": "Morning or evening?",
        "scenes": [{"narration": "Morning or evening: which one builds more muscle?"},
                   {"narration": "One side."}, {"narration": "The other side."},
                   {"narration": "What to do."}],
        "sources": ["30704301"],
        "references": [{"pmid": "30704301", "abstract": "A. CONCLUSIONS: size gains were similar.",
                        "conclusion": "size gains were similar."}],
        "claims": [{"scene": 1, "pmid": "30704301", "quote": "size gains were similar."}],
        "sides": {"a": {"label": "morning", "pmids": ["30704301"]},
                  "b": {"label": "evening", "pmids": ["30704301"]},
                  "verdict": "no_difference",
                  "action": "train when you will turn up"},
    }
    script.update(overrides)
    return script


class ComparisonRules(unittest.TestCase):
    def test_a_two_sided_comparison_passes(self):
        self.assertEqual(quality_check.comparison_problems(side_script()), [])

    def test_a_missing_side_is_refused(self):
        script = side_script()
        del script["sides"]["b"]
        problems = quality_check.comparison_problems(script)
        self.assertTrue(any("Side B is missing" in p for p in problems), problems)

    def test_a_side_without_a_paper_is_refused(self):
        script = side_script()
        script["sides"]["b"]["pmids"] = []
        problems = quality_check.comparison_problems(script)
        self.assertTrue(any("no cited paper" in p for p in problems), problems)

    def test_a_side_citing_an_unlisted_paper_is_refused(self):
        script = side_script()
        script["sides"]["a"]["pmids"] = ["99999999"]
        problems = quality_check.comparison_problems(script)
        self.assertTrue(any("does not list in sources" in p for p in problems), problems)

    def test_a_hook_naming_a_stake_is_accepted(self):
        # Owner's rule, 2026-12-12 and again 2026-12-15: the opening has to name a
        # stake or a mistake. A question is no longer required, so a statement
        # that carries the stake passes. This replaces the older
        # "does not ask" rule, which was dropped when the owner changed it.
        script = side_script()
        script["scenes"][0]["narration"] = "Morning training is better for size."
        problems = quality_check.comparison_problems(script)
        self.assertFalse(any("stake" in p for p in problems), problems)

    def test_a_hook_too_short_to_carry_a_stake_is_refused(self):
        script = side_script()
        script["scenes"][0]["narration"] = "Morning wins."
        problems = quality_check.comparison_problems(script)
        self.assertTrue(any("too short" in p for p in problems), problems)

    def test_a_script_that_is_not_a_comparison_is_refused(self):
        problems = quality_check.comparison_problems({"scenes": [{"narration": "x?"}]})
        self.assertTrue(problems)


class PairList(unittest.TestCase):
    def _write(self, directory):
        path = os.path.join(directory, "pairs.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(PAIRS, f)
        return path

    def test_the_best_evidenced_pair_comes_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp)
            self.assertEqual(comparisons.load_topics(path)[0]["topic"], "Morning vs Evening Training")

    def test_a_used_pair_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp)
            pair = comparisons.next_comparison(["Morning vs Evening Training"], path=path)
        self.assertNotEqual(pair["topic"], "Morning vs Evening Training")

    def test_with_nothing_used_the_top_pair_is_picked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp)
            pair = comparisons.next_comparison([], path=path)
        self.assertEqual(pair["topic"], "Morning vs Evening Training")

    def test_every_pair_on_the_real_list_cites_a_paper(self):
        for pair in comparisons.load_topics():
            self.assertTrue(pair["pmids"], pair["topic"])


    def test_a_pair_from_the_last_family_is_spaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp)
            # The most recent comparison was a training pair, so the next pick is
            # the weight-loss pair even though a training pair ranks higher.
            pair = comparisons.next_comparison(["Morning vs Evening Training"], path=path)
        self.assertEqual(pair["topic"], "Fasting vs Calorie Restriction")


if __name__ == "__main__":
    unittest.main()

class SpentPairTest(unittest.TestCase):
    """A pair whose subject already aired is not handed back to the writer."""

    def test_a_pair_is_spent_when_its_subject_words_are_covered(self):
        import comparisons

        pairs = comparisons.load_topics()
        morning = [p for p in pairs if p["topic"] == "Morning vs Evening Training"][0]
        self.assertTrue(comparisons.is_used(morning, ["Morning vs Evening Training Timing"]))

    def test_another_pair_is_still_available(self):
        import comparisons

        pairs = comparisons.load_topics()
        machines = [p for p in pairs if p["topic"] == "Free Weights vs Machines"][0]
        self.assertFalse(comparisons.is_used(machines, ["Morning vs Evening Training Timing"]))

    def test_a_pair_is_spent_when_both_sides_appear_under_another_label(self):
        import comparisons

        pairs = comparisons.load_topics()
        cold_hot = [
            p for p in pairs
            if p["a"] == "cold water immersion" and p["b"] == "hot water immersion"
        ][0]

        # The episode aired on 2026-12-11 under a label that inserts "versus"
        # between the two sides, so neither side is a substring of it. The pair
        # came straight back on 2026-12-12 until the sides were compared as
        # subject words instead of substrings.
        self.assertTrue(comparisons.is_used(cold_hot, ["Cold Versus Hot Water Immersion"]))

class PairSubjectCoverageTest(unittest.TestCase):
    """Every pair must be recognisable as a subject when it airs.

    Nine of the nineteen pairs matched no subject group before 2026-12-12, so
    the seven-day rule could not see them at all. The check is per pair, not
    per theme, so adding a pair without its words fails here instead of
    restaging the episode a day later.
    """

    def test_every_pair_has_at_least_one_subject_group(self):
        import comparisons
        import topics

        missing = []
        for pair in comparisons.load_topics(comparisons.TOPICS):
            text = "%s %s %s" % (pair.get("topic", ""), pair.get("a", ""), pair.get("b", ""))
            if not topics.subject_tokens(text):
                missing.append(pair.get("topic"))
        self.assertEqual(missing, [], f"pairs with no subject group: {missing}")

    def test_a_published_label_maps_to_its_pair_group(self):
        import topics

        self.assertIn(
            "cold_vs_hot_water",
            topics.subject_tokens("Cold Versus Hot Water Immersion"),
        )
        self.assertIn(
            "free_weights_vs_machines",
            topics.subject_tokens("Machine-Only Training Costs You Free-Weight Strength"),
        )

    def test_pair_groups_stay_narrow(self):
        import topics

        # "cardio" alone would tie HIIT to the weights-and-cardio ordering pair,
        # and a plain hypertrophy title must not look like a rep-speed episode.
        self.assertNotIn("weights_vs_cardio_order", topics.subject_tokens("HIIT vs Steady Cardio"))
        self.assertNotIn("hiit_vs_steady_cardio", topics.subject_tokens("Weights Before vs After Cardio"))
        self.assertNotIn("rep_speed", topics.subject_tokens("Progressive Overload Explained"))


class RecentSubjectTest(unittest.TestCase):
    """A pair whose subject aired this week is not handed to the writer."""

    def test_a_pair_in_the_recent_subject_window_is_skipped(self):
        import comparisons
        from topics import subject_tokens

        pairs = comparisons.load_topics()
        fasting = [p for p in pairs if "Fasting" in p["topic"]][0]
        self.assertTrue(subject_tokens(fasting["topic"]) & {"fasting"})
        chosen = comparisons.next_comparison([], recent_subjects={"fasting"})
        self.assertIsNotNone(chosen)
        self.assertFalse(subject_tokens(chosen["topic"]) & {"fasting"})
