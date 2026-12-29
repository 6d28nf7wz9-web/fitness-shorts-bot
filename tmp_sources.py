"""Temporary read-only: per-video views by traffic source for every December upload."""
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
    out = {}
    for rec in dec:
        vid = rec["video_id"]
        d = {"date": rec["uploaded_at"][:10], "hook": rec.get("hook", ""),
             "words": rec.get("script_word_count"), "title": rec.get("title", ""), "sources": {}}
        try:
            r = ya.reports().query(ids="channel==MINE", startDate="2026-12-01", endDate="2026-12-28",
                                   metrics="views", dimensions="insightTrafficSourceType",
                                   filters="video==%s" % vid).execute()
            heads = [h["name"] for h in r.get("columnHeaders", [])]
            for v in (r.get("rows") or []):
                row = dict(zip(heads, v))
                d["sources"][row["insightTrafficSourceType"]] = row["views"]
        except Exception as ex:  # noqa: BLE001
            d["error"] = str(ex)[:120]
        out[vid] = d
    for vid, d in out.items():
        d["feed"] = d["sources"].get("SHORTS", 0)
        d["search"] = d["sources"].get("YT_SEARCH", 0)
        d["total"] = sum(d["sources"].values())
    print("SRC_JSON_START")
    print(json.dumps(out, indent=1))
    print("SRC_JSON_END")


if __name__ == "__main__":
    main()
