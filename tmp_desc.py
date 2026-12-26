"""One-off: correct one sentence in the description of S_Gc_dz2Nuk."""
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
VID = "S_Gc_dz2Nuk"
OLD = "it works for efforts of one to four minutes"
NEW = "it works for efforts of a minute or longer"


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    item = yt.videos().list(part="snippet", id=VID).execute()["items"][0]["snippet"]
    desc = item.get("description", "")
    print("BEFORE:\n" + desc)
    if OLD not in desc:
        print("SENTENCE NOT FOUND - nothing changed")
        return
    new_desc = desc.replace(OLD, NEW)
    body = {
        "id": VID,
        "snippet": {
            "title": item["title"],
            "description": new_desc,
            "categoryId": item.get("categoryId", "17"),
        },
    }
    if item.get("tags"):
        body["snippet"]["tags"] = item["tags"]
    if item.get("defaultLanguage"):
        body["snippet"]["defaultLanguage"] = item["defaultLanguage"]
    resp = yt.videos().update(part="snippet", body=body).execute()
    print("UPDATE RESPONSE snippet keys:", sorted((resp.get("snippet") or {}).keys()))
    print("UPDATE RESPONSE description:", (resp.get("snippet") or {}).get("description", "")[:120])
    import time
    time.sleep(5)
    after = yt.videos().list(part="snippet", id=VID).execute()["items"][0]["snippet"]
    print("AFTER:\n" + after.get("description", ""))
    print("TITLE:", after.get("title"))


if __name__ == "__main__":
    main()
