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

# Arabic first, then the same offer in English for viewers who do not read it.
DESCRIPTION_LINES = (
    f"برنامجك مجانًا: {LINK}\n"
    f"Free training program and weekly check-ins: {LINK}"
)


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
