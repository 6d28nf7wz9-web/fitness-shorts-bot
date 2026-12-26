"""The standing daily line: last Short's views, the seven-video median, subscribers.

Read-only. Prints one line in a fixed shape so the weekly aggregation is
comparable across days:

    CHANNEL NUMBERS: last "Title" 138 views | 7-video median 142.5 | subscribers 9
"""
import json
import os
import statistics

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]


def short_title(title: str, limit: int = 40) -> str:
    """Trim a long title at a word boundary so the daily line never cuts mid-word."""
    title = str(title or "").strip()
    if len(title) <= limit:
        return title
    cut = title[:limit].rsplit(" ", 1)[0].rstrip(",;:-")
    return (cut or title[:limit].rstrip()) + "..."


def main():
    uploads = json.load(open("output/uploaded_videos.json", encoding="utf-8"))
    recent = uploads[-7:]
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)

    ids = [r["video_id"] for r in recent]
    resp = yt.videos().list(part="statistics,snippet", id=",".join(ids)).execute()
    stats = {it["id"]: int(it["statistics"].get("viewCount", 0)) for it in resp.get("items", [])}
    titles = {it["id"]: it["snippet"]["title"] for it in resp.get("items", [])}

    counts = [stats[r["video_id"]] for r in recent if r["video_id"] in stats]
    last = recent[-1]
    last_views = stats.get(last["video_id"])
    median = statistics.median(counts) if counts else None

    chan = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
    subs = chan.get("subscriberCount", "hidden")

    print("CHANNEL NUMBERS: last \"%s\" %s views lifetime | %d-video lifetime median %s | subscribers %s" % (
        short_title(titles.get(last["video_id"]) or last.get("title") or ""),
        "unavailable" if last_views is None else last_views,
        len(counts),
        "unavailable" if median is None else (int(median) if float(median).is_integer() else median),
        subs,
    ))


if __name__ == "__main__":
    main()
