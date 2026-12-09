"""The lib_a drawing library: 100 hand-drawn stickman scenes.

The owner picked this style on 2026-12-08. Replying to the Dec 4 lib_a sheet he
wrote "ابني مكتبة ١٠٠ صورة من الشكل دة", so the look that ships is a plain stick
figure with props, a white face with two dot eyes, one uniform black line and a
single red accent.

Every drawing is a white-background PNG in drawings/, listed in
drawings/index.json with the words it was drawn from. A video shows one drawing
per scene and never repeats a drawing inside the same video.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIBRARY = HERE / "drawings"
INDEX = LIBRARY / "index.json"


BLOCKS_INDEX = LIBRARY / "blocks.json"


def _blocks() -> list[dict]:
    """The code-drawn diagram blocks, rendered into the same ink-on-paper look.

    Kept in their own index so the hand-drawn set stays exactly as the owner
    approved it, and a broken block render can never take the drawings with it.
    """
    if not BLOCKS_INDEX.exists():
        return []
    try:
        return json.loads(BLOCKS_INDEX.read_text(encoding="utf-8")).get("drawings", [])
    except (OSError, ValueError):
        return []


def load(path: str | Path | None = None) -> list[dict]:
    """Every drawing in the library: the hand-drawn set first, then the blocks."""
    data = json.loads(Path(path or INDEX).read_text(encoding="utf-8"))
    items = list(data["drawings"])
    if path is None:
        items.extend(_blocks())
    return items


# When nothing in the library fits the scene, show a drawing that is true of any
# fitness video instead of whatever the rotation happens to land on.
NEUTRAL = ("lib100_095", "lib100_097", "lib100_099", "lib100_096", "lib100_092")


def _tokens(text) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", str(text or "").lower()) if len(w) > 2}


def _score(drawing: dict, wanted: set[str], weights: dict[str, float]) -> float:
    """How much of the scene the drawing is about, rare words counting for more."""
    tags = set(drawing.get("tags") or ())
    return sum(weights.get(tag, 1.0) for tag in tags & wanted)


def gate_ok(drawing: dict, tokens: set[str]) -> bool:
    """A block that carries its own claim needs the scene to be about that claim."""
    gate = set(drawing.get("gate") or ())
    return not gate or bool(gate & tokens)


def scene_text(scene: dict) -> str:
    """The words a scene is about: its heading, its subtitle and what is said."""
    # visual_instruction is the generator's own description of the picture it
    # wants ("stickman asleep in bed"), so it is the best signal in the script.
    return " ".join(str(scene.get(key, "")) for key in (
        "visual_instruction", "visual_title", "visual_subtitle", "narration"))


def mixed_plan(scenes: list[dict], seed: str = "", root: str | Path | None = None) -> list[dict]:
    """The daily video's drawings: the hand-drawn set and the blocks, alternating.

    The owner's standing standard is the stickman, so a video keeps it and gains
    the code-drawn diagrams; both pools are planned separately, so neither
    repeats inside one video.
    """
    everything = load()
    hand = [d for d in everything if not str(d["id"]).startswith("blk_")]
    drawn_blocks = _blocks()
    if hand and drawn_blocks:
        mixed: list = [None] * len(scenes)
        mixed[0::2] = plan(scenes[0::2], seed=seed, library=hand, root=root)
        mixed[1::2] = plan(scenes[1::2], seed=seed, library=drawn_blocks, root=root)
        if all(mixed) and len({m["id"] for m in mixed}) == len(mixed):
            return _apply_pins(scenes, mixed)
    return _apply_pins(scenes, plan(scenes, seed=seed, root=root))


def _apply_pins(scenes: list[dict], picks: list[dict]) -> list[dict]:
    """A scene may name the drawing it wants, for a reviewed episode that was
    rewritten to fit a drawing the library already has."""
    by_id = {d["id"]: d for d in load()}
    for scene, pick in zip(scenes, picks):
        pinned = scene.get("drawing") or (scene.get("cartoon") or {}).get("drawing")
        if pinned and pinned in by_id:
            record = by_id[pinned]
            pick["id"] = record["id"]
            pick["path"] = str(LIBRARY / record["file"])
            pick["text"] = record.get("text", "")
    return picks


def plan(scenes: list[dict], seed: str = "", library: list[dict] | None = None,
         root: str | Path | None = None) -> list[dict]:
    """One drawing per scene, never the same drawing twice in one video.

    A drawing whose words fit the scene is preferred, with rare words weighing
    more than common ones so "sleep" beats "the". When nothing fits, the pick
    walks a small neutral set from a point set by the seed, so the same script
    keeps its drawings and two videos do not open on the same one.
    """
    drawings = library if library is not None else load()
    if not drawings:
        return []
    base = Path(root) / "drawings" if root else LIBRARY
    offset = sum(ord(ch) for ch in str(seed)) % len(drawings)
    seen: dict[str, int] = {}
    for drawing in drawings:
        for tag in set(drawing.get("tags") or ()):
            seen[tag] = seen.get(tag, 0) + 1
    weights = {tag: 1.0 + 2.0 * (len(drawings) - count) / len(drawings) for tag, count in seen.items()}
    used: set[str] = set()
    picks: list[dict] = []
    for index, scene in enumerate(scenes):
        tokens = _tokens(scene_text(scene))
        wanted = tokens
        order = {d["id"]: i for i, d in enumerate(drawings)}
        pool = [d for d in drawings if gate_ok(d, tokens)]
        if not pool:
            pool = drawings
        scored = sorted(
            (d for d in pool if d["id"] not in used),
            key=lambda d: (-_score(d, wanted, weights), (order[d["id"]] - offset) % len(drawings)),
        )
        chosen = scored[0] if scored and _score(scored[0], wanted, weights) >= 3.0 else None
        if chosen is None:
            for step in range(len(NEUTRAL) + len(pool)):
                if step < len(NEUTRAL):
                    candidate_id = NEUTRAL[(offset + index + step) % len(NEUTRAL)]
                else:
                    candidate_id = pool[(offset + index + step) % len(pool)]["id"]
                if candidate_id in used:
                    continue
                match = next((d for d in pool if d["id"] == candidate_id), None)
                if match is not None:
                    chosen = match
                    break
        if chosen is None:
            break
        used.add(chosen["id"])
        picks.append({
            "id": chosen["id"],
            "path": str(base / chosen["file"]),
            "text": chosen.get("text", ""),
        })
    return picks
