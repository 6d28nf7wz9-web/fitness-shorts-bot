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


def look_for(now: datetime | None = None, forced: str = "") -> str:
    """The look this slot builds: an explicit override, else the slot's look."""
    forced = (forced or "").strip().lower()
    if forced in {LIBA, PAPER, CINEMATIC}:
        return forced
    slot = latest_slot(now or datetime.now(timezone.utc))
    if slot is not None and slot.hour == CINEMATIC_SLOT_HOUR:
        return CINEMATIC
    return LIBA


def env_lines(look: str) -> list[str]:
    """The env this look needs.

    MERGED_LOOK stays on for both looks: it is the assembly step that composes
    the paper look, and the cinematic build runs inside it.
    """
    return [
        "MERGED_LOOK=1",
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
