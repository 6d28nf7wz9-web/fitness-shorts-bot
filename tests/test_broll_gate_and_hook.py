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

    def test_non_lifting_scene_rejects_scenery_and_off_subject_clips(self):
        self.assertTrue(gate_rejects(MOUNTAIN, "cooking healthy meal", "Eat more protein."))
        boxing = hit(7, "fight, exercise, fitness, sport, action, training, gym")
        self.assertTrue(gate_rejects(boxing, "athlete sleeping in bed|workout recovery rest", "Does a nighttime drink help you recover?"))
        bed = hit(8, "woman, sleeping, bed, bedroom, night")
        self.assertFalse(gate_rejects(bed, "athlete sleeping in bed|workout recovery rest", "Does a nighttime drink help you recover?"))
        self.assertFalse(gate_rejects(hit(9, "mountain, hiking, trail"), "mountain hiking trail", ""))

    def test_hook_keeps_question_mark_after_six_word_cut(self):
        t = hook_text({"hook": "Does a nighttime drink really help you recover?"}, [])
        self.assertEqual(t, "DOES A NIGHTTIME DRINK REALLY HELP?")

    def test_hook_scene_captions_are_suppressed(self):
        src = open("assemble.py", encoding="utf-8").read()
        self.assertIn("if idx == 0 and hook_on_screen", src)

    def test_hook_falls_back_to_first_narration_sentence(self):
        self.assertTrue(hook_text({}, [{"narration": NARR}]).startswith("STOP BENDING"))

    def test_hook_markup_is_escaped_and_large(self):
        out = hook_html("STOP <B>")
        self.assertIn("font-size:110px", out)
        self.assertNotIn("<B>", out)


if __name__ == "__main__":
    unittest.main()
