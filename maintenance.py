"""Capture YouTube metadata for a list of videos, optionally edit or delete them.

    python maintenance.py            # uses IDS / ACTION from the environment

ACTION=describe only reads. ACTION=set_series rewrites the "Series:" line in
each description to SERIES_NAME, leaving the rest of the description, the title
and the tags as they were. ACTION=delete reads first, writes the metadata file,
then deletes each video, so the record survives the deletion.
"""
import json
import os
import re
import sys

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
OUT = "output/yt_metadata.json"


def client():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


SERIES_LINE = re.compile(r"(?i)(series:\s*)([^.\n]*)")

from endcard import funnel_description  # noqa: E402



def set_series_line(description, name):
    """Rewrite the Series label in a description, keeping every other line as it is.

    The label sits on its own line on some videos and inline at the end of a
    sentence on others, so the label runs to the next full stop or newline
    rather than to the end of the line.
    """
    text = str(description or "")
    if not text.strip():
        return "Series: " + name
    if SERIES_LINE.search(text):
        return SERIES_LINE.sub(lambda m: m.group(1) + name, text, count=1)
    return "Series: " + name + "\n" + text


def main():
    ids = [x.strip() for x in os.environ.get("IDS", "").split(",") if x.strip()]
    action = (os.environ.get("ACTION") or "describe").strip().lower()
    if not ids:
        raise SystemExit("no video ids given")
    yt = client()

    records = []
    resp = yt.videos().list(part="snippet,status,contentDetails,statistics", id=",".join(ids)).execute()
    for item in resp.get("items", []):
        sn = item.get("snippet", {})
        records.append({
            "id": item["id"],
            "title": sn.get("title"),
            "description": sn.get("description"),
            "tags": sn.get("tags"),
            "categoryId": sn.get("categoryId"),
            "defaultLanguage": sn.get("defaultLanguage"),
            "defaultAudioLanguage": sn.get("defaultAudioLanguage"),
            "publishedAt": sn.get("publishedAt"),
            "privacyStatus": item.get("status", {}).get("privacyStatus"),
            "madeForKids": item.get("status", {}).get("madeForKids"),
            "duration": item.get("contentDetails", {}).get("duration"),
            # The channel's own view count, so a pair of copies can be compared
            # before either is removed.
            "views": int((item.get("statistics") or {}).get("viewCount") or 0),
            "likes": int((item.get("statistics") or {}).get("likeCount") or 0),
            "comments": int((item.get("statistics") or {}).get("commentCount") or 0),
            "thumbnail": (sn.get("thumbnails") or {}).get("maxres", {}).get("url")
                         or (sn.get("thumbnails") or {}).get("high", {}).get("url"),
        })
        print(f"described {item['id']}: {sn.get('title')!r} views={(item.get('statistics') or {}).get('viewCount')}")
    missing = set(ids) - {r["id"] for r in records}
    for vid in missing:
        print(f"not found: {vid}")

    os.makedirs("output", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)
    print(f"wrote {OUT} with {len(records)} records")


    if action == "funnel":
        changed = 0
        for rec in records:
            before = rec.get("description") or ""
            after = funnel_description(before, rec["id"])
            if after == before:
                print(f"unchanged {rec['id']}: funnel link already at the top")
                continue
            snippet = {
                "title": rec.get("title") or "",
                "description": after,
                "categoryId": rec.get("categoryId") or "22",
            }
            if rec.get("tags"):
                snippet["tags"] = rec["tags"]
            if rec.get("defaultLanguage"):
                snippet["defaultLanguage"] = rec["defaultLanguage"]
            if rec.get("defaultAudioLanguage"):
                snippet["defaultAudioLanguage"] = rec["defaultAudioLanguage"]
            yt.videos().update(part="snippet", body={"id": rec["id"], "snippet": snippet}).execute()
            changed += 1
            print(f"funnel {rec['id']}: tracked link now https://...exec?ref=desc&src={rec['id']}")
        print(f"funnel done: {changed} descriptions changed")
        return 0

    if action == "set_series":
        name = (os.environ.get("SERIES_NAME") or "").strip()
        if not name:
            raise SystemExit("set_series needs SERIES_NAME")
        for rec in records:
            before = rec.get("description") or ""
            after = set_series_line(before, name)
            if after == before:
                print(f"unchanged {rec['id']}: series line already reads {name!r}")
                continue
            snippet = {
                "title": rec.get("title") or "",
                "description": after,
                "categoryId": rec.get("categoryId") or "22",
            }
            if rec.get("tags"):
                snippet["tags"] = rec["tags"]
            if rec.get("defaultLanguage"):
                snippet["defaultLanguage"] = rec["defaultLanguage"]
            if rec.get("defaultAudioLanguage"):
                snippet["defaultAudioLanguage"] = rec["defaultAudioLanguage"]
            yt.videos().update(part="snippet", body={"id": rec["id"], "snippet": snippet}).execute()
            print(f"updated {rec['id']}: series now {name!r}")
            print("first lines now: " + " / ".join(after.split("\n")[:2]))
        return 0

    if action != "delete":
        print("describe only; nothing deleted")
        return 0

    for rec in records:
        try:
            yt.videos().delete(id=rec["id"]).execute()
            print(f"deleted {rec['id']}: {rec['title']!r}")
        except HttpError as e:
            print(f"DELETE FAILED {rec['id']}: {e}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
