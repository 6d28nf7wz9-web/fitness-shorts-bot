import json, unittest
from workout_mode import clip_matches_exercise, build_filter

EX = {e["id"]: e for e in json.load(open("exercises.json"))}


class Gate(unittest.TestCase):
    def test_accepts_named_exercise(self):
        self.assertTrue(clip_matches_exercise({"tags": "man, push-ups, fitness"}, EX["pushup"]))
        self.assertTrue(clip_matches_exercise({"tags": "fitness", "pageURL": "https://x/video/woman-doing-squats-123/"}, EX["squat"]))

    def test_rejects_generic_gym(self):
        self.assertFalse(clip_matches_exercise({"tags": "gym, workout, fitness, treadmill"}, EX["squat"]))

    def test_rejects_blocked_homonyms(self):
        self.assertFalse(clip_matches_exercise({"tags": "wooden plank, table"}, EX["plank"]))
        self.assertFalse(clip_matches_exercise({"tags": "barbell squat rack"}, EX["squat"]))

    def test_filter_has_hook_and_countdown(self):
        f = build_filter("SQUATS", "Stronger legs")
        self.assertIn("lt(t,1.6)", f)
        self.assertIn("eif", f)


if __name__ == "__main__":
    unittest.main()
