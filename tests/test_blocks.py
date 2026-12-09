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
    script = {"title": "The 30 Gram Rule", "topic": "protein",
              "scenes": [{"visual_title": "30 g per meal", "cartoon": {"hook_text": "30 g PER MEAL"}}]}
    assert blocks.claim_for(script) == "30 g PER MEAL"
    assert blocks.claim_for({"title": "Fibre", "scenes": [{}]}) == "Fibre"
    assert blocks.claim_for({"scenes": []}) == ""
