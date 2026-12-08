"""Guards that stop a repeat or a failed look from being published.

Kept apart from upload.py so the checks can be tested without the YouTube SDK.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

LOOK_STATUS = "output/look_status.json"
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
