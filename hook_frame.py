"""The opening hook frame: the video's own contrast, drawn side by side.

The approved hook rule says the two things named in `hook_contrast` must be
visible in the drawing, not only in the caption. This module draws them: two
panels on the paper background, left is the thing that worked, right is the one
that did not, in the same thick black line with red accents as the stickman
library. Every frame is built from that video's own two phrases; there is no
stored drawing and no stock footage.

Nothing here talks to the network or to a model: it is Pillow and ffmpeg, a few
hundred milliseconds per video, so it does not slow the daily run.

    render_hook_png("clean pipe", "clogged pipe", "hook.png")
    render_hook_clip("clean pipe", "clogged pipe", 4.2, "scene_1.mp4")
"""

from __future__ import annotations

import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

SIZE = (1080, 1920)
INK = (18, 18, 18)
ACCENT = (214, 40, 40)
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

# Where the two drawings sit. The top of the frame stays clear because the hook
# line is burned in there as large on-screen text, and the bottom stays clear
# for the word captions.
TOP = 760
BOTTOM = 1230
LEFT_X = 290
RIGHT_X = 790
PANEL = 420


class _Scaler:
    """Draw the same primitives larger, about a panel centre."""

    def __init__(self, d, cx, cy, k):
        self.d, self.cx, self.cy, self.k = d, cx, cy, k

    def _pt(self, x, y):
        return self.cx + (x - self.cx) * self.k, self.cy + (y - self.cy) * self.k

    def _pts(self, xy):
        return [self._pt(x, y) for x, y in xy]

    def _box(self, box):
        x0, y0, x1, y1 = box
        (x0, y0), (x1, y1) = self._pt(x0, y0), self._pt(x1, y1)
        return [x0, y0, x1, y1]

    def line(self, xy, fill=None, width=1, joint=None):
        self.d.line(self._pts(xy), fill=fill, width=max(1, int(width * self.k)))

    def ellipse(self, box, fill=None, outline=None, width=1):
        self.d.ellipse(self._box(box), fill=fill, outline=outline,
                       width=max(1, int(width * self.k)))

    def rounded_rectangle(self, box, radius=0, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(self._box(box), radius=int(radius * self.k), fill=fill,
                                 outline=outline, width=max(1, int(width * self.k)))

    def rectangle(self, box, fill=None, outline=None, width=1):
        self.d.rectangle(self._box(box), fill=fill, outline=outline,
                         width=max(1, int(width * self.k)))

    def polygon(self, xy, fill=None, outline=None):
        self.d.polygon(self._pts(xy), fill=fill, outline=outline)


def _font(px):
    for path in FONTS:
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(draw, text, font, maxw):
    words = str(text).split()
    lines, line = [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= maxw or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _stroke(d, pts, width=12, color=INK, joint=True):
    d.line(pts, fill=color, width=width)
    if joint:
        for x, y in pts:
            r = width // 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _circle(d, cx, cy, r, width=12, color=INK):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)


def _box(d, cx, cy, w, h, width=12, color=INK, radius=18):
    d.rounded_rectangle(
        [cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2],
        radius=radius,
        outline=color,
        width=width,
    )


def _cross(d, cx, cy, r=52, width=14, color=ACCENT):
    _stroke(d, [(cx - r, cy - r), (cx + r, cy + r)], width, color)
    _stroke(d, [(cx - r, cy + r), (cx + r, cy - r)], width, color)


def _flow(d, cx, cy, r=58, color=ACCENT):
    """Three short arrows: this one is moving."""
    for i, dx in enumerate((-r, 0, r)):
        x = cx + dx
        _stroke(d, [(x - 26, cy), (x + 22, cy)], 11, color)
        _stroke(d, [(x + 6, cy - 16), (x + 22, cy), (x + 6, cy + 16)], 11, color)


def _spark(d, cx, cy, r=60, color=ACCENT):
    for dx, dy in ((-r, -r), (r, -r), (-r, r), (r, r)):
        _stroke(d, [(cx + dx * 0.55, cy + dy * 0.55), (cx + dx, cy + dy)], 10, color)


# ---- primitives: each draws the same object twice, working and not working ----

def _pipe(d, cx, cy, ok):
    y = cy
    _stroke(d, [(cx - 150, y - 60), (cx + 150, y - 60)], 12)
    _stroke(d, [(cx - 150, y + 60), (cx + 150, y + 60)], 12)
    for x in (-150, 150):
        _stroke(d, [(cx + x, y - 60), (cx + x, y + 60)], 12)
    if ok:
        _flow(d, cx, y, 60)
    else:
        d.ellipse([cx - 46, y - 46, cx + 46, y + 46], fill=ACCENT)
        for x in (-20, 0, 20):
            _stroke(d, [(cx + x, y - 74), (cx + x, y - 56)], 9, INK)


def _cup(d, cx, cy, ok):
    _stroke(d, [(cx - 90, cy - 90), (cx + 90, cy - 90)], 12)
    _stroke(d, [(cx - 90, cy - 90), (cx - 60, cy + 90)], 12)
    _stroke(d, [(cx + 90, cy - 90), (cx + 60, cy + 90)], 12)
    _stroke(d, [(cx - 60, cy + 90), (cx + 60, cy + 90)], 12)
    if ok:
        d.polygon(
            [(cx - 84, cy - 10), (cx + 84, cy - 10), (cx + 66, cy + 84), (cx - 66, cy + 84)],
            fill=ACCENT,
        )
    else:
        _cross(d, cx, cy + 40, 40)


def _car(d, cx, cy, ok):
    _box(d, cx, cy - 10, 260, 100)
    _stroke(d, [(cx - 90, cy - 60), (cx - 50, cy - 120), (cx + 60, cy - 120), (cx + 100, cy - 60)], 12)
    for x in (-80, 80):
        _circle(d, cx + x, cy + 52, 40)
    if ok:
        _spark(d, cx + 130, cy - 60, 46)
    else:
        _cross(d, cx, cy - 10, 46)


def _plant(d, cx, cy, ok):
    _stroke(d, [(cx - 80, cy + 120), (cx + 80, cy + 120)], 12)
    _stroke(d, [(cx - 80, cy + 120), (cx - 60, cy + 10)], 12)
    _stroke(d, [(cx + 80, cy + 120), (cx + 60, cy + 10)], 12)
    _stroke(d, [(cx - 60, cy + 10), (cx + 60, cy + 10)], 12)
    if ok:
        _stroke(d, [(cx, cy + 10), (cx, cy - 110)], 12)
        d.ellipse([cx - 70, cy - 150, cx - 6, cy - 90], outline=ACCENT, width=11)
        d.ellipse([cx + 6, cy - 160, cx + 70, cy - 100], outline=ACCENT, width=11)
    else:
        _stroke(d, [(cx, cy + 10), (cx + 30, cy - 70)], 12)
        _stroke(d, [(cx + 30, cy - 70), (cx + 70, cy - 40)], 12)


def _battery(d, cx, cy, ok):
    _box(d, cx, cy, 150, 220)
    _stroke(d, [(cx - 30, cy - 110), (cx - 30, cy - 140)], 14)
    _stroke(d, [(cx + 30, cy - 110), (cx + 30, cy - 140)], 14)
    _stroke(d, [(cx - 30, cy - 140), (cx + 30, cy - 140)], 14)
    if ok:
        d.rectangle([cx - 55, cy - 60, cx + 55, cy + 90], fill=ACCENT)
    else:
        _cross(d, cx, cy + 20, 44)


def _tank(d, cx, cy, ok):
    _box(d, cx, cy, 200, 220, radius=26)
    if ok:
        d.rectangle([cx - 86, cy - 20, cx + 86, cy + 96], fill=ACCENT)
        _stroke(d, [(cx, cy - 60), (cx, cy - 30)], 10)
    else:
        _stroke(d, [(cx - 86, cy + 80), (cx + 86, cy + 80)], 10, ACCENT)
        _cross(d, cx, cy - 20, 40)


def _sponge(d, cx, cy, ok):
    _box(d, cx, cy, 240, 150, radius=30)
    for dx, dy in ((-60, -30), (-10, 10), (40, -20), (70, 30), (-40, 40)):
        _circle(d, cx + dx, cy + dy, 14, 8)
    if ok:
        for i in range(3):
            _stroke(d, [(cx - 90 + i * 40, cy + 76), (cx - 90 + i * 40, cy + 116)], 9, ACCENT)
    else:
        _cross(d, cx, cy, 44)


def _tire(d, cx, cy, ok):
    _circle(d, cx, cy, 110, 14)
    _circle(d, cx, cy, 44, 12)
    if ok:
        for i in range(8):
            import math

            a = i * math.pi / 4
            _stroke(
                d,
                [(cx + 44 * math.cos(a), cy + 44 * math.sin(a)),
                 (cx + 110 * math.cos(a), cy + 110 * math.sin(a))],
                10,
            )
    else:
        _stroke(d, [(cx - 110, cy + 120), (cx + 110, cy + 120)], 10)
        _cross(d, cx, cy + 40, 40)


def _candle(d, cx, cy, ok):
    _box(d, cx, cy + 30, 110, 200, radius=10)
    _stroke(d, [(cx, cy - 70), (cx, cy - 40)], 10)
    if ok:
        d.polygon([(cx - 34, cy - 80), (cx, cy - 190), (cx + 34, cy - 80)], fill=ACCENT)
    else:
        _stroke(d, [(cx - 26, cy - 96), (cx + 26, cy - 96)], 10)


def _phone(d, cx, cy, ok):
    _box(d, cx, cy, 150, 260, radius=24)
    _stroke(d, [(cx - 34, cy + 106), (cx + 34, cy + 106)], 10)
    if ok:
        d.rectangle([cx - 44, cy - 40, cx + 44, cy + 60], fill=ACCENT)
    else:
        _cross(d, cx, cy + 10, 40)


def _generic(d, cx, cy, ok):
    """Fallback: a beaker with a level line, still two panels, still no stock."""
    _stroke(d, [(cx - 90, cy - 110), (cx - 90, cy + 110)], 12)
    _stroke(d, [(cx + 90, cy - 110), (cx + 90, cy + 110)], 12)
    _stroke(d, [(cx - 90, cy + 110), (cx + 90, cy + 110)], 12)
    _stroke(d, [(cx - 90, cy - 110), (cx - 40, cy - 110)], 12)
    _stroke(d, [(cx + 90, cy - 110), (cx + 40, cy - 110)], 12)
    if ok:
        d.rectangle([cx - 80, cy + 10, cx + 80, cy + 100], fill=ACCENT)
    else:
        _stroke(d, [(cx - 80, cy + 100), (cx + 80, cy + 100)], 10, ACCENT)
        _cross(d, cx, cy, 36)


PRIMITIVES = (
    (("pipe", "tube", "hose", "drain", "plumb"), _pipe),
    (("cup", "glass", "mug", "bottle", "jug", "can", "jar"), _cup),
    (("car", "engine", "motor", "truck", "bike"), _car),
    (("plant", "leaf", "tree", "flower", "grass"), _plant),
    (("battery", "charger", "phone", "charge"), _battery),
    (("tank", "bucket", "barrel", "silo", "pool", "basin"), _tank),
    (("sponge", "towel", "cloth", "rag"), _sponge),
    (("tire", "tyre", "wheel", "balloon"), _tire),
    (("candle", "lamp", "bulb", "fire", "light"), _candle),
    (("screen", "app", "text", "message"), _phone),
)


def primitive_for(phrase):
    """Whole words only: "street" must not match the tree primitive."""
    low = str(phrase or "").lower()
    for words, fn in PRIMITIVES:
        for word in words:
            if re.search(r"\b%s\b" % re.escape(word), low):
                return fn
    return _generic


def _panel(d, cx, phrase, ok, font):
    fn = primitive_for(phrase)
    cy = (TOP + BOTTOM) // 2 - 30
    fn(_Scaler(d, cx, cy, 1.45), cx, cy, ok)
    lines = _wrap(d, phrase, font, PANEL)
    y = BOTTOM + 40
    for line in lines[:2]:
        w = d.textlength(line, font=font)
        d.text((cx - w / 2, y), line, font=font, fill=INK)
        y += 50


def render_hook_png(first, second, out_path, size=SIZE):
    """Draw the two named things side by side on the paper background."""
    img = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(img)
    font = _font(46)

    _stroke(d, [(size[0] // 2, TOP), (size[0] // 2, BOTTOM + 110)], 8)
    _panel(d, LEFT_X, first, True, font)
    _panel(d, RIGHT_X, second, False, font)

    img.save(out_path)
    return out_path


def render_hook_clip(first, second, duration, out_path, fps=30, size=SIZE):
    """Wrap the frame in a clip with the same spec as a stickman scene clip."""
    png = out_path + ".png"
    render_hook_png(first, second, png, size)
    frame = Image.open(png).convert("RGB").tobytes()
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", "%dx%d" % size, "-r", str(fps), "-i", "-",
        "-frames:v", str(max(1, int(round(duration * fps)))),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = max(1, int(round(duration * fps)))
    for _ in range(n):
        proc.stdin.write(frame)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return out_path


if __name__ == "__main__":
    a, b, out = sys.argv[1], sys.argv[2], sys.argv[3]
    print(render_hook_png(a, b, out))
