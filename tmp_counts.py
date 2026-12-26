"""Temporary read-only: current view counts for the recent uploads."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]


def main():
    up = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    recent = up[-10:]
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ids = [r["video_id"] for r in recent]
    resp = yt.videos().list(part="statistics,snippet", id=",".join(ids)).execute()
    for it in resp.get("items", []):
        print("%s %s %s views %s likes %s comments" % (
            it["snippet"]["publishedAt"][:10], it["id"],
            it["statistics"].get("viewCount"), it["statistics"].get("likeCount"),
            it["statistics"].get("commentCount")), "|", it["snippet"]["title"][:45])


if __name__ == "__main__":
    main()
