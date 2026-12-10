"""Guards that stop a repeat or a failed look from being published.

Kept apart from upload.py so the checks can be tested without the YouTube SDK.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from datetime import datetime, timedelta, timezone

LOOK_STATUS = "output/look_status.json"
# Owner's rule, 2026-12-10: he sees the frames of a new look before anything in it
# publishes. This file is added only after he clears them.
SHOWMAN_CLEARANCE = "showman_cleared.json"
UPLOAD_LOG = "output/uploaded_videos.json"
DUPLICATE_WINDOW_HOURS = 36


def normalise_title(text):
    """Letters and digits only, so punctuation cannot hide a repeat."""
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def recent_channel_uploads(youtube, hours=DUPLICATE_WINDOW_HOURS):
    """(video_id, title) for this channel's own uploads inside the window."""
    response = (
        youtube.search()
        .list(part="snippet", forMine=True, type="video", order="date", maxResults=25)
        .execute()
    )
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    found = []
    for item in response.get("items", []):
        snippet = item.get("snippet") or {}
        published = str(snippet.get("publishedAt") or "")
        try:
            when = datetime.fromisoformat(published.replace("Z", "+00:00"))
        except ValueError:
            continue
        if when >= cutoff:
            found.append((str((item.get("id") or {}).get("videoId") or ""), snippet.get("title", "")))
    return found


def duplicate_upload(youtube, title, hours=DUPLICATE_WINDOW_HOURS):
    """The id of a recent upload with this title, or None.

    On 2026-12-07 the same three topics went up twice in one day: the run that
    uploaded them died before it saved its history record, so the next run could
    not see them locally. The channel itself is the source of truth.
    """
    wanted = normalise_title(title)
    if not wanted:
        return None
    try:
        recent = recent_channel_uploads(youtube, hours)
    except Exception as error:  # the SDK raises its own HttpError type
        print(f"Duplicate check skipped, channel list failed: {error}")
        return None
    for video_id, recent_title in recent:
        if normalise_title(recent_title) == wanted:
            return video_id
    return None


def record_hash(script, cleared_path=None):
    """(hash to record, hash of the script as built, whether the two disagree).

    The queue step writes the cleared script and records its hash. Uploading
    used to hash output/script.json as it stood at upload time, and on
    2026-12-10 two uploads recorded a hash no approval ever had (8408c9b766ba8922
    for the coffee episode, 4ede19b7e6e3bf5b for "Why Twice a Week Beats Once",
    whose cleared hash was 0590e13e26badb91). Every published approval then
    still looked waiting, so the next slot rebuilt the same episode.
    """
    from review_gate import read_cleared_hash, script_hash

    built = script_hash(script)
    cleared = read_cleared_hash(cleared_path)
    if cleared and cleared != built:
        return cleared, built, True
    return (cleared or built), built, False


def look_fallback_reason(path=LOOK_STATUS):
    """Why this video must not be published, when the look fell back."""
    try:
        with open(path, encoding="utf-8") as f:
            status = json.load(f)
    except (OSError, ValueError):
        return ""
    if status.get("fallback"):
        return (
            f"the {status.get('requested')} look was requested and did not build "
            f"(applied: {status.get('applied') or 'nothing'})"
        )
    return ""


def look_clearance_reason(path=LOOK_STATUS, clearance=SHOWMAN_CLEARANCE):
    """Why a showman video must not publish yet: the owner has not cleared the frames."""
    try:
        with open(path, encoding="utf-8") as f:
            status = json.load(f)
    except (OSError, ValueError):
        return ""
    if status.get("applied") != "showman":
        return ""
    if Path(clearance).exists():
        return ""
    return (
        "the showman look has not been cleared by the owner yet, so this video "
        "stays staged instead of publishing"
    )


def publish_ref_refusal(ref):
    """Why this run must not upload, or "" when it may.

    On 2026-12-07 four workflow_dispatch runs on the feature branch
    feat/stickman-static uploaded to the live channel. Each one saved its upload
    record on the branch it ran from, so main's upload log never held those
    videos, publish_due.py kept reading the slots as unpublished, and the same
    four titles went out twice inside three hours. Publishing is main's job.
    """
    ref = str(ref or "").strip()
    if not ref or ref == "refs/heads/main":
        return ""
    return (
        "REFUSING TO UPLOAD: this run is on %s, not main. Uploads run only from main, "
        "because a run on a branch saves its upload record on that branch and the "
        "publish gate on main cannot see it." % ref
    )


def already_published(script, path=UPLOAD_LOG, digest=""):
    """The video id of an earlier upload of this exact script, or None.

    A cleared episode publishes once. Re-running a dispatch with a pinned
    script_json must not put the same episode on the channel again.

    `digest` is the cleared hash when the build knows it, so the check compares
    the episode a person cleared rather than the file as it was built.
    """
    from review_gate import script_hash

    wanted = digest or script_hash(script)
    try:
        with open(path, encoding="utf-8") as f:
            records = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    for record in records if isinstance(records, list) else []:
        if not isinstance(record, dict):
            continue
        if record.get("status") not in (None, "uploaded"):
            continue
        if record.get("script_hash") == wanted:
            return record.get("video_id") or "an earlier upload"
    return None
