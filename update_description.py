"""One-off, authorised: replace the overstated sentence in QxbCQ65fBwo's description.

Reads the live snippet, swaps only the second paragraph, writes it back with the
same title, tags and category. Prints before and after.
"""
import json
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

VIDEO_ID = "QxbCQ65fBwo"

OLD = (
    "Five trials in untrained adults starting to lift: plant protein and whey "
    "produced the same change in lean mass and body fat when total protein and "
    "training were matched. Five studies is thin, so treat it as a fair bet "
    "rather than a proven equal."
)

NEW = (
    "In adults new to lifting, the review found no statistically significant "
    "difference in lean or fat mass changes between plant protein and whey. "
    "There were few studies and the confidence intervals were wide, so this "
    "doesn't prove they are equivalent."
)

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def main():
    c = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)

    item = yt.videos().list(part="snippet", id=VIDEO_ID).execute()["items"][0]
    snip = item["snippet"]
    before = snip["description"]
    print("BEFORE_START")
    print(before)
    print("BEFORE_END")

    if OLD not in before:
        raise SystemExit("The old sentence is not in the live description; stopping.")

    after = before.replace(OLD, NEW)
    print("AFTER_START")
    print(after)
    print("AFTER_END")

    body = {
        "id": VIDEO_ID,
        "snippet": {
            "title": snip["title"],
            "description": after,
            "categoryId": snip.get("categoryId", "26"),
        },
    }
    if snip.get("tags"):
        body["snippet"]["tags"] = snip["tags"]
    if snip.get("defaultLanguage"):
        body["snippet"]["defaultLanguage"] = snip["defaultLanguage"]
    if snip.get("defaultAudioLanguage"):
        body["snippet"]["defaultAudioLanguage"] = snip["defaultAudioLanguage"]

    resp = yt.videos().update(part="snippet", body=body).execute()
    print("SAVED_DESCRIPTION_START")
    print(resp["snippet"]["description"])
    print("SAVED_DESCRIPTION_END")
    print("TITLE_UNCHANGED:", resp["snippet"]["title"] == snip["title"])


if __name__ == "__main__":
    main()
