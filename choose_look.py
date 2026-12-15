"""Decide which look this publish slot builds.

Owner's instruction, 2026-12-08, later the same night: work from the lib_a
drawing style, so lib_a is what every normal slot builds now. The cinematic
look keeps the one slot a day it already had as a controlled test.

Why: the paper look was switched off on 2026-12-07 at 09:54 EET and every slot
after that either built the cinematic look or fell back to a paper render of a
cinematic script. Retention went from 42% kept on the morning of 2026-12-06 to
13-20% kept across the whole 2026-12-07 batch, and views went from 940 to 29-84.

The cinematic slot is the 11:17 UTC slot (13:17 Cairo), the middle one, so the
two paper slots on the same day are the comparison.

    python choose_look.py >> "$GITHUB_ENV"

FORCE_LOOK=lib_a|paper|cinematic overrides the slot, for a manual preview dispatch.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from publish_due import latest_slot

CINEMATIC_SLOT_HOUR = 11  # UTC
LIBA = "lib_a"
PAPER = "paper"
CINEMATIC = "cinematic"
SHOWMAN = "showman"
FOOTAGE = "footage"


def look_for(now: datetime | None = None, forced: str = "") -> str:
    """The look this slot builds: an explicit override, else real footage.

    Owner's instruction, 2026-12-15: bring FitFuel back to the original format -
    real clips of people training and preparing food - because views fell after
    the drawn look took over. FOOTAGE is the base look again: assemble.py's
    stock-footage cut is what publishes, and the drawn rebuild is skipped.
    FORCE_LOOK still overrides it for manual previews of the other looks.
    """
    forced = (forced or "").strip().lower()
    if forced in {LIBA, PAPER, CINEMATIC, SHOWMAN, FOOTAGE}:
        return forced
    return FOOTAGE


def env_lines(look: str) -> list[str]:
    """The env this look needs.

    MERGED_LOOK stays on for every look: it is the assembly step that composes
    the video, and the cinematic and showman builds run inside it.
    """
    return [
        # The drawn rebuild only runs for the drawn looks. FOOTAGE publishes the
        # stock-footage assembly from assemble.py, which is the original format.
        "MERGED_LOOK=%s" % ("0" if look == FOOTAGE else "1"),
        # In the footage format a generic gym clip beats a drawing of one: the
        # owner asked for real clips of people training, so the category-only
        # fallback that protects the drawn looks from unrelated stock is allowed
        # here rather than dropping the scene to a stickman.
        "ALLOW_CATEGORY_ONLY_CLIPS=%s" % ("1" if look == FOOTAGE else "0"),
        # Anatomy loops are drawn plates. They are the right visual for the drawn
        # looks and the wrong one for the footage format, where the owner asked for
        # real clips: leaving them on put a drawn anatomy card in scene 1.
        "ANATOMY_ENABLED=%s" % ("0" if look == FOOTAGE else "1"),
        f"CINEMATIC_LOOK={'1' if look == CINEMATIC else '0'}",
        f"LOOK={look}",
    ]


def main() -> int:
    look = look_for(forced=os.getenv("FORCE_LOOK", ""))
    for line in env_lines(look):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
