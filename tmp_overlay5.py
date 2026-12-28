"""Temporary read-only: five-per-side overlay comparison."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDS = ["VUPkYQaVZyk", "6A9XhdAgjIY", "Uz-36RU-BZ4", "QxbCQ65fBwo", "VoB7Hc_5vLA",
        "QHdXOWI1m3Q", "nbhgxitIC0g", "VepRL1xpyHg", "bfjsyh5GDKM", "ctGYxtWsNzo"]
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
    resp = yt.videos().list(part="snippet,contentDetails", id=",".join(VIDS)).execute()
    for it in resp.get("items", []):
        out["videos"][it["id"]] = {"title": it["snippet"]["title"][:50],
                                   "published": it["snippet"].get("publishedAt"),
                                   "duration": it["contentDetails"].get("duration")}
    try:
        r = ya.reports().query(ids="channel==MINE", startDate="2026-12-15", endDate="2026-12-27",
                               metrics=METRICS, dimensions="day", sort="day").execute()
        heads = [h["name"] for h in r.get("columnHeaders", [])]
        out["channel_days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
    except Exception as ex:  # noqa: BLE001
        out["channel_days_error"] = str(ex)[:200]
    for vid in VIDS:
        row = {}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate="2026-12-15", endDate="2026-12-27",
                                   metrics=METRICS, dimensions="day", filters="video==%s" % vid,
                                   sort="day").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            row["days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
        except Exception as ex:  # noqa: BLE001
            row["days_error"] = str(ex)[:150]
        try:
            rr = ya.reports().query(ids="channel==MINE", startDate="2026-12-15", endDate="2026-12-27",
                                    filters="video==%s" % vid,
                                    metrics="audienceWatchRatio,relativeRetentionPerformance",
                                    dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio").execute()
            heads = [h["name"] for h in rr.get("columnHeaders", [])]
            rows = [dict(zip(heads, v)) for v in (rr.get("rows") or [])]
            row["retention_n"] = len(rows)
            row["retention"] = [x for x in rows if round(float(x["elapsedVideoTimeRatio"]), 2) in (0.01, 0.05, 0.1, 0.13, 0.25, 0.5, 1.0)]
        except Exception as ex:  # noqa: BLE001
            row["retention_error"] = str(ex)[:150]
        out["videos"][vid].update(row)
    print("OV5_JSON_START")
    print(json.dumps(out, indent=1))
    print("OV5_JSON_END")


if __name__ == "__main__":
    main()
