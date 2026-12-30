"""Temporary read-only: existing playlists on the channel."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    r = yt.playlists().list(part="snippet,contentDetails,status", mine=True, maxResults=50).execute()
    out = [{"id": it["id"], "title": it["snippet"]["title"], "items": it["contentDetails"]["itemCount"],
            "privacy": it["status"]["privacyStatus"]} for it in r.get("items", [])]
    print("PL_JSON_START")
    print(json.dumps(out, indent=1))
    print("PL_JSON_END")


if __name__ == "__main__":
    main()
