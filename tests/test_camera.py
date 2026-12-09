"""The camera layer: pushes, pans and the anatomy zoom-through."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "merged_look"))

import camera  # noqa: E402

D = ROOT / "merged_look" / "drawings"
SIZE = (300, 206)


def _plan():
    return [
        {"scene": "pushup", "start": 0.0, "end": 4.0, "drawing": str(D / "blk_muscle.png"), "drawing_id": "blk_muscle"},
        {"scene": "pushup", "start": 4.0, "end": 8.0, "drawing": str(D / "blk_fascicle.png"), "drawing_id": "blk_fascicle"},
        {"scene": "pushup", "start": 8.0, "end": 12.0, "drawing": str(D / "blk_fiber.png"), "drawing_id": "blk_fiber"},
        {"scene": "pushup", "start": 12.0, "end": 15.0, "drawing": str(D / "lib100_006.png"), "drawing_id": "lib100_006"},
    ]


def _loader(path, width, height):
    from PIL import Image

    return Image.open(path).convert("RGB").resize((width, height))


def test_a_frame_is_drawn_at_every_moment():
    plan = _plan()
    for t in (0.0, 1.9, 4.0, 4.2, 7.9, 11.9, 12.1, 14.9):
        frame = camera.frame(t, plan, _loader, SIZE)
        assert frame is not None and frame.size == SIZE


def test_the_chain_is_detected_and_an_ordinary_cut_is_not():
    plan = _plan()
    assert camera._chained(plan[0], plan[1]) is True
    assert camera._chained(plan[1], plan[2]) is True
    assert camera._chained(plan[2], plan[3]) is False
    assert camera._chained(plan[1], plan[0]) is False


def test_the_zoom_through_moves_the_picture():
    plan = _plan()
    still = camera.frame(3.9, plan, _loader, SIZE)
    moving = camera.frame(4.2, plan, _loader, SIZE)
    assert list(still.getdata()) != list(moving.getdata())


def test_a_slow_push_changes_the_frame_across_one_scene():
    plan = _plan()
    start = camera.frame(0.05, plan, _loader, SIZE)
    end = camera.frame(3.95, plan, _loader, SIZE)
    assert list(start.getdata()) != list(end.getdata())


def test_the_log_line_counts_the_moves():
    line = camera.describe(_plan())
    assert line.startswith("CAMERA:")
    assert "2 zoom-through" in line
