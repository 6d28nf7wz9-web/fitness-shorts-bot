"""The closing call to action: one card, appended to every Short.

The card is a checked-in PNG (assets/endcard.png) drawn by make_endcard_en.py
(the Arabic original is kept in make_endcard.py, output assets/endcard_ar.png),
so the daily run needs no font on the runner - it only loops the image into a
short clip. If the asset is missing the run carries on without a card rather
than failing the video.
"""

from __future__ import annotations

import os
import subprocess

ASSET = "assets/endcard.png"
LINK = "https://tinyurl.com/coach-mohannad"

# Long enough to read the two lines, short enough not to cost watch time.
SECONDS = 1.6

# English only: the channel and the app are English.
DESCRIPTION_LINES = f"Free training program and weekly check-ins: {LINK}"

# The owner's funnel, 2026-12-12. The tracked link is per video: every load is
# logged by the redirect, so a wrong video id shows up as a bad row rather than
# a lost click. The free-program link stays below it because the paid profile
# has no reviews yet, so it is not the only door.
TRACKED = ("https://script.google.com/macros/s/"
           "AKfycbzVKvc9bARfmX7elWTEQ_AxC6Xhoi9KIBJAltbVUiscEgAtP3RUEd9a0QCWo5tKeXQXNA/exec")
KOCHI_PROFILE = "https://www.kochi.fit/trainers/mohannad-tarek-hosny-abdelrahman"


def tracked_link(ref, video_id):
    return "%s?ref=%s&src=%s" % (TRACKED, ref, video_id)


def funnel_description(text, video_id):
    """Tracked offer line, then the free-program line, then the rest.

    Idempotent: existing tracked and free lines are dropped before the two are
    put back at the top, so running it twice changes nothing.
    """
    kept = [
        line for line in str(text or "").splitlines()
        if TRACKED not in line and LINK not in line
    ]
    body = "\n".join(kept).strip()
    head = "Train with me: %s\nFree training program and weekly check-ins: %s" % (
        tracked_link("desc", video_id), LINK)
    return head + ("\n\n" + body if body else "")


def enabled():
    return os.getenv("CTA_ENDCARD", "1").strip().lower() not in {"0", "false", "no", "off"}


def build(out_path="output/endcard.mp4", seconds=SECONDS):
    """Loop the card into a clip with the same spec as a scene clip."""
    if not enabled() or not os.path.isfile(ASSET):
        return None
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-loop", "1", "-i", ASSET,
        "-t", str(seconds),
        "-r", "30", "-s", "1080x1920", "-pix_fmt", "yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        out_path,
    ]
    subprocess.run(cmd, check=True)
    if not os.path.isfile(out_path) or os.path.getsize(out_path) < 10000:
        return None
    return out_path


def with_description(text):
    """Put the call to action at the top of the description."""
    body = (text or "").strip()
    if LINK in body:
        return body
    return (DESCRIPTION_LINES + ("\n\n" + body if body else "")).strip()
