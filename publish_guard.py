"""Stop a scheduled upload before it starts when the day's upload bucket is full.

Why this exists: an upload that runs out of quota fails after the whole render
has already been paid for, so it is blocked here instead - before a YouTube
client is created.

What it protects: videos.insert has its own dedicated quota bucket, separate
from the 10,000 units shared by every other endpoint. A call costs 1 unit and
the default project limit is 100 uploads per day and 100 per minute.
https://developers.google.com/youtube/v3/determine_quota_cost
https://developers.google.com/youtube/v3/docs/videos/insert

The bucket resets at midnight Pacific time, which is 08:00 UTC in December
(PST) and 07:00 UTC in summer (PDT), so a quota day is not a calendar date: a
run at 05:17 UTC on the 8th still draws on the bucket that opened at 08:00 UTC
on the 7th. The three daily Shorts slots (05:17, 11:17 and 17:17 UTC) can
therefore land three uploads in one bucket, which is far inside the limit.

History: until 2026-12-08 this file hard-coded a cap of 2 for the single window
that opened 2026-12-07T08:00Z, on the older assumption that an upload cost
1,600 of the 10,000 shared units. That assumption no longer matches the API, and
a hard-coded window stops guarding anything once it has passed. The guard is now
a live count of the uploads in the bucket that holds now, so it keeps working
without anyone remembering to edit it.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

UPLOAD_LOG = "output/uploaded_videos.json"
PUBLISH_LOG = "output/publish_log.json"

# videos.insert bucket: 1 unit per call, 100 uploads per day per project by
# default. Only uploads count against it; every other API call draws on the
# separate 10,000-unit pool.
UPLOADS_PER_QUOTA_DAY = 100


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


def quota_day(now):
    """Return (start, end) in UTC of the YouTube quota day that holds `now`."""
    try:
        from zoneinfo import ZoneInfo

        local = now.astimezone(ZoneInfo("America/Los_Angeles"))
        start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    except Exception:
        # No tz database: fall back to PST. A wrong hour only moves the boundary
        # by one, and YouTube still enforces the real bucket on its side.
        start = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if now < start:
            start -= timedelta(days=1)
    return start, start + timedelta(days=1)


def load_entries(path):
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
        return entries if isinstance(entries, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def upload_times():
    """Every recorded upload, deduplicated across the two logs.

    uploaded_videos.json holds every upload the pipeline has made;
    publish_log.json holds the same uploads again since it was added, so the two
    are merged by video id instead of being counted twice.
    """
    times = {}
    for path, key in ((UPLOAD_LOG, "uploaded_at"), (PUBLISH_LOG, "at")):
        for entry in load_entries(path):
            if not isinstance(entry, dict):
                continue
            if entry.get("status") not in (None, "uploaded"):
                continue
            stamp = parse_time(entry.get(key))
            if stamp is None:
                continue
            ident = entry.get("video_id") or f"{path}:{stamp.isoformat()}"
            times.setdefault(ident, stamp)
    return sorted(times.values())


def count_in_window(times, start, end):
    return sum(1 for stamp in times if start <= stamp < end)


def decide(now, times):
    """Return (allowed, reason) for an upload starting at `now`."""
    start, end = quota_day(now)
    count = count_in_window(times, start, end)
    remaining = UPLOADS_PER_QUOTA_DAY - count
    opened = start.isoformat(timespec="minutes")
    if remaining > 0:
        return True, (
            f"Upload allowed: {count} of {UPLOADS_PER_QUOTA_DAY} uploads already used in the "
            f"quota day that opened {opened} ({remaining} left)."
        )
    return False, (
        f"DAILY UPLOAD BUCKET FULL: {count} of {UPLOADS_PER_QUOTA_DAY} uploads already used in "
        f"the quota day that opened {opened}. Blocking the upload rather than failing part-way "
        "on YouTube quota."
    )


def main():
    now = datetime.now(timezone.utc)
    allowed, reason = decide(now, upload_times())

    # The review gate. A script that nobody has read does not go out, whatever
    # the quota says: this is the owner's rule of 2026-12-09.
    try:
        from review_gate import hash_of_file, is_approved
        import json as _json
        from pathlib import Path as _Path

        script_path = _Path("output/script.json")
        script = _json.loads(script_path.read_text(encoding="utf-8"))
        if not is_approved(script):
            allowed = False
            reason = (
                "REVIEW GATE: script %s \"%s\" has not been cleared for publishing. "
                "Nothing uploads until the episode is read and approved in review/approved/."
                % (hash_of_file(script_path), script.get("title", ""))
            )
        else:
            # A cleared episode still publishes once. Re-running a dispatch with a
            # pinned script_json must not put the same episode out twice.
            from quality_check import evidence_problems

            evidence = evidence_problems(script) if script.get("claims") else []
            if evidence:
                allowed = False
                reason = "EVIDENCE GATE: " + evidence[0]
            if script.get("sides"):
                from quality_check import comparison_problems

                sides_problem = comparison_problems(script)
                if sides_problem:
                    allowed = False
                    reason = "COMPARISON GATE: " + sides_problem[0]
            from upload_guards import already_published

            repeat = already_published(script)
            if repeat:
                allowed = False
                reason = (
                    "ALREADY PUBLISHED: script %s is on the channel as %s. "
                    "The same episode never publishes twice." % (hash_of_file(script_path), repeat)
                )
    except Exception as err:
        allowed = False
        reason = "REVIEW GATE: could not check the review state (%s). Not uploading." % err

    print(reason)

    output_path = os.getenv("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as f:
            f.write(f"blocked={'false' if allowed else 'true'}\n")
            f.write(f"reason={reason}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
