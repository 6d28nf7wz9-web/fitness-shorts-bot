"""Read-only: views by country for the last 28 days."""
import json
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]

START = "2026-11-21"
END = "2026-12-18"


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
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
    r = ya.reports().query(
        ids="channel==MINE",
        startDate=START,
        endDate=END,
        dimensions="country",
        metrics="views,estimatedMinutesWatched",
        sort="-views",
        maxResults=50,
    ).execute()
    rows = r.get("rows") or []
    total = sum(row[1] for row in rows)
    out = {
        "window": [START, END],
        "total_views": total,
        "countries": [
            {
                "country": row[0],
                "views": row[1],
                "minutes": row[2],
                "share": round(100.0 * row[1] / total, 1) if total else None,
            }
            for row in rows
        ],
    }
    print("COUNTRY_JSON_START")
    print(json.dumps(out, indent=1))
    print("COUNTRY_JSON_END")


if __name__ == "__main__":
    main()
