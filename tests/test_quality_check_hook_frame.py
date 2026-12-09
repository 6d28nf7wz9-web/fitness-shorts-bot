"""The quality gate must accept the drawn hook frame.

The hook frame replaces the stock footage on scene 1, so it carries no clip
metadata. The gate used to treat any source it did not recognise as stock
footage and block the upload with "Scene 1: no clip metadata", which failed a
real run on 2026-12-07.
"""

import contextlib
import io
import json
import os
import tempfile
import unittest

import quality_check

SCRIPT = {
    "title": "Why a clean pipe still bursts",
    "scenes": [
        {"narration": "A clean pipe flows, but a clogged pipe bursts.",
         "hook_contrast": ["a clean pipe", "a clogged pipe"]},
        {"narration": "Fibre scrapes the pipe wall and keeps the flow moving steadily all day long."},
        {"narration": "Water alone will not clear what is already stuck inside the pipe."},
        {"narration": "Add bulk slowly and drink more water with every single meal."},
    ],
}


class HookFrameGateTest(unittest.TestCase):
    def run_gate(self, clips):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "output"), exist_ok=True)
            with open(os.path.join(tmp, "output", "script.json"), "w", encoding="utf-8") as f:
                json.dump(SCRIPT, f)
            with open(os.path.join(tmp, "output", "clips_info.json"), "w", encoding="utf-8") as f:
                json.dump(clips, f)
            for entry in clips:
                open(os.path.join(tmp, os.path.basename(entry["file"])), "wb").close()
                entry["file"] = os.path.join(tmp, os.path.basename(entry["file"]))
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    quality_check.main()
                return out.getvalue()
            finally:
                os.chdir(previous)

    def test_hook_frame_scene_passes_the_gate(self):
        clips = [
            {"scene": 1, "source": "hook_frame", "file": "hook.mp4", "clips": []},
            {"scene": 2, "source": "stickman", "file": "s2.mp4", "clips": []},
            {"scene": 3, "source": "stickman", "file": "s3.mp4", "clips": []},
            {"scene": 4, "source": "stickman", "file": "s4.mp4", "clips": []},
        ]
        output = self.run_gate(clips)
        self.assertIn("PASS", output)
        self.assertNotIn("no clip metadata", output)


    def test_the_gate_reports_the_spoken_word_count(self):
        # The word count is the number a person clears, so the gate must print it.
        # It crashed with NameError on 2026-12-09 after the count moved into
        # script_problems and the print kept a variable that no longer existed.
        clips = [
            {"scene": 1, "source": "hook_frame", "file": "hook.mp4", "clips": []},
            {"scene": 2, "source": "stickman", "file": "s2.mp4", "clips": []},
            {"scene": 3, "source": "stickman", "file": "s3.mp4", "clips": []},
            {"scene": 4, "source": "stickman", "file": "s4.mp4", "clips": []},
        ]
        words = sum(len(scene["narration"].split()) for scene in SCRIPT["scenes"])
        output = self.run_gate(clips)
        self.assertIn(f"{words} spoken words", output)


if __name__ == "__main__":
    unittest.main()
