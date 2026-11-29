"""Fix 1 (b-roll relevance gate) and Fix 2 (first-frame hook) regression tests."""
import unittest

from clips import keyword_variants
from relevance import concrete_queries, gate_rejects, relevance
from hyperframes_render import hook_text, hook_html, HOOK_MAX_WORDS

KW = "romanian deadlift barbell|barbell hip hinge gym"
NARR = "Stop bending down on Romanian deadlifts. Push your hips back and keep the bar close."


def hit(i, tags):
    return {"id": i, "tags": tags, "pageURL": f"https://example.invalid/videos/{tags.split(',')[0].replace(' ', '-')}-{i}/"}


MOUNTAIN = hit(1, "mountain, road, landscape, nature, travel, sport, fitness")
SURFER = hit(2, "surfer, wave, ocean, sea, surfing, sport, water")
BEACH = hit(3, "beach, sand, sea, empty, sunset, drone, aerial, fitness")
DEADLIFT = hit(4, "deadlift, barbell, gym, weightlifting, powerlifting")
GYM_OK = hit(5, "man, barbell, gym, workout, lifting")


class GateTests(unittest.TestCase):
    def test_rejects_live_deadlift_video_clips(self):
        for bad in (MOUNTAIN, SURFER, BEACH):
            self.assertTrue(gate_rejects(bad, KW, NARR))
            self.assertEqual(relevance(bad, KW, NARR), 0)

    def test_accepts_real_lift_footage(self):
        for good in (DEADLIFT, GYM_OK):
            self.assertFalse(gate_rejects(good, KW, NARR))
            self.assertGreaterEqual(relevance(good, KW, NARR), 1)

    def test_non_lifting_scene_is_not_gated(self):
        self.assertFalse(gate_rejects(MOUNTAIN, "cooking healthy meal", "Eat more protein."))

    def test_untagged_clip_rejected_for_lifting_scene(self):
        self.assertTrue(gate_rejects(hit(6, "man, smiling, office"), KW, NARR))

    def test_concrete_query_first_and_no_false_match_on_grow(self):
        self.assertEqual(keyword_variants(KW, NARR)[0], "barbell romanian deadlift gym")
        self.assertEqual(concrete_queries("muscle growth", "grow stronger rows of food"), [])


class HookTests(unittest.TestCase):
    def test_hook_max_six_words_uppercase(self):
        t = hook_text({"hook": "Stop bending down on Romanian deadlifts."}, [])
        self.assertEqual(t, "STOP BENDING DOWN ON ROMANIAN DEADLIFTS")
        self.assertLessEqual(len(hook_text({"hook": "a b c d e f g h"}, []).split()), HOOK_MAX_WORDS)

    def test_hook_falls_back_to_first_narration_sentence(self):
        self.assertTrue(hook_text({}, [{"narration": NARR}]).startswith("STOP BENDING"))

    def test_hook_markup_is_escaped_and_large(self):
        out = hook_html("STOP <B>")
        self.assertIn("font-size:110px", out)
        self.assertNotIn("<B>", out)


if __name__ == "__main__":
    unittest.main()
