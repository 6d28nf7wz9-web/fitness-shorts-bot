"""The paper look needs a deep, varied pose library, and no repeats per Short."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "merged_look"))

import body  # noqa: E402


def stride_order(seed: str, length: int):
    """The order compose_short walks the library in, for one topic."""
    h = sum((i + 1) * ord(ch) for i, ch in enumerate(seed))
    offset = h % length
    step = 1 + (h // 7) % (length - 1)
    while math.gcd(step, length) != 1:
        step += 1
    return [offset + i * step for i in range(length)], step


class PoseLibraryTest(unittest.TestCase):
    def test_library_is_deep_and_unique(self):
        rotation = list(body.POSE_ROTATION)
        self.assertGreaterEqual(len(rotation), 20, rotation)
        self.assertEqual(len(set(rotation)), len(rotation), rotation)
        self.assertNotIn("idle", rotation)
        for name in rotation:
            self.assertIn(name, body.POSE_BUILDERS)

    def test_no_pose_repeats_inside_one_short(self):
        rotation = list(body.POSE_ROTATION)
        for seed in ("appetite", "belly fat", "why you are hungry on a diet", "protein timing"):
            order, step = stride_order(seed, len(rotation))
            self.assertEqual(math.gcd(step, len(rotation)), 1)
            picks = [rotation[i % len(rotation)] for i in order[:12]]
            self.assertEqual(len(set(picks)), 12, (seed, picks))

    def test_two_topics_get_different_figures(self):
        rotation = list(body.POSE_ROTATION)
        a = [rotation[i % len(rotation)] for i in stride_order("appetite", len(rotation))[0][:6]]
        b = [rotation[i % len(rotation)] for i in stride_order("protein timing", len(rotation))[0][:6]]
        self.assertNotEqual(a, b)

    def test_every_pose_draws_a_figure_inside_the_frame(self):
        box = body.box_for(900, 620, 1.0)
        width, height = int(box[2] - box[0]), int(box[3] - box[1])
        for name in body.POSE_ROTATION:
            self.assertIsNotNone(body.pose_at_phase(name, body.STATIC_PHASE))
            frame = body.body_frame(0.0, 2.0, 1, scene=name, box=box, phase=body.STATIC_PHASE)
            self.assertEqual(frame.size, (width, height))
            grey = frame.convert("L")
            ink = sum(1 for value in grey.getdata() if value < 60)
            self.assertGreater(ink, 4000, (name, ink))
            left, top, right, bottom = grey.point(lambda v: 255 if v < 60 else 0).getbbox()
            self.assertGreater(left, 4, name)
            self.assertLess(right, width - 4, name)
            self.assertGreater(top, 4, name)
            self.assertLess(bottom, height - 4, name)


if __name__ == "__main__":
    unittest.main()
