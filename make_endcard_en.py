"""Draw the English end card that closes every Short.

The channel drives viewers to the free coaching app, so the last frame says it
in the same hand as everything else: paper white, thick black line, one red
accent. English card for the English videos; the Arabic original stays in
make_endcard.py (output assets/endcard_ar.png) in case it is wanted again.

This script produces assets/endcard.png once; the daily run only composites the
PNG, so a missing font on the runner can never ship a broken card.

    python make_endcard_en.py
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont

SIZE = (1080, 1920)
INK = (18, 18, 18)
ACCENT = (214, 40, 40)
PAPER = (255, 255, 255)
LATIN = [
    "assets/fonts/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
OUT = "assets/endcard.png"

LINK = "tinyurl.com/coach-mohannad"
LINE_ONE = "Follow for free"
LINE_TWO = "Tap the link on our channel"
LINE_THREE = "Free training program + weekly check-ins"
MARGIN = 90


def latin(px):
    for path in LATIN:
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            continue
    return ImageFont.load_default()


def fit(draw, text, px, limit=SIZE[0] - 2 * MARGIN):
    """Largest type size at or below px that fits the width."""
    while px > 24:
        face = latin(px)
        width = draw.textlength(text, font=face)
        if width <= limit:
            return face, width
        px -= 4
    face = latin(24)
    return face, draw.textlength(text, font=face)


def centred(draw, y, text, face, width, fill=INK):
    draw.text(((SIZE[0] - width) / 2, y), text, font=face, fill=fill)
    return y + face.size * 1.55


def main():
    img = Image.new("RGB", SIZE, PAPER)
    d = ImageDraw.Draw(img)

    face, width = fit(d, LINE_ONE, 150)
    y = centred(d, 540, LINE_ONE, face, width)

    face, width = fit(d, LINE_TWO, 84)
    y = centred(d, y + 26, LINE_TWO, face, width)

    top, bottom = y + 70, y + 280
    d.line([(SIZE[0] / 2, top), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)
    d.line([(SIZE[0] / 2 - 62, bottom - 74), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)
    d.line([(SIZE[0] / 2 + 62, bottom - 74), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)

    face, width = fit(d, LINK, 66)
    y = centred(d, bottom + 80, LINK, face, width, ACCENT)

    face, width = fit(d, LINE_THREE, 44)
    centred(d, y + 18, LINE_THREE, face, width)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT)
    print("wrote", OUT, SIZE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
