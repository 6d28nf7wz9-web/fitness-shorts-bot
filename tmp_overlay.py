"""Temporary read-only: per-day figures for the five overlay-test Shorts."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDS = ["QxbCQ65fBwo", "VoB7Hc_5vLA", "Tg37628toFU", "QHdXOWI1m3Q", "nbhgxitIC0g", "VepRL1xpyHg"]
METRICS = "views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {"videos": {}}
    resp = yt.videos().list(part="snippet,statistics", id=",".join(VIDS)).execute()
    for it in resp.get("items", []):
        out["videos"][it["id"]] = {"title": it["snippet"]["title"][:60],
                                   "published": it["snippet"].get("publishedAt"),
                                   "lifetime_views": int(it["statistics"].get("viewCount", 0))}
    try:
        r = ya.reports().query(ids="channel==MINE", startDate="2026-12-19", endDate="2026-12-25",
                               metrics=METRICS, dimensions="day", sort="day").execute()
        heads = [h["name"] for h in r.get("columnHeaders", [])]
        out["channel_days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
    except Exception as ex:  # noqa: BLE001
        out["channel_days_error"] = str(ex)[:200]
    for vid in VIDS:
        row = {}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate="2026-12-19", endDate="2026-12-25",
                                   metrics=METRICS, dimensions="day", filters="video==%s" % vid,
                                   sort="day").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            row["days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
        except Exception as ex:  # noqa: BLE001
            row["days_error"] = str(ex)[:200]
        out["videos"][vid].update(row)
    print("OV_JSON_START")
    print(json.dumps(out, indent=1))
    print("OV_JSON_END")


if __name__ == "__main__":
    main()
