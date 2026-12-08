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


def load(path: str | Path | None = None) -> list[dict]:
    """Every drawing in the library, in id order."""
    data = json.loads(Path(path or INDEX).read_text(encoding="utf-8"))
    return data["drawings"]


def _tokens(text) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", str(text or "").lower()) if len(w) > 2}


def _score(drawing: dict, tokens: set[str]) -> int:
    """How many of the scene's words the drawing is about.

    Loose on purpose: "sleep" has to reach the drawing tagged "asleep", and
    "squat" has to reach "squatting", or half the library never matches.
    """
    tags = drawing.get("tags") or ()
    hits = 0
    for token in tokens:
        if any(token in tag or tag in token for tag in tags):
            hits += 1
    return hits


def scene_text(scene: dict) -> str:
    """The words a scene is about: its heading, its subtitle and what is said."""
    return " ".join(str(scene.get(key, "")) for key in ("visual_title", "visual_subtitle", "narration"))


def plan(scenes: list[dict], seed: str = "", library: list[dict] | None = None,
         root: str | Path | None = None) -> list[dict]:
    """One drawing per scene, never the same drawing twice in one video.

    A drawing whose words fit the scene is preferred; when nothing fits, the
    pick walks the library from a point set by the seed, so the same script
    keeps its drawings and two videos do not open on the same one.
    """
    drawings = library if library is not None else load()
    if not drawings:
        return []
    base = Path(root) / "drawings" if root else LIBRARY
    offset = sum(ord(ch) for ch in str(seed)) % len(drawings)
    used: set[str] = set()
    picks: list[dict] = []
    for scene in scenes:
        tokens = _tokens(scene_text(scene))
        order = sorted(
            range(len(drawings)),
            key=lambda j: (-_score(drawings[j], tokens), (j - offset) % len(drawings)),
        )
        chosen = None
        for j in order:
            if drawings[j]["id"] not in used:
                chosen = drawings[j]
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
