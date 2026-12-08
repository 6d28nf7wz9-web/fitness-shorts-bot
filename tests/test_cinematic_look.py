"""Checks for the cinematic look that need no network and no renderer."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "merged_look" / "cinematic"))

import compose  # noqa: E402
import motion  # noqa: E402
import set as scene_set  # noqa: E402


class PlateTest(unittest.TestCase):
    def test_every_plate_is_full_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            plates = scene_set.build_all(5, Path(tmp))
            self.assertEqual(len(plates), 5)
            from PIL import Image

            for plate in plates:
                with Image.open(plate) as image:
                    self.assertEqual(image.size, (1080, 1920))

    def test_the_hook_plate_keeps_the_same_set(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            sys.path.insert(0, str(ROOT))
            from hook_frame import render_hook_png

            pair = render_hook_png("parked engine", "running engine", str(Path(tmp) / "pair.png"))
            reference = Image.open(scene_set.REFERENCE).convert("RGB")
            plain = scene_set._framed(reference, 1.0, 0.5, 0.5)
            hook = Image.open(scene_set.plate(0, Path(tmp) / "hook.png", Path(pair))).convert("RGB")
        # Same gym, same light: the frame above the boards is untouched, so the
        # two states are added to the scene rather than shot somewhere else.
        self.assertEqual(plain.getpixel((540, 80)), hook.getpixel((540, 80)))
        # And the boards are actually drawn.
        self.assertNotEqual(plain.getpixel((270, 1100)), hook.getpixel((270, 1100)))

    def test_screen_variant_turns_paper_into_a_dark_screen(self):
        from PIL import Image

        paper = Image.new("RGB", (40, 40), (251, 243, 230))
        ink = Image.new("RGB", (40, 40), (18, 18, 18))
        self.assertLess(sum(scene_set.screen_variant(paper).getpixel((0, 0))), 120)
        self.assertGreater(sum(scene_set.screen_variant(ink).getpixel((0, 0))), 600)

    def test_screen_variant_keeps_the_red_accent(self):
        from PIL import Image

        accent = Image.new("RGB", (40, 40), (214, 40, 40))
        red, green, blue = scene_set.screen_variant(accent).getpixel((0, 0))
        self.assertGreater(red, 150)
        self.assertLess(green, 90)


class ComposeTest(unittest.TestCase):
    def _script(self):
        return {
            "title": "Parked Engine",
            "scenes": [
                {"narration": "A parked engine cools faster than a slow one.",
                 "visual_title": "Parked Engine",
                 "hook_contrast": ["parked engine", "running engine"]},
                {"narration": "Your recovery works the same way.", "visual_title": "Recovery"},
                {"narration": "Blood flow carries the waste out.", "visual_title": "Blood Flow"},
                {"narration": "Light movement beats total rest.", "visual_title": "Light Movement"},
                {"narration": "Move a little every day.", "visual_title": "Every Day"},
            ],
        }

    def _audio(self):
        return [{"seconds": 4.0} for _ in range(5)]

    def _words(self):
        words, t = [], 0.0
        for _ in range(24):
            words.append({"w": "word", "t": round(t, 2), "d": 0.3})
            t += 0.35
        return words

    def test_the_hook_beat_has_no_panel_over_the_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            plates = scene_set.build_all(5, tmp / "plates")
            index = compose.build_composition(self._script(), self._audio(), self._words(),
                                             plates, tmp)
            html = index.read_text(encoding="utf-8")
        self.assertNotIn('id="panel0"', html)
        self.assertNotIn('id="fg0"', html)
        self.assertIn('id="panel1"', html)
        self.assertIn('id="img0"', html)

    def test_captions_stop_before_the_end_card(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            plates = scene_set.build_all(5, tmp / "plates")
            index = compose.build_composition(self._script(), self._audio(), self._words(),
                                             plates, tmp)
            html = index.read_text(encoding="utf-8")
        total = 20.0
        for line in html.splitlines():
            if 'class="clip cap"' in line:
                start = float(line.split('data-start="')[1].split('"')[0])
                duration = float(line.split('data-duration="')[1].split('"')[0])
                self.assertLessEqual(round(start + duration, 2), total + 0.01)

    def test_beat_four_pulls_back(self):
        self.assertEqual(compose.PULL_BACK[3][0] > compose.PULL_BACK[3][1], True)

    def test_headings_and_chunks(self):
        self.assertEqual(compose.heading_for({"visual_title": "Parked Engine"}), "Parked Engine")
        self.assertEqual(compose.heading_for({"narration": "a parked car engine cools"}), "A parked car")
        self.assertEqual(len(compose.chunks([{"w": str(i)} for i in range(7)])), 3)

    def test_figures_are_svg(self):
        for kind in compose.FIGURES:
            self.assertTrue(compose.figure(kind).startswith("<svg"))


class MotionTest(unittest.TestCase):
    def test_shift_recovers_a_known_offset(self):
        import numpy as np

        base = np.zeros((128, 128), dtype=np.float32)
        base[40:60, 40:60] = 255.0
        moved = np.roll(base, 3, axis=1)
        dx, dy = motion._shift(base, moved)
        self.assertAlmostEqual(abs(dx), 3.0, delta=0.5)
        self.assertAlmostEqual(abs(dy), 0.0, delta=0.5)

    def test_limit_is_tighter_than_the_rejected_cut(self):
        # the rejected cut measured 0.62 px, the approved one under 0.01
        self.assertLess(motion.MAX_JITTER, 0.3)
        self.assertGreater(motion.MAX_JITTER, 0.02)


class FallbackTest(unittest.TestCase):
    def test_marker_is_stable(self):
        # Another agent watches the run log for this exact line; do not reword it.
        source = (ROOT / "merged_look.py").read_text()
        self.assertIn(
            'CINEMATIC_FALLBACK_MARKER = "CINEMATIC: fell back to the current look for this video"',
            source,
        )

    def test_the_cinematic_path_is_off_unless_asked(self):
        source = (ROOT / "merged_look.py").read_text()
        self.assertIn('os.getenv("CINEMATIC_LOOK", "0")', source)


    def test_the_library_gives_every_beat_a_different_shot(self):
        """A beat set that repeats one shot is what made the first cut a slideshow."""
        import hashlib
        import sys
        import tempfile
        from pathlib import Path

        sys.path.insert(0, str(ROOT / "merged_look" / "cinematic"))
        import set as scene_set

        shots = scene_set.library_files()
        self.assertGreaterEqual(len(shots), 5, "the shot library is missing")
        with tempfile.TemporaryDirectory() as tmp:
            plates = scene_set.build_all(5, Path(tmp))
            self.assertEqual(len(plates), 5)
            seen = set()
            for path in plates:
                digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
                self.assertNotIn(digest, seen, "two beats share one shot")
                seen.add(digest)

    def test_the_opening_beat_holds_a_second_longer(self):
        """Owner's note, 2026-12-08: give the hook a second of room to land."""
        import sys

        sys.path.insert(0, str(ROOT / "merged_look" / "cinematic"))
        import build

        self.assertEqual(build.HOOK_HOLD, 1.0)
        source = (ROOT / "merged_look" / "cinematic" / "build.py").read_text()
        self.assertIn("tpad=start_duration=", source)
        self.assertIn("adelay={int(HOOK_HOLD * 1000)}:all=1", source)

if __name__ == "__main__":
    unittest.main()
