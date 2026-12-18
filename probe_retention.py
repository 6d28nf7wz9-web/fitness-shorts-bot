"""Read-only probe: when does the audience-retention report return buckets?"""
import json
import os
from datetime import date, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

# video_id -> upload date
PROBES = {
    "hmIo96CJLIg": "2026-12-08",
    "U3lXD-uh1po": "2026-12-09",
    "370Yp-jf6y8": "2026-12-09",
    "UHTBuDUWvtQ": "2026-12-10",
    "iv4bfhqUIHc": "2026-12-07",
    "gHl9vWJiinI": "2026-11-08",
}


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

    def d(s, n):
        y, m, dd = (int(x) for x in s.split("-"))
        return (date(y, m, dd) + timedelta(days=n)).isoformat()

    out = {}
    for vid, up in PROBES.items():
        row = {}
        for label, (start, end) in {
            "7day": (up, d(up, 6)),
            "lifetime": (up, "2026-12-16"),
            "ytd": ("2026-11-01", "2026-12-16"),
        }.items():
            try:
                r = ya.reports().query(
                    ids="channel==MINE",
                    startDate=start,
                    endDate=end,
                    dimensions="elapsedVideoTimeRatio",
                    metrics="audienceWatchRatio",
                    filters="video==%s" % vid,
                ).execute()
                rows = r.get("rows") or []
                row[label] = {
                    "buckets": len(rows),
                    "first": rows[0] if rows else None,
                    "at_0.05": next(
                        (x for x in rows if abs(float(x[0]) - 0.05) < 1e-9), None
                    ),
                    "at_0.15": next(
                        (x for x in rows if abs(float(x[0]) - 0.15) < 1e-9), None
                    ),
                }
            except Exception as exc:  # noqa: BLE001
                body = getattr(exc, "content", b"")
                row[label] = {
                    "error": body.decode("utf-8", "replace")[:200]
                    if body
                    else str(exc)[:200]
                }
        out[vid] = row

    print("PROBE_JSON_START")
    print(json.dumps(out, indent=1))
    print("PROBE_JSON_END")


if __name__ == "__main__":
    main()
