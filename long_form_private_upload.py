"""Manual YouTube upload helper. Privacy is intentionally hard-coded to PRIVATE."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any


def build_youtube_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    required = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing YouTube OAuth secrets: " + ", ".join(missing))
    credentials = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def _reported_privacy(response: Any) -> str:
    """The privacy the API says the video has, or an empty string.

    Never invent a value here. A live upload requested private, the insert
    response carried no status block, and this helper's old default of
    "private" reported success while the video was actually public.
    """
    status = (response or {}).get("status") or {}
    return str(status.get("privacyStatus") or "")


def upload_private(video_path: str | Path, title: str, description: str = "") -> Any:
    from googleapiclient.http import MediaFileUpload

    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(path)
    service = build_youtube_service()
    request = service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {"title": title[:100], "description": description[:5000], "categoryId": "26"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
        },
        media_body=MediaFileUpload(str(path), mimetype="video/mp4", resumable=True),
    )
    response = request.execute()
    video_id = response.get("id")
    if not video_id:
        raise RuntimeError("YouTube upload returned no video ID.")

    # The insert alone was not enough in practice: say it a second time through
    # the status endpoint and believe only what the API reports back.
    updated = service.videos().update(
        part="status",
        body={
            "id": video_id,
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
        },
    ).execute()
    reported = _reported_privacy(updated) or _reported_privacy(response)
    if reported != "private":
        raise RuntimeError(
            f"Uploaded {video_id} but YouTube reports privacy "
            f"{reported or 'unknown'}; it is NOT confirmed private. "
            "Set it to private in Studio before doing anything else."
        )
    return {"id": video_id, "privacyStatus": reported}


def main() -> int:
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Upload a long video as PRIVATE only.")
    parser.add_argument("--video", default="output/long_video/final_long.mp4")
    parser.add_argument("--script", required=True)
    parser.add_argument(
        "--title",
        default="",
        help="Optional title override; YouTube caps titles at 100 characters.",
    )
    args = parser.parse_args()
    try:
        script = json.loads(Path(args.script).read_text(encoding="utf-8"))
        title = args.title.strip() or str(
            script.get("title") or script.get("topic") or "FitFuel video"
        )
        result = upload_private(args.video, title, str(script.get("description") or ""))
        print(json.dumps(result))
        return 0
    except Exception as exc:
        print(f"Private upload failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
