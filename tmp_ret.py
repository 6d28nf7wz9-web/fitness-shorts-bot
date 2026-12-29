"""Temporary read-only: opening retention per December upload."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]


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
        vid = rec["video_id"]
        day = rec["uploaded_at"][:10]
        row = {"id": vid, "date": day, "words": rec.get("script_word_count"), "hook": rec.get("hook", "")[:48]}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate=day, endDate="2026-12-28",
                                   filters="video==%s" % vid,
                                   metrics="audienceWatchRatio,relativeRetentionPerformance",
                                   dimensions="elapsedVideoTimeRatio", sort="elapsedVideoTimeRatio").execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            rows = [dict(zip(heads, v)) for v in (r.get("rows") or [])]
            first = rows[0] if rows else None
            row["rr1"] = round(float(first["relativeRetentionPerformance"]), 3) if first else None
            row["awr1"] = round(float(first["audienceWatchRatio"]), 3) if first else None
            row["n"] = len(rows)
        except Exception as ex:  # noqa: BLE001
            row["error"] = str(ex)[:100]
        out.append(row)
    print("RET_JSON_START")
    print(json.dumps(out, indent=1))
    print("RET_JSON_END")


if __name__ == "__main__":
    main()
