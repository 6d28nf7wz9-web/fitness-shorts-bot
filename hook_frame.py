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

import math
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

SIZE = (1080, 1920)
INK = (18, 18, 18)
ACCENT = (214, 40, 40)
PAPER = (255, 255, 255)
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

# The stickman library draws at 940 px wide with roughly a 14 px line; this
# frame is 1080 wide, so the same hand is a 16 px line with round joints.
LINE = 16
DETAIL = 11

# Drawing band. The hook line is burned in above it and word captions below it.
TOP = 780
BOTTOM = 1240
LEFT_X = 288
RIGHT_X = 792
PANEL = 430
MID_Y = (TOP + BOTTOM) // 2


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


# ---------------------------------------------------------------- pen helpers

def _stroke(d, pts, width=LINE, color=INK):
    d.line(pts, fill=color, width=width, joint="curve")
    r = width // 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _poly(d, pts, width=LINE, color=INK, fill=None):
    d.polygon(pts, fill=fill)
    d.line(list(pts) + [pts[0]], fill=color, width=width, joint="curve")
    r = width // 2
    for x, y in pts:
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def _circle(d, cx, cy, r, width=LINE, color=INK, fill=None):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width, fill=fill)


def _box(d, cx, cy, w, h, width=LINE, color=INK, radius=16, fill=None):
    d.rounded_rectangle(
        [cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2],
        radius=radius, outline=color, width=width, fill=fill,
    )


def _arc(d, cx, cy, r, start, end, width=LINE, color=INK):
    d.arc([cx - r, cy - r, cx + r, cy + r], start, end, fill=color, width=width)


def _cross(d, cx, cy, r=54, width=15, color=ACCENT):
    _stroke(d, [(cx - r, cy - r), (cx + r, cy + r)], width, color)
    _stroke(d, [(cx - r, cy + r), (cx + r, cy - r)], width, color)


def _arrow(d, x0, y0, x1, y1, width=13, color=ACCENT):
    _stroke(d, [(x0, y0), (x1, y1)], width, color)
    a = math.atan2(y1 - y0, x1 - x0)
    for side in (0.6, -0.6):
        _stroke(
            d,
            [(x1, y1), (x1 - 26 * math.cos(a - side), y1 - 26 * math.sin(a - side))],
            width, color,
        )


def _burst(d, cx, cy, r=64, color=ACCENT, width=12):
    for i in range(8):
        a = i * math.pi / 4
        _stroke(
            d,
            [(cx + 0.55 * r * math.cos(a), cy + 0.55 * r * math.sin(a)),
             (cx + r * math.cos(a), cy + r * math.sin(a))],
            width, color,
        )


def _drip(d, cx, cy, n=3, color=ACCENT):
    for i in range(n):
        x = cx - 26 + i * 26
        _stroke(d, [(x, cy), (x, cy + 34)], 10, color)
        d.ellipse([x - 8, cy + 36, x + 8, cy + 52], fill=color)


def _leaf(d, x, y, length, width, angle_deg=90.0, color=INK):
    """A leaf growing from (x, y) along angle_deg (0 = right, 90 = up)."""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux
    tip = (x + ux * length, y + uy * length)
    bulge = (x + ux * length * 0.42, y + uy * length * 0.42)
    pts = [
        (x, y),
        (bulge[0] + px * width, bulge[1] + py * width),
        tip,
        (bulge[0] - px * width, bulge[1] - py * width),
    ]
    _poly(d, pts, DETAIL, color)


# ------------------------------------------------------- object primitives

def _pipe(d, cx, cy, ok):
    """An elbow pipe: up from the top, bend, out to the right."""
    x_in = cx - 110
    y_out = cy + 70
    _stroke(d, [(x_in, cy - 150), (x_in, cy + 30)], LINE)
    _arc(d, cx - 40, cy + 30, 70, 180, 360)
    _stroke(d, [(cx - 40, y_out), (cx + 150, y_out)], LINE)
    # flanges at both ends
    for (fx, fy, horiz) in ((x_in, cy - 150, False), (cx + 150, y_out, True)):
        if horiz:
            _stroke(d, [(fx, fy - 34), (fx, fy + 34)], LINE)
        else:
            _stroke(d, [(fx - 34, fy), (fx + 34, fy)], LINE)
    if ok:
        _arrow(d, cx - 30, y_out, cx + 60, y_out)
        _arrow(d, cx - 30, y_out - 6, cx + 20, y_out - 6)
        for i in range(2):
            _arrow(d, x_in, cy - 100 + i * 40, x_in, cy - 40 + i * 40)
    else:
        d.ellipse([cx - 40 - 34, y_out - 34, cx - 40 + 34, y_out + 34], fill=ACCENT)
        _stroke(d, [(cx + 4, y_out), (cx + 90, y_out)], 12, INK)
        _stroke(d, [(x_in, cy - 60), (x_in, cy - 20)], 12, INK)


def _cup(d, cx, cy, ok):
    """A mug with a handle."""
    _stroke(d, [(cx - 96, cy - 100), (cx + 96, cy - 100)], LINE)
    _stroke(d, [(cx - 96, cy - 100), (cx - 70, cy + 100)], LINE)
    _stroke(d, [(cx + 96, cy - 100), (cx + 70, cy + 100)], LINE)
    _stroke(d, [(cx - 70, cy + 100), (cx + 70, cy + 100)], LINE)
    _arc(d, cx + 108, cy - 10, 52, -80, 80)
    if ok:
        d.polygon(
            [(cx - 88, cy - 30), (cx + 88, cy - 30), (cx + 74, cy + 92), (cx - 74, cy + 92)],
            fill=ACCENT,
        )
        for i, x in enumerate((-40, 0, 40)):
            _stroke(d, [(cx + x, cy - 140 - i * 6), (cx + x, cy - 190 - i * 6)], 10, INK)
    else:
        _stroke(d, [(cx - 10, cy - 90), (cx + 6, cy - 10), (cx - 14, cy + 60)], 10, INK)
        _drip(d, cx, cy + 104, 2)


def _car(d, cx, cy, ok):
    """Side view of a small car."""
    body = [
        (cx - 200, cy + 40), (cx - 190, cy - 30), (cx - 80, cy - 40),
        (cx - 30, cy - 118), (cx + 90, cy - 118), (cx + 150, cy - 40),
        (cx + 196, cy - 20), (cx + 200, cy + 40),
    ]
    _poly(d, body, LINE, INK, PAPER)
    _stroke(d, [(cx - 150, cy - 40), (cx - 150, cy + 40)], DETAIL)
    _stroke(d, [(cx + 150, cy - 40), (cx + 150, cy + 40)], DETAIL)
    _stroke(d, [(cx - 30, cy - 118), (cx - 30, cy - 40)], DETAIL)
    for x in (-110, 110):
        _circle(d, cx + x, cy + 44, 46)
        _circle(d, cx + x, cy + 44, 14, DETAIL)
    if ok:
        _burst(d, cx + 236, cy - 40, 52)
        for i in range(3):
            _stroke(d, [(cx - 232, cy + 20 + i * 26), (cx - 186, cy + 20 + i * 26)], 10, ACCENT)
    else:
        _cross(d, cx + 130, cy - 30, 40)
        for i in range(3):
            d.ellipse([cx - 60 + i * 46, cy - 190 - i * 26, cx - 20 + i * 46, cy - 150 - i * 26],
                      outline=INK, width=9)


def _plant(d, cx, cy, ok):
    """Pot, stem and leaves. Negative angles point up."""
    _stroke(d, [(cx - 92, cy + 96), (cx + 92, cy + 96)], LINE)
    _stroke(d, [(cx - 92, cy + 96), (cx - 72, cy + 10)], LINE)
    _stroke(d, [(cx + 92, cy + 96), (cx + 72, cy + 10)], LINE)
    _stroke(d, [(cx - 72, cy + 10), (cx + 72, cy + 10)], LINE)
    if ok:
        _stroke(d, [(cx, cy + 10), (cx, cy - 170)], LINE)
        _leaf(d, cx, cy - 30, 100, 36, -158)
        _leaf(d, cx, cy - 70, 100, 36, -22)
        _leaf(d, cx, cy - 115, 92, 34, -148)
        _leaf(d, cx, cy - 158, 86, 32, -32)
        _burst(d, cx + 200, cy - 170, 40)
    else:
        _stroke(d, [(cx, cy + 10), (cx + 20, cy - 60)], LINE)
        _stroke(d, [(cx + 20, cy - 60), (cx + 58, cy - 84)], LINE)
        _leaf(d, cx + 20, cy - 60, 96, 34, 25)
        _leaf(d, cx + 2, cy - 20, 90, 32, 45)
        _leaf(d, cx + 58, cy - 84, 70, 26, 60)
        _stroke(d, [(cx + 130, cy - 40), (cx + 150, cy + 40)], 10, ACCENT)


def _battery(d, cx, cy, ok):
    """A cell with a terminal and a charge level."""
    _box(d, cx, cy, 170, 250, radius=20)
    _stroke(d, [(cx - 34, cy - 126), (cx - 34, cy - 160)], 15)
    _stroke(d, [(cx + 34, cy - 126), (cx + 34, cy - 160)], 15)
    _stroke(d, [(cx - 34, cy - 160), (cx + 34, cy - 160)], 15)
    _stroke(d, [(cx, cy - 88), (cx, cy - 60)], DETAIL)
    _stroke(d, [(cx - 14, cy - 74), (cx + 14, cy - 74)], DETAIL)
    if ok:
        d.rectangle([cx - 62, cy - 40, cx + 62, cy + 106], fill=ACCENT)
    else:
        _stroke(d, [(cx - 62, cy + 106), (cx + 62, cy + 106)], 10, ACCENT)
        _cross(d, cx, cy + 20, 44)


def _bucket(d, cx, cy, ok):
    """A bucket with a handle and a water level."""
    _stroke(d, [(cx - 118, cy - 70), (cx + 118, cy - 70)], LINE)
    _stroke(d, [(cx - 118, cy - 70), (cx - 92, cy + 110)], LINE)
    _stroke(d, [(cx + 118, cy - 70), (cx + 92, cy + 110)], LINE)
    _stroke(d, [(cx - 92, cy + 110), (cx + 92, cy + 110)], LINE)
    _arc(d, cx, cy - 70, 118, 200, 340)
    if ok:
        d.polygon(
            [(cx - 112, cy - 10), (cx + 112, cy - 10), (cx + 94, cy + 104), (cx - 94, cy + 104)],
            fill=ACCENT,
        )
    else:
        _stroke(d, [(cx - 112, cy + 96), (cx + 112, cy + 96)], 10, ACCENT)
        _cross(d, cx, cy + 20, 40)


def _sponge(d, cx, cy, ok):
    """A porous block, soaked or dry."""
    _box(d, cx, cy, 270, 170, radius=34)
    for dx, dy in ((-78, -40), (-16, 14), (52, -30), (86, 34), (-52, 52), (10, -52)):
        _circle(d, cx + dx, cy + dy, 15, 8)
    if ok:
        _drip(d, cx - 20, cy + 92, 3)
    else:
        _cross(d, cx, cy, 46)
        _stroke(d, [(cx - 110, cy + 40), (cx - 70, cy + 10)], 9, INK)


def _tire(d, cx, cy, ok):
    """A wheel: round and rolling, or flat at the bottom."""
    if ok:
        _circle(d, cx, cy, 128, LINE)
        _circle(d, cx, cy, 46, DETAIL)
        for i in range(8):
            a = i * math.pi / 4
            _stroke(
                d,
                [(cx + 46 * math.cos(a), cy + 46 * math.sin(a)),
                 (cx + 128 * math.cos(a), cy + 128 * math.sin(a))],
                10,
            )
        _arrow(d, cx + 160, cy + 96, cx + 236, cy + 60)
    else:
        _arc(d, cx, cy - 6, 128, 180, 360)
        _stroke(d, [(cx - 128, cy - 6), (cx - 118, cy + 34)], LINE)
        _stroke(d, [(cx - 118, cy + 34), (cx + 118, cy + 34)], LINE)
        _stroke(d, [(cx + 118, cy + 34), (cx + 128, cy - 6)], LINE)
        _stroke(d, [(cx - 46, cy + 34), (cx - 46, cy + 4)], DETAIL)
        _stroke(d, [(cx + 46, cy + 34), (cx + 46, cy + 4)], DETAIL)


def _candle(d, cx, cy, ok):
    """A candle: lit, or out."""
    _box(d, cx, cy + 40, 120, 210, radius=8)
    _stroke(d, [(cx, cy - 70), (cx, cy - 100)], DETAIL)
    if ok:
        d.polygon([(cx - 30, cy - 106), (cx, cy - 214), (cx + 30, cy - 106)], fill=ACCENT)
        _burst(d, cx, cy - 150, 76, ACCENT, 10)
    else:
        _stroke(d, [(cx, cy - 104), (cx + 24, cy - 160)], 9, INK)
        _stroke(d, [(cx + 24, cy - 160), (cx + 8, cy - 196)], 9, INK)


def _phone(d, cx, cy, ok):
    """A phone with a charge symbol, or a dead screen."""
    _box(d, cx, cy, 170, 280, radius=26)
    _stroke(d, [(cx - 40, cy + 116), (cx + 40, cy + 116)], 10)
    if ok:
        d.rectangle([cx - 56, cy - 70, cx + 56, cy + 70], fill=ACCENT)
    else:
        _cross(d, cx, cy, 46)


def _rope(d, cx, cy, ok):
    """A rope: whole and taut, or frayed."""
    for i in range(9):
        x = cx - 180 + i * 45
        _stroke(d, [(x, cy - 22), (x + 24, cy + 22)], 10)
    _stroke(d, [(cx - 190, cy), (cx + 190, cy)], 6, PAPER)
    _stroke(d, [(cx - 196, cy - 22), (cx + 196, cy - 22)], LINE)
    _stroke(d, [(cx - 196, cy + 22), (cx + 196, cy + 22)], LINE)
    if ok:
        _arrow(d, cx - 120, cy - 70, cx - 20, cy - 70)
        _arrow(d, cx + 120, cy + 70, cx + 20, cy + 70)
    else:
        _stroke(d, [(cx - 20, cy - 22), (cx - 40, cy - 70)], 10, INK)
        _stroke(d, [(cx + 10, cy + 22), (cx + 34, cy + 74)], 10, INK)


def _window(d, cx, cy, ok):
    """A window: clear with light coming in, or cracked."""
    _box(d, cx, cy, 260, 240, radius=6)
    _stroke(d, [(cx, cy - 116), (cx, cy + 116)], LINE)
    _stroke(d, [(cx - 126, cy), (cx + 126, cy)], LINE)
    if ok:
        for i in range(3):
            _stroke(d, [(cx + 150 + i * 34, cy - 90), (cx + 190 + i * 34, cy - 60)], 10, ACCENT)
            _stroke(d, [(cx + 150 + i * 34, cy + 90), (cx + 190 + i * 34, cy + 60)], 10, ACCENT)
    else:
        _stroke(d, [(cx - 40, cy - 116), (cx + 10, cy - 30)], 9, INK)
        _stroke(d, [(cx + 10, cy - 30), (cx - 30, cy + 20)], 9, INK)
        _stroke(d, [(cx + 10, cy - 30), (cx + 70, cy + 40)], 9, INK)


def _bread(d, cx, cy, ok):
    """A loaf: fresh, or mouldy."""
    _stroke(d, [(cx - 190, cy + 70), (cx - 170, cy - 40)], LINE)
    _stroke(d, [(cx - 170, cy - 40), (cx - 60, cy - 96)], LINE)
    _stroke(d, [(cx - 60, cy - 96), (cx + 90, cy - 90)], LINE)
    _stroke(d, [(cx + 90, cy - 90), (cx + 178, cy - 30)], LINE)
    _stroke(d, [(cx + 178, cy - 30), (cx + 190, cy + 70)], LINE)
    _stroke(d, [(cx - 190, cy + 70), (cx + 190, cy + 70)], LINE)
    if ok:
        for i, x in enumerate((-110, -40, 30, 100)):
            _stroke(d, [(cx + x, cy - 70), (cx + x + 10, cy - 10)], 10)
        _burst(d, cx + 236, cy - 70, 44)
    else:
        for dx, dy in ((-90, -30), (-10, -60), (60, -20), (120, 20), (-40, 20)):
            _circle(d, cx + dx, cy + dy, 13, 7)


def _shoe(d, cx, cy, ok):
    """A shoe: solid sole, or worn through."""
    _poly(d, [
        (cx - 190, cy + 30), (cx - 150, cy - 60), (cx - 20, cy - 90),
        (cx + 70, cy - 40), (cx + 190, cy - 10), (cx + 190, cy + 40),
        (cx - 190, cy + 40),
    ], LINE, INK, PAPER)
    if ok:
        _stroke(d, [(cx - 190, cy + 40), (cx + 190, cy + 40)], 14)
    else:
        _stroke(d, [(cx - 60, cy + 40), (cx + 40, cy + 40)], 14, ACCENT)
        _stroke(d, [(cx - 40, cy + 20), (cx + 10, cy + 60)], 9, ACCENT)


def _generic(d, cx, cy, ok):
    """Fallback only: a plain vessel, still two panels, still no stock."""
    _stroke(d, [(cx - 100, cy - 120), (cx - 100, cy + 120)], LINE)
    _stroke(d, [(cx + 100, cy - 120), (cx + 100, cy + 120)], LINE)
    _stroke(d, [(cx - 100, cy + 120), (cx + 100, cy + 120)], LINE)
    _stroke(d, [(cx - 100, cy - 120), (cx - 40, cy - 120)], LINE)
    _stroke(d, [(cx + 100, cy - 120), (cx + 40, cy - 120)], LINE)
    if ok:
        d.rectangle([cx - 88, cy + 10, cx + 88, cy + 108], fill=ACCENT)
    else:
        _stroke(d, [(cx - 88, cy + 108), (cx + 88, cy + 108)], 10, ACCENT)
        _cross(d, cx, cy - 10, 40)


PRIMITIVES = (
    (("pipe", "pipes", "tube", "hose", "drain", "plumbing", "faucet", "tap"), _pipe),
    (("cup", "mug", "glass", "kettle", "teapot", "pot"), _cup),
    (("car", "engine", "motor", "truck", "van", "vehicle", "taxi"), _car),
    (("plant", "tree", "flower", "grass", "garden", "leaf", "leaves", "seed", "sprout"), _plant),
    (("battery", "cell", "charger", "powerbank", "charge"), _battery),
    (("bucket", "tank", "barrel", "silo", "pool", "basin", "cistern"), _bucket),
    (("sponge", "towel", "cloth", "rag", "mop"), _sponge),
    (("tire", "tyre", "wheel", "balloon", "ball"), _tire),
    (("candle", "lamp", "bulb", "fire", "flame", "match", "heater"), _candle),
    (("phone", "screen", "app", "notification", "message", "battery bar"), _phone),
    (("rope", "cable", "wire", "string", "chain", "thread"), _rope),
    (("window", "door", "glass pane", "mirror"), _window),
    (("bread", "loaf", "toast", "cake", "food", "meal", "sandwich"), _bread),
    (("shoe", "boot", "sneaker", "sandal", "footwear"), _shoe),
)


def primitive_for(phrase):
    """Whole words only: "street" must not match the tree primitive."""
    low = str(phrase or "").lower()
    for words, fn in PRIMITIVES:
        for word in words:
            if re.search(r"\b%s\b" % re.escape(word), low):
                return fn
    return _generic


def caption(d, phrase, base=46):
    """Wrap the caption, shrinking the type until it fits two lines.

    Every word must appear: a caption that silently drops "thermostat" names
    something the viewer never sees. Type size gives way instead.
    """
    font, lines = _font(base), None
    for size in (base, base - 4, base - 8, base - 12, base - 16, base - 20):
        font = _font(size)
        lines = _wrap(d, phrase, font, PANEL)
        if len(lines) <= 2:
            break
    return font, lines


def _panel(d, cx, phrase, ok, font):
    fn = primitive_for(phrase)
    fn(d, cx, MID_Y - 30, ok)
    font, lines = caption(d, phrase, font.size)
    y = BOTTOM + 34
    for line in lines:
        w = d.textlength(line, font=font)
        d.text((cx - w / 2, y), line, font=font, fill=INK)
        y += int(font.size * 1.13)
    return lines


def render_hook_png(first, second, out_path, size=SIZE):
    """Draw the two named things side by side on the paper background."""
    img = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(img)
    font = _font(46)

    _stroke(d, [(size[0] // 2, TOP - 10), (size[0] // 2, BOTTOM + 130)], 7)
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
