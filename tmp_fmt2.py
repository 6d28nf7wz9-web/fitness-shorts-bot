"""Temporary read-only: second 15-18s format read, fixed two-day windows."""
import json, os, re, datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.readonly"]
OLD = [("QHdXOWI1m3Q","2026-12-21"),("nbhgxitIC0g","2026-12-22"),("VepRL1xpyHg","2026-12-23"),
       ("bfjsyh5GDKM","2026-12-24"),("ctGYxtWsNzo","2026-12-25")]
NEW = [("S_Gc_dz2Nuk","2026-12-26"),("2AD6d68ku-E","2026-12-26"),("pAqCB_0VlcU","2026-12-27"),
       ("wLg17jPpxw8","2026-12-28"),("qPnBVX2aoDY","2026-12-29")]
METRICS = "views,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost"

def plus(d, n=1):
    y,m,dd = map(int, d.split("-"))
    return (datetime.date(y,m,dd)+datetime.timedelta(days=n)).isoformat()

def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    out = {"old": {}, "new": {}}
    ids = [v for v,_ in OLD + NEW]
    dur = {}
    r = yt.videos().list(part="contentDetails", id=",".join(ids)).execute()
    for it in r.get("items", []):
        m = re.match(r"PT(?:(\d+)M)?(?:([\d.]+)S)?", it["contentDetails"]["duration"])
        dur[it["id"]] = (int(m.group(1) or 0)*60 + float(m.group(2) or 0)) if m else 0
    out["durations"] = dur
    for group, items in (("old", OLD), ("new", NEW)):
        for vid, day in items:
            start, end = day, plus(day, 1)
            row = {"day": day, "window": [start, end]}
            try:
                q = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                       metrics=METRICS, dimensions="day", filters="video==%s" % vid,
                                       sort="day").execute()
                heads = [h["name"] for h in q.get("columnHeaders", [])]
                row["days"] = [dict(zip(heads, v)) for v in (q.get("rows") or [])]
            except Exception as ex:
                row["error"] = str(ex)[:150]
            try:
                q = ya.reports().query(ids="channel==MINE", startDate="2026-12-20", endDate="2026-12-31",
                                       filters="video==%s" % vid,
                                       metrics="audienceWatchRatio,relativeRetentionPerformance",
                                       dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio").execute()
                heads = [h["name"] for h in q.get("columnHeaders", [])]
                row["points"] = [dict(zip(heads, v)) for v in (q.get("rows") or [])]
            except Exception as ex:
                row["ret_error"] = str(ex)[:150]
            out[group][vid] = row
    try:
        q = ya.reports().query(ids="channel==MINE", startDate="2026-12-21", endDate="2026-12-31",
                               metrics="subscribersGained,subscribersLost,views",
                               dimensions="day", sort="day").execute()
        heads = [h["name"] for h in q.get("columnHeaders", [])]
        out["channel_days"] = [dict(zip(heads, v)) for v in (q.get("rows") or [])]
    except Exception as ex:
        out["channel_error"] = str(ex)[:150]
    print("FMT2_START")
    print(json.dumps(out))
    print("FMT2_END")

main()
