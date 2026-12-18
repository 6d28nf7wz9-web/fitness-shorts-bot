"""Read-only: views per episode for the format read, and the medians around them.

Prints one JSON object. No writes, no uploads, no pipeline side effects.
"""
import json
import os
import statistics
from datetime import date, datetime, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

TODAY = date(2026, 12, 18)
LAST_FULL_DAY = "2026-12-17"


def creds():
    c = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    c.refresh(Request())
    return c


def main():
    uploads = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    rows = []
    for item in uploads:
        ts = item.get("uploaded_at") or ""
        if not ts.startswith("2026-12"):
            continue
        day = ts[:10]
        if day < "2026-12-01":
            continue
        rows.append(
            {
                "video_id": item["video_id"],
                "title": item.get("title"),
                "uploaded_at": ts,
                "upload_day": day,
            }
        )

    c = creds()
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)

    ids = [r["video_id"] for r in rows]
    stats = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i : i + 50]
        resp = yt.videos().list(part="statistics,status,snippet", id=",".join(chunk)).execute()
        for it in resp.get("items", []):
            stats[it["id"]] = {
                "viewCount": int(it["statistics"].get("viewCount", 0)),
                "published_at": it["snippet"].get("publishedAt"),
            }

    for r in rows:
        r["viewCount"] = stats.get(r["video_id"], {}).get("viewCount")
        r["on_channel"] = r["video_id"] in stats
        y, m, d = (int(x) for x in r["upload_day"].split("-"))
        two_day_end = (date(y, m, d) + timedelta(days=1)).isoformat()
        if two_day_end > LAST_FULL_DAY:
            two_day_end = LAST_FULL_DAY
        try:
            resp = ya.reports().query(
                ids="channel==MINE",
                startDate=r["upload_day"],
                endDate=two_day_end,
                metrics="views,engagedViews",
                filters="video==%s" % r["video_id"],
            ).execute()
            headers = [h["name"] for h in resp.get("columnHeaders", [])]
            vals = (resp.get("rows") or [[0, 0]])[0]
            r["first_two_days"] = dict(zip(headers, vals))
        except Exception as exc:  # noqa: BLE001
            body = getattr(exc, "content", b"")
            r["first_two_days_error"] = (
                body.decode("utf-8", "replace")[:200] if body else str(exc)[:200]
            )
        age_days = (TODAY - date(y, m, d)).days
        r["age_days"] = age_days
        r["too_new"] = age_days < 1

    def median(key, lo, hi):
        vals = [
            r[key]
            for r in rows
            if r.get(key) is not None and lo <= r["upload_day"] <= hi
        ]
        return (len(vals), statistics.median(vals) if vals else None)

    out = {
        "rows": rows,
        "median_views_by_upload_day_window": {
            "1-14 Dec (old)": median("viewCount", "2026-12-01", "2026-12-14"),
            "15-18 Dec (new)": median("viewCount", "2026-12-15", "2026-12-18"),
        },
    }
    print("FORMAT_READ_JSON_START")
    print(json.dumps(out, indent=1))
    print("FORMAT_READ_JSON_END")


if __name__ == "__main__":
    main()
