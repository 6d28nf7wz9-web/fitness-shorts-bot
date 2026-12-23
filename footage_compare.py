"""Read-only: first-24h views per episode, before and after the footage switch."""
import json, os, statistics
from datetime import date, timedelta
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
LAST_FULL_DAY = "2026-12-21"


def main():
    uploads = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    rows = []
    for item in uploads:
        ts = item.get("uploaded_at") or ""
        day = ts[:10]
        if not day.startswith("2026-12") or day < "2026-12-01" or day > LAST_FULL_DAY:
            continue
        rows.append({"video_id": item["video_id"], "title": item.get("title"), "day": day})
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    ids = [r["video_id"] for r in rows]
    live = set()
    for i in range(0, len(ids), 50):
        resp = yt.videos().list(part="id", id=",".join(ids[i:i+50])).execute()
        live |= {it["id"] for it in resp.get("items", [])}
    for r in rows:
        r["on_channel"] = r["video_id"] in live
        if not r["on_channel"]:
            r["first_24h"] = None
            continue
        y, m, d = (int(x) for x in r["day"].split("-"))
        end = (date(y, m, d) + timedelta(days=1)).isoformat()
        if end > LAST_FULL_DAY:
            end = LAST_FULL_DAY
        resp = ya.reports().query(ids="channel==MINE", startDate=r["day"], endDate=end,
                                  dimensions="day", metrics="views",
                                  filters="video==%s" % r["video_id"]).execute()
        days = resp.get("rows") or []
        r["days_present"] = len(days)
        r["first_24h"] = sum(x[1] for x in days) if len(days) >= 2 else None
    def med(lo, hi):
        vals = [r["first_24h"] for r in rows if r["first_24h"] is not None and lo <= r["day"] <= hi]
        return {"n": len(vals), "median": statistics.median(vals) if vals else None, "values": sorted(vals)}
    print("FOOTAGE_JSON_START")
    print(json.dumps({"rows": rows, "before": med("2026-12-01", "2026-12-14"),
                      "after": med("2026-12-15", "2026-12-19")}, indent=1))
    print("FOOTAGE_JSON_END")


if __name__ == "__main__":
    main()
