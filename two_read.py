"""Read-only: the first-day read for two Shorts."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDEOS = {"nbhgxitIC0g": ("2026-12-22", "Creatine"), "VoB7Hc_5vLA": ("2026-12-20", "Lift Before Cardio")}


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    out = {}
    for vid, (up, label) in VIDEOS.items():
        row = {"label": label, "upload": up}
        try:
            resp = ya.reports().query(ids="channel==MINE", startDate=up, endDate="2026-12-22",
                                      dimensions="day",
                                      metrics="views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained",
                                      filters="video==%s" % vid).execute()
            heads = [h["name"] for h in resp.get("columnHeaders", [])]
            row["days"] = [dict(zip(heads, r)) for r in (resp.get("rows") or [])]
        except Exception as e:  # noqa: BLE001
            row["days_error"] = str(e)[:200]
        try:
            resp = ya.reports().query(ids="channel==MINE", startDate=up, endDate="2026-12-22",
                                      metrics="views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained,likes,shares",
                                      filters="video==%s" % vid).execute()
            heads = [h["name"] for h in resp.get("columnHeaders", [])]
            vals = (resp.get("rows") or [[None]*len(heads)])[0]
            row["totals_to_date"] = dict(zip(heads, vals))
        except Exception as e:  # noqa: BLE001
            row["totals_error"] = str(e)[:200]
        try:
            resp = ya.reports().query(ids="channel==MINE", startDate=up, endDate="2026-12-22",
                                      dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio",
                                      filters="video==%s" % vid).execute()
            rows = resp.get("rows") or []
            row["retention_buckets"] = len(rows)
            row["retention_first"] = rows[:6]
        except Exception as e:  # noqa: BLE001
            row["retention_error"] = str(e)[:120]
        try:
            it = yt.videos().list(part="statistics,snippet", id=vid).execute()["items"][0]
            row["live_views"] = int(it["statistics"].get("viewCount", 0))
            row["published_at"] = it["snippet"].get("publishedAt")
        except Exception as e:  # noqa: BLE001
            row["live_error"] = str(e)[:120]
        out[vid] = row
    print("TWO_JSON_START")
    print(json.dumps(out, indent=1))
    print("TWO_JSON_END")


if __name__ == "__main__":
    main()
