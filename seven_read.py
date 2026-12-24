"""Read-only: view counts and first-day figures for the last eight Shorts."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
IDS = ["Uz-36RU-BZ4", "QxbCQ65fBwo", "VoB7Hc_5vLA", "Tg37628toFU", "QHdXOWI1m3Q",
       "nbhgxitIC0g", "VepRL1xpyHg", "bfjsyh5GDKM"]


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    resp = yt.videos().list(part="statistics,snippet", id=",".join(IDS)).execute()
    out = {}
    for it in resp.get("items", []):
        vid = it["id"]
        row = {"title": it["snippet"]["title"][:48],
               "published": it["snippet"].get("publishedAt"),
               "views": int(it["statistics"].get("viewCount", 0))}
        day = (it["snippet"].get("publishedAt") or "")[:10]
        if day:
            try:
                r = ya.reports().query(ids="channel==MINE", startDate=day, endDate="2026-12-23",
                                       metrics="engagedViews,averageViewDuration,averageViewPercentage,subscribersGained",
                                       filters="video==%s" % vid).execute()
                heads = [h["name"] for h in r.get("columnHeaders", [])]
                vals = (r.get("rows") or [[None] * len(heads)])[0]
                row["analytics"] = dict(zip(heads, vals))
            except Exception as e:  # noqa: BLE001
                row["analytics_error"] = str(e)[:120]
        out[vid] = row
    print("SEVEN_JSON_START")
    print(json.dumps(out, indent=1))
    print("SEVEN_JSON_END")


if __name__ == "__main__":
    main()
