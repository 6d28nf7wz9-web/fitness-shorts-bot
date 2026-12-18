"""Read-only: per-video views and first-seconds retention for the look comparison.

Prints one JSON object. No writes, no uploads, no pipeline side effects.
"""
import json
import os
import re
from datetime import date, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

# video_id -> (look, upload_date_utc)
VIDEOS = {
    "hmIo96CJLIg": ("stickman", "2026-12-08"),
    "gg98lRE7Uhg": ("cinematic", "2026-12-08"),
    "NFtEcWpS0VA": ("cinematic", "2026-12-08"),
    "U3lXD-uh1po": ("stickman", "2026-12-09"),
    "370Yp-jf6y8": ("cinematic", "2026-12-09"),
    "UHTBuDUWvtQ": ("stickman", "2026-12-10"),
    "ydCBGcvWGpM": ("showman", "2026-12-10"),
}

WINDOW_DAYS = 7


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


def iso_duration_seconds(text):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", text or "")
    if not m:
        return None
    h, mi, s = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)


def add_days(date_str, days):
    y, m, d = (int(x) for x in date_str.split("-"))
    return (date(y, m, d) + timedelta(days=days)).isoformat()


def main():
    credentials = creds()
    yt = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)

    listed = yt.videos().list(
        part="contentDetails,status,snippet", id=",".join(VIDEOS)
    ).execute()
    live = {}
    for item in listed.get("items", []):
        live[item["id"]] = {
            "title": item["snippet"]["title"],
            "published_at": item["snippet"].get("publishedAt"),
            "privacy": item["status"].get("privacyStatus"),
            "duration_seconds": iso_duration_seconds(
                item.get("contentDetails", {}).get("duration")
            ),
        }

    out = {"videos": {}}
    for vid, (look, upload) in VIDEOS.items():
        row = {"look": look, "upload_date": upload}
        if vid not in live:
            row["status"] = "not on the channel"
            out["videos"][vid] = row
            continue
        row.update(live[vid])
        start, end = upload, add_days(upload, WINDOW_DAYS - 1)

        try:
            r = ya.reports().query(
                ids="channel==MINE",
                startDate=start,
                endDate=end,
                metrics="views,engagedViews,averageViewDuration,averageViewPercentage,"
                "estimatedMinutesWatched,subscribersGained",
                filters="video==%s" % vid,
            ).execute()
            headers = [h["name"] for h in r.get("columnHeaders", [])]
            vals = (r.get("rows") or [[None] * len(headers)])[0]
            row["totals"] = dict(zip(headers, vals))
        except Exception as exc:  # noqa: BLE001
            body = getattr(exc, "content", b"")
            row["totals_error"] = (
                body.decode("utf-8", "replace")[:400] if body else str(exc)[:400]
            )

        variants = [
            {"metrics": "audienceWatchRatio"},
            {"metrics": "audienceWatchRatio,relativeRetentionPerformance"},
            {"metrics": "audienceWatchRatio,startedWatching"},
            {"metrics": "audienceWatchRatio", "maxResults": 200},
        ]
        for v in variants:
            params = dict(
                ids="channel==MINE",
                startDate=start,
                endDate=end,
                dimensions="elapsedVideoTimeRatio",
                filters="video==%s" % vid,
            )
            params.update(v)
            try:
                r = ya.reports().query(**params).execute()
            except Exception as exc:  # noqa: BLE001
                body = getattr(exc, "content", b"")
                row.setdefault("retention_errors", []).append(
                    {
                        "variant": v,
                        "error": body.decode("utf-8", "replace")[:400]
                        if body
                        else str(exc)[:400],
                    }
                )
                continue
            headers = [h["name"] for h in r.get("columnHeaders", [])]
            curve = [dict(zip(headers, x)) for x in (r.get("rows") or [])]
            row["retention_variant"] = v
            row["retention_buckets"] = len(curve)
            dur = row.get("duration_seconds")
            picks = {}
            if dur and curve:
                for sec in (1, 3, 5):
                    target = sec / dur
                    best = min(
                        curve,
                        key=lambda x: abs(float(x["elapsedVideoTimeRatio"]) - target),
                    )
                    picks["%ds" % sec] = {
                        "bucket_ratio": best["elapsedVideoTimeRatio"],
                        "watch_ratio": best["audienceWatchRatio"],
                        "relative": best.get("relativeRetentionPerformance"),
                    }
            row["retention_at"] = picks
            row["curve_head"] = curve[:14]
            break

        out["videos"][vid] = row

    print("LOOK_COMPARE_JSON_START")
    print(json.dumps(out, indent=1))
    print("LOOK_COMPARE_JSON_END")


if __name__ == "__main__":
    main()
