"""Temporary read-only: first-24h figures, channel day rows, retention curve."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
VIDS = {"VoB7Hc_5vLA": ("2026-12-19", "2026-12-24"),
        "nbhgxitIC0g": ("2026-12-21", "2026-12-24")}
METRICS = "views,engagedViews,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"


def q(ya, **kw):
    r = ya.reports().query(ids="channel==MINE", **kw).execute()
    heads = [h["name"] for h in r.get("columnHeaders", [])]
    return [dict(zip(heads, v)) for v in (r.get("rows") or [])]


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {}
    try:
        out["channel_days"] = q(ya, startDate="2026-12-19", endDate="2026-12-24",
                                metrics=METRICS, dimensions="day", sort="day")
    except Exception as ex:  # noqa: BLE001
        out["channel_days_error"] = str(ex)[:200]
    for vid, (s, e) in VIDS.items():
        row = {}
        try:
            row["days"] = q(ya, startDate=s, endDate=e, metrics=METRICS,
                            dimensions="day", filters="video==%s" % vid, sort="day")
        except Exception as ex:  # noqa: BLE001
            row["days_error"] = str(ex)[:200]
        try:
            row["totals"] = q(ya, startDate=s, endDate=e, metrics=METRICS,
                              filters="video==%s" % vid)
        except Exception as ex:  # noqa: BLE001
            row["totals_error"] = str(ex)[:200]
        try:
            rr = q(ya, startDate=s, endDate=e, filters="video==%s" % vid,
                   metrics="audienceWatchRatio,relativeRetentionPerformance",
                   dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio")
            row["retention_n"] = len(rr)
            keep = [r for r in rr if round(float(r["elapsedVideoTimeRatio"]), 2) in
                    (0.01, 0.02, 0.05, 0.1, 0.13, 0.14, 0.2, 0.25, 0.5, 0.75, 1.0)]
            row["retention"] = keep
        except Exception as ex:  # noqa: BLE001
            row["retention_error"] = str(ex)[:200]
        out[vid] = row
    print("R24_JSON_START")
    print(json.dumps(out, indent=1))
    print("R24_JSON_END")


if __name__ == "__main__":
    main()
