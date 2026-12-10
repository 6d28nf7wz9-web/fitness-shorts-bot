"""The showman is the base look from 2026-12-10, and a slot that misses it must not publish."""

import json
import unittest
from datetime import datetime, timezone

import cartoon_pilot as pilot
import choose_look
import merged_look
import showman_look as adapter


def script():
    return {
        "series": "Head to Head",
        "topic": "Morning vs Evening Training",
        "title": "Morning or evening?",
        "scenes": [
            {"narration": "Morning or evening: which one builds more muscle?",
             "visual_title": "A vs B", "visual_instruction": "two panels"},
            {"narration": "Morning training produced the same size gains as evening training in the trials.",
             "visual_title": "Morning", "visual_instruction": "one panel"},
            {"narration": "Evening training produced similar strength gains across the studies.",
             "visual_title": "Evening", "visual_instruction": "one panel"},
            {"narration": "Train at the hour you will keep, because the evidence does not pick one for you.",
             "visual_title": "Do", "visual_instruction": "one panel"},
        ],
        "claims": [{"scene": 2, "pmid": "30704301", "quote": "similar."}],
        "references": [{"pmid": "30704301", "journal": "Sports Medicine", "year": "2024",
                        "title": "Time of day and training adaptations"}],
    }


class ChooseLookTests(unittest.TestCase):
    def test_every_slot_builds_the_showman(self):
        for hour in (5, 11, 17, 22):
            self.assertEqual(
                choose_look.look_for(datetime(2026, 12, 10, hour, 17, tzinfo=timezone.utc)),
                "showman",
            )

    def test_forced_look_still_overrides_for_previews(self):
        self.assertEqual(choose_look.look_for(forced="lib_a"), "lib_a")
        self.assertEqual(choose_look.look_for(forced="cinematic"), "cinematic")

    def test_env_says_showman_and_keeps_the_cinematic_build_off(self):
        lines = choose_look.env_lines("showman")
        self.assertIn("LOOK=showman", lines)
        self.assertIn("CINEMATIC_LOOK=0", lines)
        self.assertIn("MERGED_LOOK=1", lines)


class BlockTests(unittest.TestCase):
    def test_one_block_per_scene_with_a_known_drawing(self):
        blocks = adapter.cartoon_blocks(script())
        self.assertEqual(len(blocks), 4)
        for block in blocks:
            # The ending plate is registered by with_blocks, since it carries the
            # verdict words of this script rather than being a fixed library drawing.
            if block["diagram"] == adapter.LAST_SCENE_BLOCK:
                continue
            self.assertIn(block["diagram"], pilot.DIAGRAMS)

    def test_the_opening_scene_gets_a_hook_device(self):
        block = adapter.cartoon_blocks(script())[0]
        self.assertIn(block["hook"], ("slam", "stamp", "question", "split"))
        self.assertTrue(block["hook_text"])

    def test_no_two_scenes_in_a_row_use_the_same_pose(self):
        blocks = adapter.cartoon_blocks(script())
        poses = [block["poses"][0][1] for block in blocks]
        for first, second in zip(poses, poses[1:]):
            self.assertNotEqual(first, second)

    def test_the_citation_lands_on_the_scene_that_carries_the_claim(self):
        blocks = adapter.cartoon_blocks(script())
        self.assertEqual([i for i, b in enumerate(blocks) if b["citation"]], [1])

    def test_the_adapter_does_not_change_the_script_it_was_given(self):
        original = script()
        adapter.with_blocks(original)
        self.assertNotIn("cartoon", original["scenes"][0])

    def test_the_citation_line_comes_from_the_paper(self):
        label, title = adapter.citation_line(script())
        self.assertEqual(label, "SPORTS MEDICINE 2024")
        self.assertIn("Time of day", title)


class FallbackTests(unittest.TestCase):
    def test_a_showman_slot_that_did_not_build_must_not_publish(self):
        self.assertTrue(merged_look.look_fallback("showman", None))
        self.assertTrue(merged_look.look_fallback("showman", "paper"))

    def test_a_showman_slot_that_built_is_fine(self):
        self.assertFalse(merged_look.look_fallback("showman", "showman"))


if __name__ == "__main__":
    unittest.main()


class ClearanceTests(unittest.TestCase):
    """The owner sees the frames before anything in the new look publishes."""

    def setUp(self):
        import os
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.cwd = os.getcwd()
        os.chdir(self.dir)
        os.makedirs("output", exist_ok=True)

    def tearDown(self):
        import os
        os.chdir(self.cwd)

    def write_status(self, applied):
        with open("output/look_status.json", "w", encoding="utf-8") as f:
            json.dump({"requested": "showman", "applied": applied, "fallback": False}, f)

    def test_a_showman_video_waits_for_clearance(self):
        import upload_guards
        self.write_status("showman")
        self.assertTrue(upload_guards.look_clearance_reason())

    def test_clearance_lets_it_publish(self):
        import upload_guards
        self.write_status("showman")
        with open("showman_cleared.json", "w", encoding="utf-8") as f:
            f.write('{"cleared_by": "owner", "cleared_at": "2026-12-10"}')
        self.assertEqual(upload_guards.look_clearance_reason(), "")

    def test_other_looks_are_not_affected(self):
        import upload_guards
        self.write_status("lib_a")
        self.assertEqual(upload_guards.look_clearance_reason(), "")


class VerdictPlateTest(unittest.TestCase):
    """Owner's note, 2026-12-10: a box that never fills cannot ship."""

    def setUp(self):
        import showman_look
        self.adapter = showman_look
        self.script = {
            "topic": "test topic",
            "scenes": [
                {"narration": "One.", "visual_title": "One"},
                {"narration": "Two.", "visual_title": "Two"},
                {"narration": "Protect sleep instead.", "visual_subtitle": "Skip the top up"},
            ],
        }

    def test_the_ending_prints_words_not_blank_lines(self):
        blocks = self.adapter.cartoon_blocks(self.script)
        self.assertEqual(blocks[-1]["diagram"], "showman_verdict")

    def test_the_blank_fact_plate_is_never_chosen(self):
        self.assertNotIn("myth_fact_split", self.adapter.SPARE_BLOCKS)
        for count in range(2, 9):
            script = {"topic": "t", "scenes": [{"narration": f"scene {i}"} for i in range(count)]}
            names = [b["diagram"] for b in self.adapter.cartoon_blocks(script)]
            self.assertNotIn("myth_fact_split", names)

    def test_the_verdict_words_come_from_the_last_scene(self):
        self.assertEqual(self.adapter._verdict_words(self.script), "Skip the top up")
