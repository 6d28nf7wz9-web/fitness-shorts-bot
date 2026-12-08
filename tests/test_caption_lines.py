"""Captions must read as whole phrases: no single word lines, no scene crossings."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "merged_look"))

from captions import caption_plan  # noqa: E402

SCENES = [
    {"narration": "Two phones on the same charger. One full, one dead."},
    {"narration": "Muscles recover on a charge cycle too."},
    {"narration": "Train hard and you drain the tank. Sleep refills it."},
    {"narration": "Skip sleep and the next session costs more than it gives."},
    {"narration": "Give it seven hours and the same workout builds more."},
]


def fake_words(scenes, per_word=0.34, gap=0.05):
    words, t = [], 0.0
    for scene in scenes:
        for token in re.findall(r"[A-Za-z0-9']+[.,;:!?]?", scene["narration"]):
            words.append({"w": token, "t": round(t, 3), "d": per_word})
            t += per_word + gap
    return words


def plan(scenes=SCENES):
    words = fake_words(scenes)
    durations = [2.9, 2.2, 3.1, 3.3, 3.0]
    starts, acc = [], 0.0
    for d in durations:
        starts.append(round(acc, 2))
        acc += d
    return caption_plan(scenes, words, starts, round(acc, 2)), starts, round(acc, 2)


class CaptionPlanTest(unittest.TestCase):
    def test_no_line_is_a_single_word(self):
        caps, _, _ = plan()
        for cap in caps:
            self.assertGreaterEqual(len(cap["words"]), 2, cap["words"])

    def test_no_line_crosses_a_scene(self):
        caps, _, _ = plan()
        for cap in caps:
            self.assertEqual(len({cap["scene"]}), 1)

    def test_no_line_starts_with_the_tail_of_a_sentence(self):
        caps, _, _ = plan()
        for cap in caps:
            first = str(cap["words"][0]["w"])
            self.assertFalse(first.endswith("."), (cap["scene"], first))
            for word in cap["words"][:-1]:
                self.assertFalse(str(word["w"]).endswith("."), (cap["scene"], word["w"]))

    def test_lines_stay_inside_their_scene_window(self):
        caps, starts, total = plan()
        for cap in caps:
            lo = starts[cap["scene"]]
            hi = starts[cap["scene"] + 1] if cap["scene"] + 1 < len(starts) else total
            self.assertGreaterEqual(cap["start"], lo - 0.001, (cap["scene"], cap["start"], lo))
            self.assertLessEqual(cap["end"], hi + 0.001, (cap["scene"], cap["end"], hi))
            self.assertLess(cap["start"], cap["end"])

    def test_lines_are_ordered_and_do_not_overlap(self):
        caps, _, _ = plan()
        for a, b in zip(caps, caps[1:]):
            self.assertLessEqual(a["end"], b["start"] + 0.001)

    def test_every_word_lands_in_a_line(self):
        caps, _, _ = plan()
        total = sum(len(c["words"]) for c in caps)
        self.assertEqual(total, len(fake_words(SCENES)))

    def test_a_line_never_mixes_two_sentences(self):
        caps, _, _ = plan()
        for cap in caps:
            text = " ".join(str(w["w"]) for w in cap["words"])
            self.assertNotRegex(text, r"\.\s+\S", (cap["scene"], text))

    def test_transcript_that_does_not_match_the_script_still_plans(self):
        """The transcript can spell a line differently; the plan must not slide."""
        words = fake_words(SCENES)
        words[0] = {"w": "2", "t": 0.0, "d": 0.34}
        words = words + [{"w": "uh", "t": 17.0, "d": 0.3}]
        caps, starts, total = plan()
        caps = caption_plan(SCENES, words, starts, total)
        self.assertGreaterEqual(len(caps), len(SCENES))
        for cap in caps:
            self.assertGreaterEqual(len(cap["words"]), 2)
            hi = starts[cap["scene"] + 1] if cap["scene"] + 1 < len(starts) else total
            self.assertLessEqual(cap["end"], hi + 0.001)

    def test_a_dropped_clause_does_not_shift_later_scenes(self):
        """The transcript can lose a few words; the next scene must not absorb them."""
        words = fake_words(SCENES)
        trimmed = words[:10] + words[14:]  # scene 2 loses its first four words
        durations = [2.9, 2.2, 3.1, 3.3, 3.0]
        starts, acc = [], 0.0
        for d in durations:
            starts.append(round(acc, 2))
            acc += d
        caps = caption_plan(SCENES, trimmed, starts, round(acc, 2))
        for cap in caps:
            text = " ".join(str(w["w"]) for w in cap["words"])
            self.assertFalse("too." in text and "Train" in text, text)
        self.assertTrue(any("charge" in " ".join(str(w["w"]) for w in c["words"]) for c in caps))

    def test_a_scene_missing_from_the_captions_file_still_gets_a_line(self):
        """assemble.py leaves the hook scene out; the paper look must not go blank."""
        words = fake_words(SCENES)[10:]  # the captions file skips the hook scene
        durations = [2.9, 2.2, 3.1, 3.3, 3.0]
        starts, acc = [], 0.0
        for d in durations:
            starts.append(round(acc, 2))
            acc += d
        caps = caption_plan(SCENES, words, starts, round(acc, 2))
        opening = [c for c in caps if c["scene"] == 0]
        self.assertTrue(opening, "the opening scene has no caption")
        self.assertEqual(opening[0]["start"], 0.0)
        text = " ".join(str(w["w"]) for w in opening[0]["words"])
        self.assertIn("phones", text.lower())
        for cap in caps:
            self.assertGreaterEqual(len(cap["words"]), 2)


if __name__ == "__main__":
    unittest.main()
