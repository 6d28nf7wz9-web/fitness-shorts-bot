"""The lib_a drawing library the owner picked on 2026-12-08."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "merged_look"))

import drawings  # noqa: E402


def test_library_has_the_hand_drawn_set_plus_the_blocks():
    items = drawings.load()
    hand = drawings.load(drawings.INDEX)
    blocks = drawings._blocks()
    assert len(hand) == 100
    assert len(items) == len(hand) + len(blocks)
    assert len({d["id"] for d in items}) == len(items)
    assert len({d["file"] for d in items}) == len(items)
    for item in items:
        assert (ROOT / "merged_look" / "drawings" / item["file"]).exists(), item["file"]


def test_plan_gives_one_distinct_drawing_per_scene():
    scenes = [{"visual_title": "Sleep", "visual_subtitle": "muscle",
               "narration": "sleep is when muscle is repaired"} for _ in range(5)]
    picks = drawings.plan(scenes, seed="sleep and muscle recovery")
    assert len(picks) == 5
    assert len({p["id"] for p in picks}) == 5
    for pick in picks:
        assert Path(pick["path"]).exists()


def test_plan_is_stable_for_the_same_script():
    scenes = [{"visual_title": "Protein", "narration": "protein at breakfast"} for _ in range(4)]
    first = [p["id"] for p in drawings.plan(scenes, seed="protein")]
    second = [p["id"] for p in drawings.plan(scenes, seed="protein")]
    assert first == second


def test_plan_prefers_a_drawing_that_fits_the_scene():
    scenes = [{"visual_title": "Sleep debt", "visual_subtitle": "8 hours",
               "narration": "sleep"}]
    pick = drawings.plan(scenes, seed="anything")[0]
    assert "sleep" in pick["text"].lower()


def test_plan_never_repeats_inside_one_video():
    scenes = [{"visual_title": "Step %d" % i, "narration": "walking step by step"} for i in range(12)]
    picks = drawings.plan(scenes, seed="long")
    assert len(picks) == len(scenes)
    assert len({p["id"] for p in picks}) == len(scenes)


def test_plan_stops_rather_than_repeating_when_the_pool_runs_out():
    scenes = [{"visual_title": "Step %d" % i, "narration": "walking step by step"} for i in range(200)]
    picks = drawings.plan(scenes, seed="long")
    assert len({p["id"] for p in picks}) == len(picks)
    assert len(picks) <= len(drawings.load())
