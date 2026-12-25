"""Temporary read-only: runtime and the retention curve for the overlay-test Shorts."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDS = {"QxbCQ65fBwo": ("2026-12-18", "2026-12-19"),
        "VoB7Hc_5vLA": ("2026-12-19", "2026-12-20"),
        "QHdXOWI1m3Q": ("2026-12-20", "2026-12-21"),
        "nbhgxitIC0g": ("2026-12-21", "2026-12-22"),
        "VepRL1xpyHg": ("2026-12-22", "2026-12-23")}


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {}
    resp = yt.videos().list(part="snippet,contentDetails", id=",".join(VIDS)).execute()
    for it in resp.get("items", []):
        out[it["id"]] = {"title": it["snippet"]["title"][:55],
                         "duration": it["contentDetails"].get("duration"),
                         "published": it["snippet"].get("publishedAt")}
    for vid, (s, e) in VIDS.items():
        row = out.setdefault(vid, {})
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=s, endDate=e, filters="video==%s" % vid,
                                   metrics="audienceWatchRatio,relativeRetentionPerformance",
                                   dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            rows = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
            row["n"] = len(rows)
            row["points"] = [x for x in rows if round(float(x["elapsedVideoTimeRatio"]), 2) in (0.01, 0.05, 0.13, 0.25, 0.5, 1.0)]
        except Exception as ex:  # noqa: BLE001
            row["error"] = str(ex)[:150]
    print("OV2_JSON_START")
    print(json.dumps(out, indent=1))
    print("OV2_JSON_END")


if __name__ == "__main__":
    main()
