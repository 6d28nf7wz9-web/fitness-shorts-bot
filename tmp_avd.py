"""Temporary read-only: first-7-day average view duration and percentage per December upload."""
import json, os
from datetime import date, timedelta
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]
END = date(2026, 12, 28)


def main():
    up = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    dec = [r for r in up if r["uploaded_at"][:7] == "2026-12"]
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = []
    for rec in dec:
        d0 = date.fromisoformat(rec["uploaded_at"][:10])
        d1 = min(d0 + timedelta(days=7), END)
        row = {"id": rec["video_id"], "date": d0.isoformat()}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=d0.isoformat(), endDate=d1.isoformat(),
                                   filters="video==%s" % rec["video_id"],
                                   metrics="views,averageViewDuration,averageViewPercentage").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            vals = (r.get("rows") or [[None] * len(heads)])[0]
            row.update(dict(zip(heads, vals)))
        except Exception as ex:  # noqa: BLE001
            row["error"] = str(ex)[:90]
        out.append(row)
    print("AVD_JSON_START")
    print(json.dumps(out, indent=1))
    print("AVD_JSON_END")


if __name__ == "__main__":
    main()
