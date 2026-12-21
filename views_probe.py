"""Read-only: view counts for the most recent uploads."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
IDS = ["QHdXOWI1m3Q", "0b91b923410a338f", "VoB7Hc_5vLA", "QxbCQ65fBwo", "Uz-36RU-BZ4", "6A9XhdAgjIY"]


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    ids = ["QHdXOWI1m3Q", "VoB7Hc_5vLA", "QxbCQ65fBwo", "Uz-36RU-BZ4", "6A9XhdAgjIY", "VUPkYQaVZyk"]
    resp = yt.videos().list(part="statistics,snippet", id=",".join(ids)).execute()
    out = [{"id": it["id"], "title": it["snippet"]["title"][:50],
            "views": int(it["statistics"].get("viewCount", 0)),
            "published": it["snippet"].get("publishedAt")} for it in resp.get("items", [])]
    print("VIEWS_JSON_START")
    print(json.dumps(out, indent=1))
    print("VIEWS_JSON_END")


if __name__ == "__main__":
    main()
