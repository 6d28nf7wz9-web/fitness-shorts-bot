"""Decide whether a scheduled publish is due right now.

GitHub's cron is best effort: it delays scheduled runs by hours and silently
drops some. The exact trigger is now an external scheduler calling the dispatch
API on the minute; this check is the fallback, run every fifteen minutes, so a
missed slot still publishes late instead of not at all.

A slot is due when its time has passed, no upload has happened since, and it is
not so late that publishing would collide with the next slot.

    python publish_due.py            # prints the decision, writes start=true/false
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

UPLOAD_LOG = "output/uploaded_videos.json"

# Publish slots in UTC: 05:17, 11:17 and 17:17, which is 07:17, 13:17 and 19:17
# in Cairo. The external trigger fires these on the minute; this is the net.
SLOT_HOURS = (5, 11, 17)
SLOT_MINUTE = 17

# How late a missed slot may still be published. Beyond this the next slot is
# close enough that publishing now would double up.
MAX_LATE_HOURS = 3.5

# Nothing publishes outside these UTC hours, which is 06:00 to 22:00 in Cairo.
# A slot missed so badly that its catch-up would land after this is dropped
# rather than published in the middle of the night.
WINDOW_START_HOUR = 4
WINDOW_END_HOUR = 20


def latest_upload():
    try:
        with open(UPLOAD_LOG, encoding="utf-8") as f:
            records = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    stamps = []
    for record in records if isinstance(records, list) else []:
        if record.get("status") != "uploaded":
            continue
        try:
            stamps.append(datetime.fromisoformat(str(record["uploaded_at"])))
        except (KeyError, ValueError):
            continue
    if not stamps:
        return None
    newest = max(stamps)
    return newest if newest.tzinfo else newest.replace(tzinfo=timezone.utc)


def latest_slot(now):
    """The most recent slot at or before now, looking back two days."""
    candidates = []
    for days in (0, 1, 2):
        day = (now - timedelta(days=days)).date()
        for hour in SLOT_HOURS:
            slot = datetime(day.year, day.month, day.day, hour, SLOT_MINUTE, tzinfo=timezone.utc)
            if slot <= now:
                candidates.append(slot)
    return max(candidates) if candidates else None


def decide(now=None):
    now = now or datetime.now(timezone.utc)
    slot = latest_slot(now)
    if slot is None:
        return False, "no slot found"
    if not WINDOW_START_HOUR <= now.hour < WINDOW_END_HOUR:
        return False, (
            f"slot {slot.isoformat(timespec='minutes')} is due, but it is "
            f"{now:%H:%M} UTC, outside the {WINDOW_START_HOUR:02d}:00-{WINDOW_END_HOUR:02d}:00 UTC window"
        )
    late = (now - slot).total_seconds() / 3600
    if late > MAX_LATE_HOURS:
        return False, (
            f"slot {slot.isoformat(timespec='minutes')} is {late:.1f}h old, "
            f"past the {MAX_LATE_HOURS}h catch-up limit"
        )
    last = latest_upload()
    if last is not None and last >= slot:
        return False, (
            f"slot {slot.isoformat(timespec='minutes')} already published "
            f"({last.isoformat(timespec='minutes')})"
        )
    return True, (
        f"slot {slot.isoformat(timespec='minutes')} is due "
        f"({late:.1f}h late, last upload {last.isoformat(timespec='minutes') if last else 'none'})"
    )


def main():
    due, reason = decide()
    print(("DUE: " if due else "NOT DUE: ") + reason)
    output_path = os.getenv("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"start={'true' if due else 'false'}\n")
            f.write(f"reason={reason}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
