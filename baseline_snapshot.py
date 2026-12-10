"""Freeze the numbers the showman week will be judged against.

Owner's instruction, 2026-12-10: the showman look is locked for one week and
judged on kept-watching and views against the week before it. This writes that
baseline: every Short published in the seven days before the first showman
publish, with its views and its views-weighted percentage viewed, per slot.

    python baseline_snapshot.py            # needs the YouTube Analytics env vars
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "output" / "uploaded_videos.json"
OUT = ROOT / "output" / "baseline_showman.json"
CAIRO = timezone(timedelta(hours=2))
SLOTS = ("07:17", "13:17", "19:17")
SLOT_TOLERANCE_MINUTES = 90


def analytics():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/yt-analytics.readonly"],
    )
    creds.refresh(Request())
    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def slot_of(uploaded_at: str) -> str:
    """Which of the three current slots a publish belongs to.

    The schedule moved during the baseline week (an older rotation ran at other
    times), so a publish is assigned to the nearest current slot when it lands
    within the tolerance, and reported as off-schedule otherwise instead of being
    forced into a slot it does not belong to.
    """
    try:
        when = datetime.fromisoformat(uploaded_at.replace("Z", "+00:00")).astimezone(CAIRO)
    except ValueError:
        return "unknown"
    best, best_gap = "off-schedule", None
    for label in SLOTS:
        hour, minute = (int(part) for part in label.split(":"))
        target = when.replace(hour=hour, minute=minute, second=0, microsecond=0)
        gap = abs((when - target).total_seconds()) / 60.0
        if best_gap is None or gap < best_gap:
            best, best_gap = label, gap
    return best if best_gap is not None and best_gap <= SLOT_TOLERANCE_MINUTES else "off-schedule"


def metrics_for(api, video_id: str, start: date, end: date):
    query = {
        "ids": "channel==MINE",
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "metrics": "views,averageViewPercentage,averageViewDuration",
        "filters": f"video=={video_id}",
    }
    try:
        page = api.reports().query(**query).execute()
    except HttpError as error:
        print(f"WARNING: analytics unavailable for {video_id}: {error}")
        return None
    rows = page.get("rows") or []
    if not rows:
        return {"views": 0, "avg_view_percentage": None, "avg_view_duration": None}
    views, pct, dur = rows[0][:3]
    return {"views": int(views or 0), "avg_view_percentage": round(float(pct or 0), 1),
            "avg_view_duration": round(float(dur or 0), 1)}


def main() -> int:
    today = date.today()
    window_end = today - timedelta(days=1)   # last fully counted day
    window_start = window_end - timedelta(days=6)
    uploads = json.loads(UPLOADS.read_text(encoding="utf-8"))
    api = analytics()
    rows = []
    for item in uploads:
        uploaded_at = str(item.get("uploaded_at") or "")
        try:
            day = date.fromisoformat(uploaded_at[:10])
        except ValueError:
            continue
        if day < window_start or day > window_end:
            continue
        # Same fixed window for every video, so the views figure is comparable
        # across the week rather than larger for whatever was uploaded earliest.
        metrics = metrics_for(api, str(item["video_id"]), window_start, window_end) or {}
        rows.append({
            "video_id": item["video_id"],
            "uploaded_at": uploaded_at,
            "slot": slot_of(uploaded_at),
            "title": item.get("title"),
            "series": item.get("series"),
            "views": metrics.get("views"),
            "avg_view_percentage": metrics.get("avg_view_percentage"),
            "avg_view_duration": metrics.get("avg_view_duration"),
        })

    per_slot = {}
    for row in rows:
        if row.get("views") is None:
            continue
        bucket = per_slot.setdefault(row["slot"], {"videos": 0, "views": 0, "_weighted": 0.0})
        bucket["videos"] += 1
        bucket["views"] += row["views"]
        if row.get("avg_view_percentage") is not None:
            bucket["_weighted"] += row["avg_view_percentage"] * row["views"]
    for bucket in per_slot.values():
        bucket["avg_view_percentage"] = (
            round(bucket["_weighted"] / bucket["views"], 1) if bucket["views"] else None
        )
        bucket.pop("_weighted", None)

    counted = [row for row in rows if row.get("views")]
    total_views = sum(row["views"] or 0 for row in rows)
    weighted = sum((row["avg_view_percentage"] or 0) * (row["views"] or 0) for row in rows)
    snapshot = {
        "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "note": (
            "The seven days before the first showman publish. The look was not "
            "constant across them: the 13:17 slot ran the cinematic character from "
            "2026-12-08, the other slots the stickman drawing look, and 2026-12-07 "
            "was the paper look."
        ),
        "videos": rows,
        "per_slot": per_slot,
        "all": {
            "videos": len(rows),
            "videos_with_data": len(counted),
            "views": total_views,
            "avg_view_percentage": round(weighted / total_views, 1) if total_views else None,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(snapshot["per_slot"], indent=2))
    print("all:", json.dumps(snapshot["all"]))
    print(f"wrote {OUT} with {len(rows)} videos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
