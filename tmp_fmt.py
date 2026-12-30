"""Temporary read-only: 15-18s format against the 21-25 Dec group."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]
OLD = ["QHdXOWI1m3Q", "nbhgxitIC0g", "VepRL1xpyHg", "bfjsyh5GDKM", "ctGYxtWsNzo"]
NEW = ["S_Gc_dz2Nuk", "2AD6d68ku-E", "pAqCB_0VlcU", "wLg17jPpxw8", "qPnBVX2aoDY", "U3Wy-DwLImY"]
METRICS = "views,averageViewDuration,averageViewPercentage,subscribersGained"


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {}
    try:
        r = ya.reports().query(ids="channel==MINE", startDate="2026-12-20", endDate="2026-12-30",
                               metrics="views", dimensions="day", sort="day").execute()
        heads = [h["name"] for h in r.get("columnHeaders", [])]
        out["channel_days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
    except Exception as ex:  # noqa: BLE001
        out["channel_days_error"] = str(ex)[:150]
    for vid in OLD + NEW:
        row = {}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate="2026-12-20", endDate="2026-12-30",
                                   metrics=METRICS, dimensions="day", filters="video==%s" % vid,
                                   sort="day").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            row["days"] = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
        except Exception as ex:  # noqa: BLE001
            row["error"] = str(ex)[:120]
        try:
            rr = ya.reports().query(ids="channel==MINE", startDate="2026-12-20", endDate="2026-12-30",
                                    filters="video==%s" % vid,
                                    metrics="audienceWatchRatio,relativeRetentionPerformance",
                                    dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio").execute()
            heads = [h["name"] for h in rr.get("columnHeaders", [])]
            rows = [dict(zip(heads, v)) for v in (rr.get("rows") or [])]
            row["n"] = len(rows)
            row["points"] = [x for x in rows if round(float(x["elapsedVideoTimeRatio"]), 2) in (0.01, 0.02, 0.13, 0.5)]
        except Exception as ex:  # noqa: BLE001
            row["ret_error"] = str(ex)[:120]
        out[vid] = row
    print("FMT_JSON_START")
    print(json.dumps(out, indent=1))
    print("FMT_JSON_END")


if __name__ == "__main__":
    main()
