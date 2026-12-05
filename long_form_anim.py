"""Procedural stickman animation for long-form videos (CPU only, no GPU).

The Shorts use one still stickman drawing per line. Long-form gets the same
look but actually moving: a figure doing push-up reps with a counter, a walker
crossing the frame, a bicep that grows while a bar climbs, a clock hand
sweeping, a pulse tracing out. Everything is drawn with Pillow, so a frame
costs a few milliseconds and a ten-minute video still renders in minutes.

    from long_form_anim import frame_for
    image = frame_for("pushup", t=1.2, duration=8.0)
"""
from __future__ import annotations

import math
import re

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
INK = (24, 24, 26)
ACCENT = (200, 22, 22)
SOFT = (120, 120, 126)
BG = (255, 255, 255)
LINE = 16
_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


def _font(px: int):
    if px not in _font_cache:
        for path in _FONTS:
            try:
                _font_cache[px] = ImageFont.truetype(path, px)
                break
            except OSError:
                continue
        else:
            _font_cache[px] = ImageFont.load_default()
    return _font_cache[px]


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _limb(draw, points, width=LINE, color=INK):
    draw.line(points, fill=color, width=width, joint="curve")
    r = width // 2
    for x, y in points:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _head(draw, cx, cy, r=54):
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=LINE)
    for dx in (-18, 18):
        draw.ellipse((cx + dx - 6, cy - 8, cx + dx + 6, cy + 4), fill=INK)


def _label(draw, text, xy, size=52, color=ACCENT, anchor="mm"):
    draw.text(xy, text, font=_font(size), fill=color, anchor=anchor)


# ---------------------------------------------------------------- scenes
def _pushup(draw, t, duration, reps=6):
    """Side view: a figure lowers and presses back up, rep counter climbing."""
    floor = 880
    cycle = max(0.9, duration / max(reps, 1))
    phase = (t % cycle) / cycle
    dip = 120 * (0.5 - 0.5 * math.cos(2 * math.pi * phase))
    done = min(reps, int(t // cycle))

    hand = (720, floor)
    shoulder = (940, 560 + dip)
    elbow = (826, (shoulder[1] + floor) / 2 + 26)
    hip = (1200, 636 + dip * 0.45)
    knee = (1352, 826)
    toe = (1498, floor)
    head = (1038, 516 + dip)

    _limb(draw, [hip, shoulder])
    _limb(draw, [hip, knee, toe])
    _limb(draw, [shoulder, elbow, hand])
    _limb(draw, [shoulder, (head[0] - 34, head[1] + 26)], width=LINE - 4)
    _head(draw, head[0], head[1])
    draw.line([(300, floor), (1680, floor)], fill=SOFT, width=6)
    if phase < 0.45:
        for i in range(2):
            draw.arc((head[0] - 120 + i * 34, head[1] - 150, head[0] - 40 + i * 34, head[1] - 70),
                     300, 360, fill=ACCENT, width=8)
    _label(draw, f"{done:02d}", (330, 300), size=150)
    _label(draw, "REPS", (330, 400), size=46, color=SOFT)


def _walk(draw, t, duration):
    """Front-on walker crossing the frame with footprints appearing behind."""
    span = 1180
    progress = _ease(min(1.0, t / max(duration * 0.8, 0.1)))
    x = 380 + span * progress
    bob = 12 * math.sin(t * 6)
    hip = (x, 690 + bob)
    swing = 26 * math.sin(t * 6)
    _limb(draw, [(x, 560 + bob), hip])
    _limb(draw, [hip, (x - 40 - swing, 830), (x - 70 - swing, 930)])
    _limb(draw, [hip, (x + 40 + swing, 830), (x + 70 + swing, 930)])
    _limb(draw, [(x, 590 + bob), (x - 60 - swing, 720 + bob)])
    _limb(draw, [(x, 590 + bob), (x + 60 + swing, 720 + bob)])
    _head(draw, x, 500 + bob)
    for i in range(int(progress * 9)):
        fx = 340 + span * (i / 9)
        draw.ellipse((fx - 16, 948, fx + 16, 968), outline=SOFT, width=4)
    _label(draw, f"{int(progress * 10000):,} STEPS".replace(",", " "), (1500, 240), size=64)
    _label(draw, "MOVE DAILY", (1500, 320), size=40, color=SOFT)


def _grow(draw, t, duration):
    """Front-on figure flexing, bicep swelling while a bar climbs."""
    p = _ease(min(1.0, t / max(duration * 0.9, 0.1)))
    cx, shoulder = 720, 470
    _limb(draw, [(cx, shoulder), (cx, 760)])
    _limb(draw, [(cx, 760), (cx - 95, 950)])
    _limb(draw, [(cx, 760), (cx + 95, 950)])
    _limb(draw, [(cx, 520), (cx - 165, 660)])
    elbow = (cx + 200, 620)
    fist = (cx + 140, 400)
    _limb(draw, [(cx, 500), elbow, fist])
    _head(draw, cx, 400)
    bulge = 26 + 42 * p
    bx, by = (cx + 100, 560)
    draw.ellipse((bx - bulge * 0.75, by - bulge, bx + bulge * 0.75, by + bulge), outline=ACCENT, width=10)
    bar_x, bar_base, bar_top = 1320, 900, 380
    height = max(2.0, (bar_base - bar_top) * p)
    draw.rectangle((bar_x, bar_top, bar_x + 130, bar_base), outline=SOFT, width=5)
    draw.rectangle((bar_x, bar_base - height, bar_x + 130, bar_base), fill=ACCENT)
    _label(draw, f"+{int(p * 100)}%", (bar_x + 65, bar_top - 60), size=64)
    _label(draw, "STIMULUS", (bar_x + 65, bar_base + 60), size=38, color=SOFT)


def _bars(draw, t, duration, values=(0.45, 0.75, 0.35, 0.95)):
    p = _ease(min(1.0, t / max(duration * 0.8, 0.1)))
    base, top = 880, 380
    for index, value in enumerate(values):
        x = 520 + index * 230
        height = max(2.0, (base - top) * value * p)
        draw.rectangle((x, base - height, x + 120, base), fill=ACCENT if value == max(values) else INK)
        _label(draw, f"{int(value * p * 100)}", (x + 60, base - height - 46), size=40, color=INK)
    draw.line([(460, base), (1560, base)], fill=SOFT, width=6)


def _clock(draw, t, duration):
    p = min(1.0, t / max(duration, 0.1))
    cx, cy, r = 960, 540, 230
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=LINE)
    for i in range(12):
        angle = i * math.pi / 6
        draw.line([(cx + (r - 30) * math.sin(angle), cy - (r - 30) * math.cos(angle)),
                   (cx + r * math.sin(angle), cy - r * math.cos(angle))], fill=SOFT, width=6)
    hand = 2 * math.pi * p
    draw.line([(cx, cy), (cx + (r - 50) * math.sin(hand), cy - (r - 50) * math.cos(hand))], fill=ACCENT, width=14)
    draw.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=INK)
    _label(draw, f"{p * 24:.0f}H", (cx, cy + r + 90), size=72)


def _pulse(draw, t, duration):
    p = min(1.0, t / max(duration, 0.1))
    base = 640
    points = []
    for i in range(260):
        x = 300 + i * 5
        if i / 260 > p:
            break
        phase = (i % 52) / 52
        y = base
        if 0.42 < phase < 0.46:
            y = base - 190
        elif 0.46 <= phase < 0.5:
            y = base + 70
        elif 0.5 <= phase < 0.54:
            y = base - 40
        points.append((x, y))
    if len(points) > 1:
        draw.line(points, fill=ACCENT, width=12, joint="curve")
    _label(draw, "BLOOD FLOW", (300, 860), size=44, color=SOFT)


def _idle(draw, t, duration):
    """Standing figure, breathing, with a slow red accent sweep."""
    breath = 10 * math.sin(t * 1.6)
    cx = 960
    hip = (cx, 760 + breath * 0.3)
    _limb(draw, [(cx, 470 + breath), hip])
    _limb(draw, [hip, (cx - 70, 930)])
    _limb(draw, [hip, (cx + 70, 930)])
    _limb(draw, [(cx, 520 + breath), (cx - 120, 700)])
    _limb(draw, [(cx, 520 + breath), (cx + 120, 700)])
    _head(draw, cx, 390 + breath)
    p = min(1.0, t / max(duration, 0.1))
    draw.line([(cx - 300, 1000), (cx - 300 + 600 * p, 1000)], fill=ACCENT, width=10)


SCENES = {
    "pushup": _pushup,
    "walk": _walk,
    "grow": _grow,
    "bars": _bars,
    "clock": _clock,
    "pulse": _pulse,
    "idle": _idle,
}

KEYWORDS = (
    ("pushup", r"\b(push[- ]?up|press|bench|squat|rep|set|train|workout|lift|exercise|gym)\b"),
    ("walk", r"\b(walk|step|run|cardio|move|movement|daily activity)\b"),
    ("grow", r"\b(muscle|grow|growth|bigger|stronger|strength|hypertroph|protein|build)\b"),
    ("bars", r"\b(percent|more|less|compare|versus|vs|number|calorie|deficit|surplus|double|half)\b"),
    ("clock", r"\b(hour|week|day|time|sleep|rest|fast|morning|night|recover)\b"),
    ("pulse", r"\b(heart|blood|pulse|rate|oxygen|circulat)\b"),
)


def scene_for(text: str) -> str:
    low = (text or "").lower()
    for name, pattern in KEYWORDS:
        if re.search(pattern, low):
            return name
    return "idle"


def frame_for(scene: str, t: float, duration: float, size=(W, H)) -> Image.Image:
    image = Image.new("RGB", size, BG)
    draw = ImageDraw.Draw(image)
    SCENES.get(scene, _idle)(draw, t, duration)
    return image
