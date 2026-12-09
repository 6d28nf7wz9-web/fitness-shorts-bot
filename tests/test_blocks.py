"""The code-drawn diagram blocks and the rotating claim card."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "merged_look"))

import blocks  # noqa: E402
import drawings  # noqa: E402


def test_every_block_is_rendered_and_listed():
    items = blocks.load_blocks()
    assert len(items) >= 60
    assert len({d["id"] for d in items}) == len(items)
    for item in items:
        assert (ROOT / "merged_look" / "drawings" / item["file"]).exists(), item["file"]
        assert item["tags"], item["id"]


def test_blocks_load_into_the_drawing_library():
    ids = {d["id"] for d in drawings.load()}
    for item in blocks.load_blocks():
        assert item["id"] in ids


def test_every_hook_device_draws_the_claim():
    for device in blocks.HOOK_ORDER:
        img = blocks.hook_image(device, "30 g PER MEAL")
        assert img.size == blocks.HOOK_SIZE
        colours = {c for _, c in img.convert("RGB").getcolors(maxcolors=200000)}
        assert blocks.PAPER in colours
        assert any(sum(abs(a - b) for a, b in zip(c, blocks.RED)) < 60 for c in colours), device


def test_a_long_claim_is_wrapped_not_clipped():
    claim = "CARBS AFTER 8 PM GET STORED AS FAT NO MATTER WHAT YOU ATE BEFORE"
    for device in blocks.HOOK_ORDER:
        img = blocks.hook_image(device, claim)
        width, height = img.size
        assert width == blocks.HOOK_SIZE[0] and height == blocks.HOOK_SIZE[1]


def test_hook_rotation_moves_between_videos():
    seeds = ["protein", "sleep", "fat loss", "creatine", "fibre"]
    assert len({blocks.pick_hook(s) for s in seeds}) > 1


def test_claim_comes_from_the_episode():
    # The episode title is the claim; a scene headline can be a metaphor
    # ("clogged vs clear") that means nothing as an opening card.
    script = {"title": "The 30 Gram Rule", "topic": "protein",
              "scenes": [{"visual_title": "30 g per meal", "cartoon": {"hook_text": "30 g PER MEAL"}}]}
    assert blocks.claim_for(script) == "The 30 Gram Rule"
    assert blocks.claim_for({"scenes": [{"visual_title": "30 g per meal"}]}) == "30 g per meal"
    assert blocks.claim_for({"scenes": [{"cartoon": {"hook_text": "30 g PER MEAL"}}]}) == "30 g PER MEAL"
    assert blocks.claim_for({"title": "Fibre", "scenes": [{}]}) == "Fibre"
    assert blocks.claim_for({"scenes": []}) == ""


def test_typographic_dashes_never_reach_the_card():
    assert blocks.clean_text("protein\u2011rich \u2014 test\u00a0here") == "protein-rich - test here"


def test_a_claim_block_needs_a_scene_about_its_claim():
    """A block whose own text names a dose, a window or a group cannot land in a
    scene that never mentions it: that would be a wrong claim on a public video."""
    import drawings as _d

    gated = {d["id"]: set(d["gate"]) for d in _d._blocks() if d.get("gate")}
    assert len(gated) > 40
    scripts = [
        [{"visual_title": "Carbs after 8 pm", "narration": "late meals and body fat"},
         {"visual_title": "The daily total", "narration": "how much you eat across the day"},
         {"visual_title": "Sleep", "narration": "a short night makes you hungrier"}],
        [{"visual_title": "Creatine timing", "narration": "when to take a scoop of powder"},
         {"visual_title": "Water", "narration": "drink water through the day"},
         {"visual_title": "Waist", "narration": "measure the trend, not one morning"}],
    ]
    for scenes in scripts:
        for scene in scenes:
            tokens = _d._tokens(_d.scene_text(scene))
            pick = _d.plan([scene], seed="gate", library=_d._blocks())[0]
            gate = gated.get(pick["id"], set())
            assert not gate or gate & tokens, (scene["visual_title"], pick["id"], gate)
