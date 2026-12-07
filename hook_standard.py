"""The approved hook standard: prompt text plus a structural check.

See docs/hook-standard.md for the reasoning and the two samples that settled it.
The check is structural only; it cannot judge whether a drawing reads.
"""
from __future__ import annotations

import re

MAX_WORDS = 12

HOOK_RULE = """\
OPENING HOOK - MANDATORY SHAPE
The first scene opens on a plain fact from ordinary life: a car, a kitchen, a
room, a household object. It must not mention training, food, muscle, sleep,
hormones or anything else from the topic.
The scene's visual_instruction must describe TWO things side by side: one that
worked and one that did not, so the contrast is visible in the drawing itself.
Put those two things in the scene's "hook_contrast" field as exactly two short
noun phrases. If you cannot name two, the opening is wrong - pick another fact.
The second scene is the pivot: one line that states the fitness point directly,
with no second metaphor and no explaining the comparison.
"""

SECOND_METAPHOR = re.compile(r"\b(like|as if|just as|similar to|kind of like)\b", re.I)


def check_hook(scene: dict) -> list[str]:
    """Return a list of problems; empty means the scene passes the shape."""
    problems: list[str] = []
    line = str(scene.get("narration", "")).strip()
    words = line.split()
    if not 4 <= len(words) <= MAX_WORDS:
        problems.append(f"opening has {len(words)} words; expected 4-{MAX_WORDS}")
    if len(re.findall(r"[.!?]", line)) > 1:
        problems.append("opening must be one line")
    contrast = scene.get("hook_contrast") or []
    if not isinstance(contrast, (list, tuple)) or len(contrast) != 2:
        problems.append("hook_contrast must name exactly two things side by side")
    elif any(not str(item).strip() for item in contrast):
        problems.append("hook_contrast entries must not be empty")
    if SECOND_METAPHOR.search(line):
        problems.append("opening carries a second metaphor; state the fact plainly")
    return problems


def check_script(script: dict) -> list[str]:
    scenes = script.get("scenes") or []
    if not scenes:
        return ["script has no scenes"]
    return check_hook(scenes[0])
