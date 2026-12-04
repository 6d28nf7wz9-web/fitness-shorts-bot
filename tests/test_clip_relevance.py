"""Regression tests for scene-specific stock footage matching and upload gating."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from clips import choose_clip, keyword_variants
from quality_check import main as quality_check_main
from relevance import keyword_is_relevant, relevance


def make_hit(hit_id, tags):
    return {
        "id": hit_id,
        "tags": tags,
        "pageURL": f"https://example.invalid/video/{hit_id}",
        "duration": 20,
        "videos": {
            "medium": {
                "url": f"https://example.invalid/video/{hit_id}.mp4",
                "width": 1080,
                "height": 1920,
                "size": 100_000,
            }
        },
    }


class ClipRelevanceRegressionTests(unittest.TestCase):
    def test_weak_stock_query_is_validated_against_scene_context(self):
        self.assertFalse(keyword_is_relevant("water bottle hydration"))
        self.assertTrue(keyword_is_relevant(
            "water bottle hydration",
            "Hydration supports performance during workout training."
        ))

    def test_unrelated_weak_query_stays_rejected(self):
        self.assertFalse(keyword_is_relevant(
            "water bottle on table",
            "A person discusses a general history topic."
        ))

    def test_category_fallback_cannot_turn_food_footage_into_a_training_match(self):
        food_hit = make_hit(
            11638,
            "chop vegetables food cooking kitchen meal dinner healthy cuisine",
        )

        def search_only_food_fallback(query):
            return [food_hit] if query == "cooking healthy meal" else []

        scene_keywords = "gym workout|weight training|fitness training"
        narration = "Synthetic hormones flood your blood and confuse your brain signals."

        with patch("clips.search", side_effect=search_only_food_fallback):
            with patch.dict(os.environ, {"ALLOW_CATEGORY_ONLY_CLIPS": "0"}):
                with self.assertRaisesRegex(RuntimeError, "No specific footage match"):
                    choose_clip(scene_keywords, 2.5, set(), context=narration)

    def test_demographic_and_pose_words_do_not_make_a_bird_a_specific_fitness_match(self):
        bird = {"tags": "bullfinch male bird nature sitting perched"}
        score = relevance(
            bird,
            "male athlete sitting thoughtfully on gym bench",
            "Steroids quickly shut down your testes.",
        )
        self.assertEqual(score, 0)

    def test_incidental_night_tag_does_not_make_castle_a_food_match(self):
        castle = {
            "tags": "building castle japanese castle osaka castle crescent moon night view",
            "pageURL": "https://example.invalid/video/osaka-castle",
        }
        score = relevance(
            castle,
            "person eating yogurt|kitchen counter night|healthy food",
            "Late night eating does not store fat.",
        )
        self.assertLess(score, 2)

    def test_single_apple_tag_does_not_make_a_bear_a_specific_food_match(self):
        bear = {
            "tags": "bear mammal apple lake animal wildlife nature jungle water",
            "pageURL": "https://example.invalid/video/bear-apple",
        }
        score = relevance(
            bear,
            "hand holding apple|nutrition label close up|healthy food",
            "A late snack works if it fits your calorie budget.",
        )
        self.assertLess(score, 2)

    def test_choose_clip_rejects_castle_returned_for_nighttime_food_scene(self):
        castle = make_hit(
            250395,
            "building castle japanese castle osaka castle crescent moon night view",
        )
        with patch("clips.search", return_value=[castle]):
            with patch.dict(os.environ, {"ALLOW_CATEGORY_ONLY_CLIPS": "0"}):
                with self.assertRaisesRegex(RuntimeError, "No specific footage match"):
                    choose_clip(
                        "person eating yogurt|kitchen counter night|healthy food",
                        2.5,
                        set(),
                        context="Late night eating does not store fat.",
                    )

    def test_generic_swimming_word_does_not_match_jellyfish_to_sperm_scene(self):
        jellyfish = {"tags": "jellyfish tank water marine aquarium sea swimming"}
        score = relevance(
            jellyfish,
            "microscopic sperm cells swimming in lab sample",
            "Natural sperm and testosterone production.",
        )
        self.assertLess(score, 2)

    def test_real_scene_specific_terms_still_select_a_matching_clip(self):
        relevant_hit = make_hit(
            9001,
            "steroid injection gym fitness training",
        )
        with patch("clips.search", return_value=[relevant_hit]):
            with patch.dict(os.environ, {"ALLOW_CATEGORY_ONLY_CLIPS": "0"}):
                _, selected, _, _ = choose_clip(
                    "steroid injection in gym",
                    2.5,
                    set(),
                    context="Steroid injections can affect testosterone.",
                )
        self.assertEqual(selected["id"], 9001)

    def test_generic_gym_clip_no_longer_stands_in_for_a_specific_subject(self):
        generic_gym_hit = {
            "tags": "gym workout strength training fitness",
            "pageURL": "https://example.invalid/video/gym-training",
        }
        score = relevance(
            generic_gym_hit,
            "athlete measuring health metrics|gym workout|weight training",
            "Stopping steroids never guarantees your natural testosterone returns.",
        )
        self.assertEqual(score, 0)

    def test_single_ambiguous_training_tag_is_not_enough_for_category_fallback(self):
        ambiguous_hit = {
            "tags": "jellyfish swimming underwater aquarium",
            "pageURL": "https://example.invalid/video/jellyfish",
        }
        score = relevance(
            ambiguous_hit,
            "microscopic sperm cells in lab sample",
            "Natural sperm and testosterone production.",
        )
        self.assertLess(score, 2)

    def test_choose_clip_accepts_gym_clip_that_matches_the_scene_subject(self):
        gym_hit = make_hit(
            9102,
            "gym workout strength training fitness health metrics measuring",
        )

        def search_gym_fallback(query):
            return [gym_hit] if query == "gym workout" else []

        with patch("clips.search", side_effect=search_gym_fallback):
            with patch.dict(os.environ, {"ALLOW_CATEGORY_ONLY_CLIPS": "0"}):
                _, selected, _, _ = choose_clip(
                    "athlete measuring health metrics|gym workout|weight training",
                    2.5,
                    set(),
                    context="Stopping steroids never guarantees your natural testosterone returns.",
                )

        self.assertEqual(selected["id"], 9102)

    def test_quality_gate_blocks_a_scene_when_every_cut_is_weak(self):
        scenes = [
            {"narration": "Steroids can shut down natural hormone signals."},
            {"narration": "Synthetic hormones may suppress the brain signals that normally regulate testosterone production."},
            {"narration": "Lower signaling can reduce sperm production and affect fertility over time in men."},
            {"narration": "Discuss hormone use with a qualified clinician before making any decisions about treatment."},
        ]
        clip_info = [
            {
                "scene": index,
                "source": "stock",
                "clips": [
                    {
                        "pixabay_id": 20000 + index,
                        "keyword": "gym workout",
                        "tags": "chop vegetables food cooking kitchen meal",
                        "page": f"https://example.invalid/video/{index}",
                    }
                ],
            }
            for index in range(1, 5)
        ]

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = os.path.join(tmp, "output")
            os.makedirs(output_dir)
            with open(os.path.join(output_dir, "script.json"), "w", encoding="utf-8") as f:
                json.dump({"title": "Hormone facts", "scenes": scenes}, f)
            with open(os.path.join(output_dir, "clips_info.json"), "w", encoding="utf-8") as f:
                json.dump(clip_info, f)

            original_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                captured = io.StringIO()
                with redirect_stdout(captured):
                    with self.assertRaises(SystemExit) as raised:
                        quality_check_main()
                self.assertEqual(raised.exception.code, 1)
                self.assertIn("blocking upload", captured.getvalue())
            finally:
                os.chdir(original_cwd)


    def test_narration_context_is_not_sent_to_stock_search_providers(self):
        relevant_hit = make_hit(
            9010,
            "dumbbell curl biceps gym strength training",
        )
        narration = (
            "Resistance-training studies show similar muscle growth across "
            "light and heavy loads when sets reach failure."
        )
        searched_queries = []

        def search_and_record(query):
            searched_queries.append(query)
            return [relevant_hit] if query == "dumbbell curl close up" else []

        with patch("clips.search", side_effect=search_and_record):
            with patch.dict(os.environ, {"ALLOW_CATEGORY_ONLY_CLIPS": "0"}):
                _, selected, _, _ = choose_clip(
                    "dumbbell curl close up|heavy dumbbell curl gym",
                    2.5,
                    set(),
                    context=narration,
                )

        self.assertEqual(selected["id"], 9010)
        self.assertNotIn(narration, searched_queries)
        self.assertTrue(searched_queries)
        self.assertTrue(all(len(query) <= 100 for query in searched_queries))

    def test_overlong_authored_stock_keyword_is_bounded(self):
        long_keyword = "resistance training " + "muscle growth " * 20
        variants = keyword_variants(long_keyword)

        self.assertTrue(variants)
        self.assertTrue(all(len(query) <= 100 for query in variants))



    def test_quality_gate_blocks_even_one_weak_cut_in_a_mixed_scene(self):
        scenes = [
            {"narration": "Steroids can shut down natural hormone signals."},
            {"narration": "Synthetic hormones may suppress the brain signals that normally regulate testosterone production."},
            {"narration": "Lower signaling can reduce sperm production and affect fertility over time in men."},
            {"narration": "Discuss hormone use with a qualified clinician before making any decisions about treatment."},
        ]
        clip_info = [
            {
                "scene": index,
                "source": "stock",
                "clips": [
                    {"pixabay_id": 30000 + index, "keyword": "testosterone", "tags": "testosterone hormone science"},
                    {"pixabay_id": 40000 + index, "keyword": "gym workout", "tags": "castle building architecture night"},
                ],
            }
            for index in range(1, 5)
        ]

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = os.path.join(tmp, "output")
            os.makedirs(output_dir)
            with open(os.path.join(output_dir, "script.json"), "w", encoding="utf-8") as f:
                json.dump({"title": "Hormone facts", "scenes": scenes}, f)
            with open(os.path.join(output_dir, "clips_info.json"), "w", encoding="utf-8") as f:
                json.dump(clip_info, f)

            original_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                captured = io.StringIO()
                with redirect_stdout(captured):
                    with self.assertRaises(SystemExit) as raised:
                        quality_check_main()
                self.assertEqual(raised.exception.code, 1)
                self.assertIn("1/2 footage cuts lack", captured.getvalue())
            finally:
                os.chdir(original_cwd)

    def test_quality_gate_requires_clip_metadata(self):
        scenes = [
            {"narration": "Steroids can shut down natural hormone signals."},
            {"narration": "Synthetic hormones may suppress the brain signals that normally regulate testosterone production."},
            {"narration": "Lower signaling can reduce sperm production and affect fertility over time in men."},
            {"narration": "Discuss hormone use with a qualified clinician before making any decisions about treatment."},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = os.path.join(tmp, "output")
            os.makedirs(output_dir)
            with open(os.path.join(output_dir, "script.json"), "w", encoding="utf-8") as f:
                json.dump({"title": "Hormone facts", "scenes": scenes}, f)

            original_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                captured = io.StringIO()
                with redirect_stdout(captured):
                    with self.assertRaises(SystemExit) as raised:
                        quality_check_main()
                self.assertEqual(raised.exception.code, 1)
                self.assertIn("Clip metadata is missing", captured.getvalue())
            finally:
                os.chdir(original_cwd)


if __name__ == "__main__":
    unittest.main()
