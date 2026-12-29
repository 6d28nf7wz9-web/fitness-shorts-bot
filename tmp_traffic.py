"""Temporary read-only: traffic sources and content classification for the last ten uploads."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.youtube.com/auth/youtube.readonly".replace("/auth/youtube", "/auth/youtube"),
          "https://www.googleapis.com/auth/yt-analytics.readonly"]


def main():
    up = json.load(open("output/uploaded_videos.json", encoding="utf-8"))[-10:]
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)

    def q(**kw):
        r = ya.reports().query(ids="channel==MINE", startDate="2026-12-01", endDate="2026-12-28", **kw).execute()
        heads = [h["name"] for h in r.get("columnHeaders", [])]
        return [dict(zip(heads, v)) for v in (r.get("rows") or [])]

    out = {}
    try:
        out["content_type"] = q(metrics="views", dimensions="creatorContentType")
    except Exception as ex:  # noqa: BLE001
        out["content_type_error"] = str(ex)[:200]
    try:
        out["traffic_all"] = q(metrics="views", dimensions="insightTrafficSourceType")
    except Exception as ex:  # noqa: BLE001
        out["traffic_all_error"] = str(ex)[:200]
    out["per_video"] = {}
    for rec in up:
        vid = rec["video_id"]
        row = {}
        for key, kw in (("source", dict(metrics="views", dimensions="insightTrafficSourceType", filters="video==%s" % vid)),
                        ("ctype", dict(metrics="views", dimensions="creatorContentType", filters="video==%s" % vid))):
            try:
                row[key] = q(**kw)
            except Exception as ex:  # noqa: BLE001
                row[key + "_error"] = str(ex)[:150]
        out["per_video"][vid] = row
    print("TR_JSON_START")
    print(json.dumps(out, indent=1))
    print("TR_JSON_END")


if __name__ == "__main__":
    main()
