"""Temporary read-only: FitFuel daily views by traffic source."""
import json, os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]


def main():
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"],
                    client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES)
    c.refresh(Request())
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    out = {}
    r = ya.reports().query(ids="channel==MINE", startDate="2026-12-01", endDate="2026-12-28",
                           metrics="views", dimensions="day,insightTrafficSourceType",
                           sort="day", maxResults=400).execute()
    heads = [h["name"] for h in r.get("columnHeaders", [])]
    for v in (r.get("rows") or []):
        row = dict(zip(heads, v))
        d = out.setdefault(row["day"], {})
        d[row["insightTrafficSourceType"]] = row["views"]
    print("DAILY_JSON_START")
    print(json.dumps(out, indent=1))
    print("DAILY_JSON_END")


if __name__ == "__main__":
    main()
