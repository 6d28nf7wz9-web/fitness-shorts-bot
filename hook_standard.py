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
noun phrases. The difference between them must be a difference in STATE: one
working and one broken, one full and one empty, one charged and one dead, one
clean and one clogged. A difference in colour or tint is not a contrast - two
phones that differ only as "blue" and "amber" are the same drawing twice, so
name the state instead (a screen that glows at night beside a screen that is
dark). If you cannot name two things that differ in state, the opening is wrong
- pick another fact.
The second scene is the pivot: one line that states the fitness point directly,
with no second metaphor and no explaining the comparison.
"""

SECOND_METAPHOR = re.compile(r"\b(like|as if|just as|similar to|kind of like)\b", re.I)

# Words that name a tint rather than a state. Two phrases that only differ by
# one of these describe the same object twice, which reads as one drawing.
TINT_WORDS = {
    "blue", "amber", "red", "green", "yellow", "white", "black", "orange",
    "purple", "pink", "grey", "gray", "brown", "silver", "golden", "gold",
    "bright", "dark", "dim", "warm", "cool", "light", "pale", "neon",
}


STOP_WORDS = {"a", "an", "the", "of", "with", "and", "in", "on", "its", "it", "one", "other"}


def _words(phrase):
    return {
        w for w in re.findall(r"[a-z']+", str(phrase).lower())
        if len(w) > 1 and w not in STOP_WORDS
    }


def tint_only(contrast):
    """True when the two phrases differ only by a colour word."""
    if not isinstance(contrast, (list, tuple)) or len(contrast) != 2:
        return False
    first, second = _words(contrast[0]), _words(contrast[1])
    if not first or not second or first == second:
        return False
    return (first - TINT_WORDS) == (second - TINT_WORDS)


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
    elif tint_only(contrast):
        problems.append(
            "hook_contrast differs only in colour; name a difference in state "
            "(working/broken, full/empty, charged/dead)"
        )
    if SECOND_METAPHOR.search(line):
        problems.append("opening carries a second metaphor; state the fact plainly")
    return problems


def check_script(script: dict) -> list[str]:
    scenes = script.get("scenes") or []
    if not scenes:
        return ["script has no scenes"]
    return check_hook(scenes[0])
