
import json
import os
import socket
import time
from datetime import datetime, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from gen_script import mark_used
from upload_guards import (already_published, duplicate_upload, look_clearance_reason,
                           look_fallback_reason, publish_ref_refusal, record_hash)

import endcard

from review_gate import script_hash

FINAL = "output/final.mp4"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    # videos.update and commentThreads.insert need this. google-auth sends the
    # scope list on every refresh, so leaving it out here narrows the access
    # token even when the refresh token was consented with it: that is why the
    # pinned comment and the tracked-link description patch failed with
    # "insufficient authentication scopes" on 12, 26 and 27 Dec.
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

# Network-level failures that are safe to retry on a resumable upload.
TRANSIENT_ERRORS = (ConnectionError, TimeoutError, socket.timeout, socket.gaierror)
RETRYABLE_STATUS = (429, 500, 502, 503, 504)
MAX_UPLOAD_RETRIES = 6

PRIVACY = os.getenv("UPLOAD_PRIVACY", "private")
UPLOAD_LOG = "output/uploaded_videos.json"
PUBLISH_LOG = "output/publish_log.json"


def get_credentials():
    refresh = os.getenv("YT_REFRESH_TOKEN")

    if not refresh and os.path.exists("token.json"):
        with open("token.json", encoding="utf-8") as f:
            refresh = json.load(f)["refresh_token"]

    if not refresh:
        raise SystemExit("No refresh token found. Run auth.py first.")

    creds = Credentials(
        token=None,
        refresh_token=refresh,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )

    try:
        creds.refresh(Request())
    except Exception as e:
        raise SystemExit(
            "Login expired or invalid. Run auth.py again.\n" + str(e)[:200]
        )

    return creds


def set_thumbnail(youtube, video_id):
    """Upload a designed thumbnail when the run was given one.

    A frame grab of a vertical video is not a 16:9 thumbnail: at feed size the
    text is unreadable and the mascot is a strip in the middle of a black canvas.
    THUMBNAIL_FILE names a 1280x720 image built for the feed; without it nothing
    changes and YouTube picks its own frame.
    """
    path = os.getenv("THUMBNAIL_FILE", "").strip()
    if not path:
        print("THUMBNAIL: none given; YouTube will pick its own frame.")
        return
    if not os.path.exists(path):
        print(f"THUMBNAIL: {path} does not exist; YouTube will pick its own frame.")
        return
    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload(path, mimetype="image/jpeg"),
        ).execute()
        print(f"THUMBNAIL: set from {path}")
    except Exception as error:  # a thumbnail failure must not undo a good upload
        print(f"THUMBNAIL: set failed ({error}); the video is up without it.")


def save_upload(video_id, script, digest=None):
    os.makedirs("output", exist_ok=True)

    try:
        with open(UPLOAD_LOG, encoding="utf-8") as f:
            records = json.load(f)
        if not isinstance(records, list):
            records = []
    except (FileNotFoundError, json.JSONDecodeError):
        records = []

    if any(item.get("video_id") == video_id for item in records):
        print("Video already exists in upload history.")
        return

    built = script_hash(script)
    records.append({
        "video_id": video_id,
        "script_hash": digest or built,
        # The hash of the file as it was actually built. It is the cleared hash
        # unless something changed the script after the queue step; keeping both
        # makes that visible instead of leaving an approval looking waiting.
        "built_script_hash": built,
        "title": script.get("title", ""),
        "topic": script.get("topic", ""),
        "series": script.get("series", "Unclassified"),
        "episode_number": script.get("episode_number"),
        "episode_topic": script.get("episode_topic", ""),
        "hook": (script.get("scenes") or [{}])[0].get("narration", ""),
        "script_word_count": sum(len(str(scene.get("narration", "")).split()) for scene in script.get("scenes", [])),
        "scene_count": len(script.get("scenes", [])),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "privacy": PRIVACY,
        "status": "uploaded",
    })

    with open(UPLOAD_LOG, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"Saved upload record: {video_id}")


def log_publish(video_id):
    """Record the upload in the per-day log that publish_guard.py counts."""
    try:
        with open(PUBLISH_LOG, encoding="utf-8") as f:
            entries = json.load(f)
        if not isinstance(entries, list):
            entries = []
    except (FileNotFoundError, json.JSONDecodeError):
        entries = []

    entries.append({
        "date": datetime.now(timezone.utc).date().isoformat(),
        "video_id": video_id,
        "at": datetime.now(timezone.utc).isoformat(),
    })

    with open(PUBLISH_LOG, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

    print(f"Recorded publish in {PUBLISH_LOG}")



def apply_funnel(youtube, video_id, script):
    """Put the tracked offer link into the description and the pinned comment.

    The link carries the video's own id, which only exists after the insert, so
    the description is written once at upload and patched here. A comment needs
    the force-ssl scope, which the token does not have yet, so a failure here is
    logged and the description change stands: the link still gets into the
    description either way.
    """
    import endcard

    current = script.get("description") or ""
    wanted = endcard.funnel_description(current, video_id)
    if wanted != current:
        try:
            youtube.videos().update(
                part="snippet",
                body={
                    "id": video_id,
                    "snippet": {
                        "title": script["title"],
                        "description": wanted,
                        "categoryId": "17",
                        "defaultLanguage": "en",
                        "defaultAudioLanguage": "en",
                    },
                },
            ).execute()
            print("Description now carries the tracked link for %s" % video_id)
        except Exception as exc:  # noqa: BLE001 - the upload must not fail here
            # The token carries upload but not videos.update (403 insufficient
            # scopes on 2026-12-12), so this edit falls to Studio until the
            # token is re-consented with the youtube scope.
            print("Description not patched for %s: %s" % (video_id, str(exc)[:160]))

    comment = "Train with me: %s" % endcard.tracked_link("pinned", video_id)
    try:
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": comment}},
                }
            },
        ).execute()
        print("Pinned-comment text posted for %s (pin it in Studio: the API cannot pin)" % video_id)
    except Exception as exc:  # noqa: BLE001 - never fail an upload over a comment
        print("Comment not posted for %s: %s" % (video_id, str(exc)[:200]))


def main():
    with open("output/script.json", encoding="utf-8") as f:
        script = json.load(f)

    # The hash of the episode a person cleared, not of the file as it was built.
    digest, built, drift = record_hash(script)
    if drift:
        print("SCRIPT DRIFT: the cleared script is %s but output/script.json hashes %s; "
              "recording the cleared hash so the approval is marked uploaded."
              % (digest, built))
    else:
        print("SCRIPT HASH: %s" % digest)

    # Credit the footage providers/contributors actually used in this render.
    try:
        with open("output/clips_info.json", encoding="utf-8") as f:
            clip_data = json.load(f)
        providers, creators = set(), set()
        anatomy_used = any(scene.get("source") == "anatomy" for scene in clip_data if isinstance(scene, dict)) if isinstance(clip_data, list) else False
        for scene in clip_data if isinstance(clip_data, list) else []:
            for clip in scene.get("clips", []):
                asset_id = str(clip.get("pixabay_id", ""))
                page = str(clip.get("page", ""))
                author = str(clip.get("author", "")).strip()
                if asset_id.startswith("pexels:"):
                    providers.add("Pexels")
                    if author and page:
                        creators.add(f"{author} ({page})")
                elif asset_id.startswith("coverr:"):
                    providers.add("Coverr")
                    if author and page:
                        creators.add(f"{author} on Coverr ({page})")
                elif asset_id.startswith("nasa:"):
                    providers.add("NASA")
                elif asset_id.startswith("mixkit:"):
                    providers.add("Mixkit")
                    if author: creators.add(author)
                elif asset_id.startswith("videvo:"):
                    providers.add("Videvo")
                    if author: creators.add(author)
        if providers:
            attribution = "Stock footage sources: " + ", ".join(sorted(providers)) + "."
            if "Coverr" in providers:
                attribution += "\nCoverr stock footage: https://coverr.co/"
            if creators:
                attribution += "\nContributors/assets: " + "; ".join(sorted(creators)[:8])
            script["description"] = script.get("description", "").rstrip() + "\n\n" + attribution
        if anatomy_used:
            script["description"] = script.get("description", "").rstrip() + "\n\n3D anatomy: BodyParts3D, (c) The Database Center for Life Science, licensed under CC Attribution 4.0 International"
    except (OSError, ValueError, TypeError):
        pass

    # Preview mode must never initialize YouTube credentials or upload anything.
    script["description"] = endcard.with_description(script.get("description", ""))
    print("Description as it will be uploaded:\n" + script["description"])

    if os.getenv("SKIP_UPLOAD", "").strip().lower() in {"1", "true", "yes"}:
        if not os.path.isfile(FINAL) or os.path.getsize(FINAL) < 10000:
            raise SystemExit(f"Preview video is missing or invalid: {FINAL}")
        print(f"SKIP_UPLOAD is enabled: validated {FINAL}; no YouTube client created.")
        return

    refusal = publish_ref_refusal(os.getenv("GITHUB_REF", ""))
    if refusal:
        raise SystemExit(refusal)

    repeat = already_published(script, digest=digest)
    if repeat:
        raise SystemExit(
            "REFUSING TO UPLOAD: script %s is already on the channel as %s. "
            "An episode publishes once." % (digest, repeat)
        )

    youtube = build("youtube", "v3", credentials=get_credentials())

    # A cinematic slot that fell back is a paper render of a cinematic script.
    # Those held 13-20% of viewers on 2026-12-07 against 42% the day before, so
    # the slot is skipped instead of publishing something the test cannot use.
    fallback = look_fallback_reason()
    if fallback:
        print(f"SKIP UPLOAD: {fallback}.")
        print("Nothing was published for this slot.")
        return

    clearance = look_clearance_reason()
    if clearance:
        print(f"SKIP UPLOAD: {clearance}.")
        print("Nothing was published for this slot.")
        return

    duplicate = duplicate_upload(youtube, script.get("title", ""))
    if duplicate:
        print(f"SKIP UPLOAD: '{script.get('title')}' is already on the channel as {duplicate}.")
        print("The same topic is never published twice; the slot is skipped instead.")
        return

    tags = [
        str(t).lstrip("#")
        for t in script.get("hashtags", [])
    ][:10]

    body = {
        "snippet": {
            "title": script["title"],
            "description": script["description"],
            "tags": tags,
            "categoryId": "17",
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": PRIVACY,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        FINAL,
        mimetype="video/mp4",
        chunksize=-1,
        resumable=True,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    print(f"Uploading '{script['title']}' as {PRIVACY}...")

    response, retries = None, 0

    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as e:
            if e.resp.status in RETRYABLE_STATUS and retries < MAX_UPLOAD_RETRIES:
                retries += 1
                print(f"Server error {e.resp.status}, retry {retries}/{MAX_UPLOAD_RETRIES}")
                time.sleep(min(2 ** retries, 60))
                continue
            raise
        except TRANSIENT_ERRORS as e:
            # A dropped connection must not cost the whole 20-minute render.
            if retries < MAX_UPLOAD_RETRIES:
                retries += 1
                print(f"Network error {type(e).__name__}, retry {retries}/{MAX_UPLOAD_RETRIES}")
                time.sleep(min(2 ** retries, 60))
                continue
            raise

    video_id = response["id"]

    set_thumbnail(youtube, video_id)
    apply_funnel(youtube, video_id, script)

    save_upload(video_id, script, digest)
    log_publish(video_id)
    mark_used(script["topic"])

    print("\nUploaded successfully!")
    print("Watch:  https://www.youtube.com/watch?v=" + video_id)
    print("Studio: https://studio.youtube.com/video/" + video_id + "/edit")
    print("History: " + UPLOAD_LOG)


if __name__ == "__main__":
    main()