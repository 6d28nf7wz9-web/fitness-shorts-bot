"""Checks for the cinematic look that need no network and no renderer."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "merged_look" / "cinematic"))

import compose  # noqa: E402
import generate  # noqa: E402


class DriftTest(unittest.TestCase):
    def test_reference_matches_itself(self):
        self.assertTrue(generate.drift_report(generate.REFERENCE).ok)

    def test_a_frame_with_no_fruit_head_is_rejected(self):
        from PIL import Image

        tmp = Path("/tmp/cinematic-drift-flat.png")
        Image.new("RGB", (1080, 1920), (20, 22, 28)).save(tmp)
        report = generate.drift_report(tmp)
        self.assertFalse(report.ok)
        self.assertIn("orange", report.detail)


class FallbackMarkerTest(unittest.TestCase):
    def test_marker_is_stable(self):
        # Another agent watches the run log for this exact line; do not reword it.
        source = (Path(__file__).resolve().parent.parent / "merged_look.py").read_text()
        self.assertIn(
            'CINEMATIC_FALLBACK_MARKER = "CINEMATIC: fell back to the current look for this video"',
            source,
        )


class MotionTest(unittest.TestCase):
    def test_shift_recovers_a_known_offset(self):
        import numpy as np
        import motion

        base = np.zeros((128, 128), dtype=np.float32)
        base[40:60, 40:60] = 255.0
        moved = np.roll(base, 3, axis=1)
        dx, dy = motion._shift(base, moved)
        self.assertAlmostEqual(abs(dx), 3.0, delta=0.5)
        self.assertAlmostEqual(abs(dy), 0.0, delta=0.5)

    def test_limit_is_tighter_than_the_rejected_cut(self):
        import motion

        # the rejected cut measured 0.62 px, the approved one under 0.01
        self.assertLess(motion.MAX_JITTER, 0.3)
        self.assertGreater(motion.MAX_JITTER, 0.02)


class ComposeTest(unittest.TestCase):
    def test_headings_and_chunks(self):
        self.assertEqual(compose.heading_for({"visual_title": "Parked Engine"}), "Parked Engine")
        self.assertEqual(compose.heading_for({"narration": "a parked car engine cools"}), "A parked car")
        self.assertEqual(len(compose.chunks([{"w": str(i)} for i in range(7)])), 3)

    def test_figures_are_svg(self):
        for kind in compose.FIGURES:
            self.assertTrue(compose.figure(kind).startswith("<svg"))


if __name__ == "__main__":
    unittest.main()
