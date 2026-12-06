"""The merged look highlights the word being spoken, not every third word."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "merged_look" / "compose_short.py"


class CaptionHighlightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        words = []
        t = 0.0
        for word in ["does", "evening", "alcohol", "ruin", "your", "recovery"]:
            words.append({"w": word, "t": round(t, 3), "d": 0.4})
            t += 0.4
        (out / "words.json").write_text(json.dumps(words), encoding="utf-8")
        scenes = [{"visual_title": "DAY 1", "visual_subtitle": "alcohol and recovery"} for _ in range(5)]
        (out / "script.json").write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
        (out / "audio_info.json").write_text(
            json.dumps([{"seconds": 1.2, "scene": i + 1} for i in range(5)]), encoding="utf-8")
        subprocess.run(
            [sys.executable, str(COMPOSE), "--words", str(out / "words.json"),
             "--script", str(out / "script.json"), "--audio-info", str(out / "audio_info.json"),
             "--out-dir", str(out / "build"), "--here", str(ROOT / "merged_look")],
            check=True, capture_output=True, text=True)
        cls.html = (out / "build" / "index.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_word_gets_a_highlight_tween(self):
        spans = re.findall(r'class="w" id="(w\d+_\d+)"', self.html)
        self.assertEqual(len(spans), 6)
        for span in spans:
            self.assertIn(f'"#{span}", {{ color: "#D62027"', self.html)
        self.assertEqual(self.html.count('color: "#D62027"'), len(spans))

    def test_no_static_every_third_word_colour(self):
        self.assertNotIn("nth-child(3n)", self.html)

    def test_words_still_fade_in_on_their_own_timing(self):
        self.assertEqual(self.html.count("opacity: 0, y: 16"), 6)


if __name__ == "__main__":
    unittest.main()
