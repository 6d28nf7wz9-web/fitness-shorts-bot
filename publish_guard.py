"""Stop a scheduled upload before it starts when the current quota window is full.

Why this exists: on 2026-12-07 four manual re-uploads spent 6,400 of the 10,000
daily YouTube quota units (1,600 per upload). Two scheduled publishes fit after
that. A third would run out of quota part-way through the upload, after a full
render, so it is blocked here instead - before a YouTube client is created.

The window is YouTube's quota day, which resets at midnight Pacific. In December
that is 08:00 UTC, so a window is not the same thing as a calendar date: a run
that fires at 01:00 UTC still draws on the window that opened the previous
morning. Windows not listed below have no cap, so the normal publishing rate is
untouched everywhere else.
"""

import json
import os
from datetime import datetime, timedelta, timezone

PUBLISH_LOG = "output/publish_log.json"

WINDOW_HOURS = 24

# Window start (UTC, ISO) -> maximum scheduled uploads allowed inside it.
WINDOW_CAPS = {
    "2026-12-07T08:00:00+00:00": 2,
}


def parse_time(value):
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp


def active_cap(now):
    """Return (window_start, window_end, cap) for the capped window holding now."""
    for start_text, cap in WINDOW_CAPS.items():
        start = parse_time(start_text)
        if start is None:
            continue
        end = start + timedelta(hours=WINDOW_HOURS)
        if start <= now < end:
            return start, end, cap
    return None


def count_in_window(entries, start, end):
    count = 0
    for entry in entries:
        stamp = parse_time(entry.get("at"))
        if stamp is None:
            continue
        if start <= stamp < end:
            count += 1
    return count


def load_entries():
    try:
        with open(PUBLISH_LOG, encoding="utf-8") as f:
            entries = json.load(f)
        return entries if isinstance(entries, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main():
    now = datetime.now(timezone.utc)
    entries = load_entries()
    active = active_cap(now)

    if active is None:
        allowed = True
        reason = f"No publish cap for the window holding {now.isoformat(timespec='minutes')}."
    else:
        start, end, cap = active
        count = count_in_window(entries, start, end)
        if count < cap:
            allowed = True
            reason = (
                f"Upload allowed: {count} of {cap} scheduled uploads already published "
                f"in the quota window that opened {start.isoformat(timespec='minutes')}."
            )
        else:
            allowed = False
            reason = (
                f"DAILY UPLOAD CAP REACHED: {count} of {cap} scheduled uploads already published "
                f"in the quota window that opened {start.isoformat(timespec='minutes')}. "
                "Blocking the upload rather than failing part-way on YouTube quota."
            )

    print(reason)

    output_path = os.getenv("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"blocked={'false' if allowed else 'true'}\n")
            f.write(f"reason={reason}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
