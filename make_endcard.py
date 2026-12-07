"""Draw the end card that closes every Short.

The channel drives viewers to the free coaching app, so the last frame says it
in the same hand as everything else: paper white, thick black line, one red
accent. Arabic is shaped through Pillow's Raqm path (direction="rtl"), which
needs an Arabic font - Noto Kufi Arabic, kept in assets/fonts.

This script produces assets/endcard_ar.png once; the live card is the English
one drawn by make_endcard_en.py into assets/endcard.png. the daily run only composites the
PNG, so a missing Arabic library on the runner can never ship a broken card.

    python make_endcard.py
"""

from __future__ import annotations

import os

from PIL import Image, ImageDraw, ImageFont, features

SIZE = (1080, 1920)
INK = (18, 18, 18)
ACCENT = (214, 40, 40)
PAPER = (255, 255, 255)
LATIN = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
ARABIC = "assets/fonts/NotoKufiArabic.ttf"
OUT = "assets/endcard_ar.png"

LINK = "tinyurl.com/coach-mohannad"
LINE_ONE = "تابع مجانًا"
LINE_TWO = "من اللينك في الوصف"
MARGIN = 90


def latin(px):
    for path in LATIN:
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            continue
    return ImageFont.load_default()


def arabic(px, weight=700):
    face = ImageFont.truetype(ARABIC, px)
    try:
        face.set_variation_by_axes([weight])
    except OSError:
        pass
    return face


def fit(draw, text, make, px, limit=SIZE[0] - 2 * MARGIN, rtl=False):
    """Largest type size at or below px that fits the width."""
    while px > 24:
        face = make(px)
        width = draw.textlength(text, font=face, direction="rtl", language="ar") if rtl else draw.textlength(text, font=face)
        if width <= limit:
            return face, width
        px -= 4
    face = make(24)
    return face, draw.textlength(text, font=face)


def centred(draw, y, text, face, width, fill=INK, rtl=False):
    x = (SIZE[0] - width) / 2
    if rtl:
        draw.text((x, y), text, font=face, fill=fill, direction="rtl", language="ar")
    else:
        draw.text((x, y), text, font=face, fill=fill)
    return y + face.size * 1.55


def main():
    if not features.check("raqm"):
        raise SystemExit("Pillow was built without Raqm: Arabic would render unjoined, refusing to draw.")

    img = Image.new("RGB", SIZE, PAPER)
    d = ImageDraw.Draw(img)

    face, width = fit(d, LINE_ONE, arabic, 150, rtl=True)
    y = centred(d, 540, LINE_ONE, face, width, rtl=True)

    face, width = fit(d, LINE_TWO, arabic, 84, rtl=True)
    y = centred(d, y + 26, LINE_TWO, face, width, rtl=True)

    top, bottom = y + 70, y + 280
    d.line([(SIZE[0] / 2, top), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)
    d.line([(SIZE[0] / 2 - 62, bottom - 74), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)
    d.line([(SIZE[0] / 2 + 62, bottom - 74), (SIZE[0] / 2, bottom)], fill=ACCENT, width=22)

    face, width = fit(d, LINK, latin, 66)
    y = centred(d, bottom + 80, LINK, face, width, ACCENT)

    face, width = fit(d, "Free program - link in description", latin, 44)
    centred(d, y + 18, "Free program - link in description", face, width)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT)
    print("wrote", OUT, SIZE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
