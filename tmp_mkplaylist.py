"""One-off: create the Head to Head series playlist and add the recent episodes."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
LIMIT = 30


def main():
    up = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    series = [r for r in up if (r.get("series") or "") == "Head to Head"]
    recent = series[-LIMIT:]
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)

    existing = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])
    for it in existing:
        if it["snippet"]["title"].strip().lower() == "head to head":
            print("ALREADY EXISTS", it["id"], it["snippet"]["title"])
            return

    pl = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": "Head to Head",
                    "description": "Every FitFuel episode that pits one training method against another, with the studies behind each verdict."},
        "status": {"privacyStatus": "public"}}).execute()
    pid = pl["id"]
    print("CREATED", pid)
    added = 0
    for rec in recent:
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pid,
                "resourceId": {"kind": "youtube#video", "videoId": rec["video_id"]}}}).execute()
            added += 1
        except HttpError as ex:
            print("SKIP", rec["video_id"], str(ex)[:80])
    print("ADDED", added, "of", len(recent))
    items = yt.playlistItems().list(part="snippet", playlistId=pid, maxResults=5).execute()
    print("PLAYLIST", pid, "items now", items.get("pageInfo", {}).get("totalResults"))


if __name__ == "__main__":
    main()
