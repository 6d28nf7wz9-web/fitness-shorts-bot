"""The number under the figure names the real series and the real position.

It used to count fake days of a 30-day programme. These tests render the
composition with three scripts and read the markup it writes.
"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SCENES = [
    {"narration": "A burnt bulb leaves you in the dark.",
     "visual_title": "BURNT BULB", "visual_subtitle": "late caffeine",
     "visual_type": "diagram", "visual_instruction": "x", "keyword": "k"},
    {"narration": "Caffeine taken late delays sleep onset.",
     "visual_title": "DELAYED SLEEP", "visual_subtitle": "deep recovery",
     "visual_type": "diagram", "visual_instruction": "x", "keyword": "k"},
    {"narration": "Cut it off eight hours before bed.",
     "visual_title": "EIGHT HOURS", "visual_subtitle": "before bed",
     "visual_type": "diagram", "visual_instruction": "x", "keyword": "k"},
]


def render(script):
    """Run the composition on a script and return its stdout and index.html."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        words, t = [], 0.0
        for scene in script["scenes"]:
            for word in scene["narration"].split():
                words.append({"w": word, "t": round(t, 2), "d": 0.3})
                t += 0.35
        (tmp / "words.json").write_text(json.dumps(words))
        (tmp / "audio.json").write_text(json.dumps([{"seconds": 2.0}] * len(script["scenes"])))
        (tmp / "script.json").write_text(json.dumps(script))
        out = tmp / "out"
        done = subprocess.run(
            [sys.executable, "merged_look/compose_short.py",
             "--words", str(tmp / "words.json"),
             "--script", str(tmp / "script.json"),
             "--audio-info", str(tmp / "audio.json"),
             "--out-dir", str(out)],
            cwd=ROOT, capture_output=True, text=True,
        )
        if done.returncode != 0:
            raise AssertionError(done.stderr[-2000:])
        return done.stdout, (out / "index.html").read_text()


def counter_block(html):
    match = re.search(r'<div class="counter">.*?</div></div>', html, re.S)
    return " ".join(match.group(0).split()) if match else ""


class SeriesCounter(unittest.TestCase):
    def test_a_series_with_a_fixed_arc_shows_its_position_out_of_the_total(self):
        out, html = render({"series": "Diet Basics", "episode_number": 1, "scenes": SCENES})
        block = counter_block(html)
        self.assertIn("DIET BASICS", block)
        self.assertIn(">01<", block)
        self.assertIn("OF 15", block)
        self.assertIn("SERIES COUNTER: DIET BASICS 01 OF 15", out)

    def test_a_recurring_series_shows_its_position_without_inventing_a_total(self):
        out, html = render({"series": "Hormone Lab", "episode_number": 16, "scenes": SCENES})
        block = counter_block(html)
        self.assertIn("HORMONE LAB", block)
        self.assertIn(">16<", block)
        self.assertIn("IN THE SERIES", block)
        self.assertNotIn("OF 6", block)

    def test_a_video_in_no_series_shows_no_number(self):
        out, html = render({"scenes": SCENES})
        self.assertEqual(counter_block(html), "")
        self.assertIn("SERIES COUNTER: none", out)

    def test_the_fake_day_count_is_gone(self):
        _, html = render({"series": "Gym Myth Court", "episode_number": 20, "scenes": SCENES})
        self.assertNotIn(">DAYS<", html)
        self.assertNotIn('id="counter">00<', html)


if __name__ == "__main__":
    unittest.main()
