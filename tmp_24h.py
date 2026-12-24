"""Temporary read-only: first-24h figures for two Shorts."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDS = {"VoB7Hc_5vLA": ("2026-12-20", "2026-12-21"),
        "nbhgxitIC0g": ("2026-12-22", "2026-12-23")}
METRICS = "views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {}
    resp = yt.videos().list(part="statistics,snippet,contentDetails", id=",".join(VIDS)).execute()
    for it in resp.get("items", []):
        vid = it["id"]
        out[vid] = {"title": it["snippet"]["title"][:60],
                    "published": it["snippet"].get("publishedAt"),
                    "lifetime_views": int(it["statistics"].get("viewCount", 0)),
                    "lifetime_likes": int(it["statistics"].get("likeCount", 0)),
                    "lifetime_comments": int(it["statistics"].get("commentCount", 0)),
                    "duration": it["contentDetails"].get("duration")}
    for vid, (s, e) in VIDS.items():
        row = out.setdefault(vid, {})
        # day-level rows
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=s, endDate=e,
                                   metrics=METRICS, dimensions="day",
                                   filters="video==%s" % vid,
                                   sort="day").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            row["day_rows"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
        except Exception as ex:  # noqa: BLE001
            row["day_error"] = str(ex)[:200]
        # totals over the two-day window
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=s, endDate=e,
                                   metrics=METRICS, filters="video==%s" % vid).execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            vals = (r.get("rows") or [[None] * len(heads)])[0]
            row["window_totals"] = dict(zip(heads, vals))
        except Exception as ex:  # noqa: BLE001
            row["window_error"] = str(ex)[:200]
        # retention attempt
        for name, kw in (("watch_ratio", dict(metrics="audienceWatchRatio,relativeRetentionPerformance",
                                             dimensions="elapsedVideoTimeRatio")),):
            try:
                r = ya.reports().query(ids="channel==MINE", startDate=s, endDate=e,
                                       filters="video==%s" % vid, sort="elapsedVideoTimeRatio", **kw).execute()
                heads = [h["name"] for h in r.get("columnHeaders", [])]
                rows = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
                row[name] = rows[:6] + [{"note": "n=%d rows" % len(rows)}]
            except Exception as ex:  # noqa: BLE001
                row[name + "_error"] = str(ex)[:200]
    print("R24_JSON_START")
    print(json.dumps(out, indent=1))
    print("R24_JSON_END")


if __name__ == "__main__":
    main()
