"""The cartoon mascot look: pilot renderer (preview only, never publishes).

Draws every frame itself from the pinned pilot script and the narration that
voice.py produced: a near-black stage, kinetic captions at the top with the
current word in white, one labelled diagram per scene, and the approved mascot
in the pose each beat asks for. Nothing here touches a slot, the Diet Basics
schedule or the published pipeline.

    python cartoon_pilot.py                     # render output/cartoon_pilot.mp4
    python cartoon_pilot.py --stills 1,6,14.5   # write PNG stills instead

The script carries a "cartoon" block per scene: {"diagram": name,
"poses": [[seconds_into_scene, pose_number], ...], "citation": true}.
"""
from __future__ import annotations

import argparse
import os
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
# Two drawing sets of the same character: the bare muscular version with the
# forearm rings and the chest star, which the owner picked as the character from
# frame one on 2026-12-11 and cleared as the default the same day, and the purple
# suit he wore before, kept in the repo and one word away. SHOWMAN_POSES=suit
# renders a suit run; empty means bare, which is what every scheduled slot uses.
POSE_SETS = {"suit": "poses", "bare": "poses_bare"}
POSE_SET = (os.getenv("SHOWMAN_POSES") or "bare").strip().lower()
POSES = Path(os.getenv("PILOT_POSES", str(ROOT / "cartoon_look" / POSE_SETS.get(POSE_SET, "poses"))))
OUT = ROOT / "output"
W, H, FPS = 1080, 1920, 30

BG = (11, 13, 16)
INK = (238, 241, 246)
DIM = (122, 128, 140)
FAINT = (58, 63, 74)
ORANGE = (255, 122, 26)
BLUE = (96, 126, 206)
RED = (226, 74, 74)

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

CAPTION_Y = 232
DIAGRAM_BOX = (80, 470, 1000, 1090)
MASCOT_HEIGHT = 690
MASCOT_BOTTOM = 1720
MASCOT_RIGHT_GAP = 150  # keeps clear of the Shorts buttons on the right edge
CITATION = ("TROMMELEN ET AL., 2023", "Cell Rep Med 4(12), 101324")


def clamp01(x: float) -> float:
    return 0.0 if x < 0 else (1.0 if x > 1 else x)


def ease(x: float) -> float:
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def lerp(a, b, p):
    p = clamp01(p)
    return tuple(int(a[i] + (b[i] - a[i]) * p) for i in range(3))


def font(path: str, size: int):
    return ImageFont.truetype(path, max(8, int(size)))


def build_background() -> Image.Image:
    base = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), BG)
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-180, 180, W + 180, 1220], fill=(24, 28, 35))
    gd.ellipse([60, 940, W - 60, 1780], fill=(19, 23, 29))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    return Image.blend(base, glow, 0.9)


def chip(d, cx, cy, text, f, fg=INK, bg=(23, 26, 32), border=FAINT, padx=34, pady=16, p=1.0):
    """A rounded label chip centred on (cx, cy), faded in by p."""
    if p <= 0:
        return
    tw = d.textlength(text, font=f)
    x0, y0 = cx - tw / 2 - padx, cy - pady - f.size * 0.62
    x1, y1 = cx + tw / 2 + padx, cy + pady + f.size * 0.62
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(min(28, (y1 - y0) / 2.6)),
                        fill=lerp(BG, bg, p), outline=lerp(BG, border, p), width=3)
    d.text((cx - tw / 2, cy - f.size * 0.62), text, font=f, fill=lerp(BG, fg, p))


def label(d, text, cx, y, f, fill=INK, p=1.0):
    if p <= 0:
        return
    d.text((cx - d.textlength(text, font=f) / 2, y), text, font=f, fill=lerp(BG, fill, p))


# ---------------------------------------------------------------- diagrams

def d_myth_plate(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    pop = ease(t / 0.5)
    f_big = font(FONT_B, 168 * (0.7 + 0.3 * pop))
    f_small = font(FONT_R, 46)
    f_tag = font(FONT_B, 34)
    cw, ch = 430, 300
    cy = y0 + 200
    d.rounded_rectangle([cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2], radius=38,
                        fill=(26, 21, 17), outline=lerp(BG, ORANGE, pop), width=6)
    tw = d.textlength("30 g", font=f_big)
    d.text((cx - tw / 2, cy - 168 * (0.7 + 0.3 * pop) * 0.66), "30 g", font=f_big,
           fill=lerp(BG, INK, pop))
    label(d, "PER MEAL", cx, cy + ch / 2 + 34, f_small, DIM, ease((t - 0.5) / 0.4))
    strike = ease((t - 1.15) / 0.4)
    if strike > 0:
        sx0, sy0 = cx - cw / 2 - 34, cy + ch / 2 + 26
        sx1 = sx0 + (cw + 68) * strike
        sy1 = sy0 - (ch + 52) * strike
        d.line([sx0, sy0, sx1, sy1], fill=RED, width=13)
    chip(d, cx, y0 + 10, "THE RULE", f_tag, fg=ORANGE, p=ease((t - 1.6) / 0.4))


def d_short_window(d, box, t, dur):
    x0, y0, x1, y1 = box
    f_tick = font(FONT_B, 36)
    f_small = font(FONT_R, 40)
    cx_axis = (x0 + x1) / 2
    left, right = x0 + 60, x1 - 60
    axis_y = y0 + 320

    def px(hours):
        return left + (right - left) * hours / 12.0

    d.line([left, axis_y, right, axis_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        d.line([px(h), axis_y - 12, px(h), axis_y + 12], fill=FAINT, width=4)
        label(d, f"{h} h", px(h), axis_y + 26, f_tick, DIM)
    grow = ease(t / 0.7)
    if grow > 0:
        d.rounded_rectangle([px(0), axis_y - 62, px(0) + (px(4) - px(0)) * grow, axis_y - 26],
                            radius=16, fill=ORANGE)
    ghost = ease((t - 0.8) / 0.6)
    if ghost > 0:
        xa, xb = px(4), px(4) + (px(12) - px(4)) * ghost
        x = xa
        while x < xb:
            d.line([x, axis_y - 44, min(x + 13, xb), axis_y - 44], fill=(46, 51, 60), width=6)
            x += 26
    label(d, "MEASURED FOR 4 HOURS", (px(0) + px(4)) / 2, axis_y - 140, f_small, INK,
          ease((t - 0.7) / 0.4))
    chip(d, cx_axis, axis_y + 120, "THE REST WAS NEVER MEASURED",
         font(FONT_R, 32), fg=DIM, p=ease((t - 1.7) / 0.5))


def d_study_design(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_val = font(FONT_B, 44)
    base_y = y0 + 380
    bars = [("0 g", 34, (58, 63, 74), 0.0), ("25 g", 190, ORANGE, 0.12), ("100 g", 330, BLUE, 0.24)]
    width, gap = 132, 96
    total = len(bars) * width + (len(bars) - 1) * gap
    start = cx - total / 2
    for i, (name, height, colour, delay) in enumerate(bars):
        g = ease((t - delay) / 0.6)
        x = start + i * (width + gap)
        if g <= 0:
            continue
        d.rounded_rectangle([x, base_y - height * g, x + width, base_y], radius=20,
                            fill=lerp(BG, colour, g))
        label(d, name, x + width / 2, base_y + 22, f_val, lerp(BG, INK, g))
    d.line([start - 30, base_y, start + total + 30, base_y], fill=FAINT, width=4)
    label(d, "PROTEIN AFTER A WORKOUT", cx, y0 - 22, font(FONT_R, 40), DIM, ease(t / 0.5))
    chip(d, cx, base_y + 108, "36 MEN  ·  MEASURED 12 H", font(FONT_B, 34), fg=INK,
         p=ease((t - 1.2) / 0.5))


def _curve_25(h):
    return 0.95 * (1 - math.exp(-2.3 * h)) * math.exp(-0.52 * h)


def _curve_100(h):
    return 0.80 * (1 - math.exp(-0.42 * h)) * math.exp(-0.028 * h)


def d_response_curve(d, box, t, dur):
    x0, y0, x1, y1 = box
    left, right = x0 + 70, x1 - 40
    top, base_y = y0 + 50, y0 + 370
    f_tick = font(FONT_B, 32)
    f_leg = font(FONT_B, 36)

    def px(h):
        return left + (right - left) * h / 12.0

    def py(v):
        return base_y - (base_y - top) * (v / 1.05)

    for v in (0.25, 0.5, 0.75):
        d.line([left, py(v), right, py(v)], fill=(34, 38, 46), width=2)
    d.line([left, base_y, right, base_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        label(d, f"{h} h", px(h), base_y + 20, f_tick, DIM)
    reveal = ease(t / (dur * 0.55)) * 12.0
    for fn, colour, delay in ((_curve_25, ORANGE, 0.0), (_curve_100, BLUE, 0.25)):
        pts = []
        h = 0.0
        limit = min(12.0, max(0.0, reveal - delay))
        while h <= limit:
            pts.append((px(h), py(fn(h))))
            h += 0.15
        if len(pts) > 1:
            d.line(pts, fill=colour, width=11, joint="curve")
    chip(d, left + 120, y0 - 10, "25 g", f_leg, fg=ORANGE, p=ease((t - 0.4) / 0.4))
    chip(d, left + 330, y0 - 10, "100 g", f_leg, fg=BLUE, p=ease((t - 0.6) / 0.4))
    label(d, "MUSCLE PROTEIN SYNTHESIS", (left + right) / 2, base_y + 84, font(FONT_R, 34), DIM,
          ease((t - 0.8) / 0.4))


def d_slow_release(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_tick = font(FONT_B, 34)
    axis_y = y0 + 330
    left, right = x0 + 70, x1 - 70

    def px(h):
        return left + (right - left) * h / 12.0

    d.line([left, axis_y, right, axis_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        d.line([px(h), axis_y - 10, px(h), axis_y + 10], fill=FAINT, width=4)
        label(d, f"{h} h", px(h), axis_y + 24, f_tick, DIM)
    sweep = clamp01(t / max(0.1, dur * 0.9))
    if sweep > 0:
        d.rounded_rectangle([px(0), axis_y - 74, px(0) + (px(12) - px(0)) * sweep, axis_y - 40],
                            radius=17, fill=(120, 96, 60))
        dot = px(12 * sweep)
        d.ellipse([dot - 17, axis_y - 74, dot + 17, axis_y - 40], fill=ORANGE)
    label(d, "AMINO ACIDS KEEP ARRIVING", cx, y0 + 16, font(FONT_R, 40), DIM, ease(t / 0.5))
    chip(d, cx, axis_y + 140, "THE SIGNAL STAYS ON", font(FONT_B, 36), fg=INK,
         p=ease((t - 1.0) / 0.5))


def d_day_total(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_name = font(FONT_B, 30)
    f_sub = font(FONT_R, 26)
    f_plus = font(FONT_B, 44)
    chip(d, cx, y0 + 40, "1.6 g / kg / DAY", font(FONT_B, 50), fg=ORANGE, p=ease((t - 0.3) / 0.5))
    names = ("BREAKFAST", "LUNCH", "DINNER")
    w, gap, top = 250, 40, y0 + 190
    total = len(names) * w + (len(names) - 1) * gap
    start = cx - total / 2
    for i, name in enumerate(names):
        p = ease((t - 0.7 - i * 0.18) / 0.4)
        if p <= 0:
            continue
        x = start + i * (w + gap)
        d.rounded_rectangle([x, top, x + w, top + 180], radius=26,
                            fill=lerp(BG, (23, 26, 32), p), outline=lerp(BG, FAINT, p), width=3)
        label(d, name, x + w / 2, top + 52, f_name, INK, p)
        label(d, "any size", x + w / 2, top + 100, f_sub, DIM, p)
        if i < len(names) - 1:
            label(d, "+", x + w + gap / 2, top + 62, f_plus, DIM, p)
    label(d, "SAME TOTAL, ANY SPLIT", cx, top + 230, font(FONT_R, 38), DIM,
          ease((t - 1.5) / 0.5))


def d_muscle_xsection(d, box, t, dur):
    """A muscle cross-section: fascicles of fibres, one of them called out."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    cy = y0 + 250
    r = 225
    pop = ease(t / 0.45)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=lerp(BG, (19, 22, 28), pop),
              outline=lerp(BG, (152, 158, 170), pop), width=9)
    spots = [(0.0, 0.0)]
    for k in range(6):
        a = math.pi / 6 + k * math.pi / 3
        spots.append((math.cos(a) * 134, math.sin(a) * 134))
    for i, (dx, dy) in enumerate(spots):
        p = ease((t - 0.2 - i * 0.09) / 0.35)
        if p <= 0:
            continue
        hx, hy = cx + dx, cy + dy
        rr = 60
        pts = [(hx + rr * math.cos(math.pi / 6 + k * math.pi / 3),
                hy + rr * math.sin(math.pi / 6 + k * math.pi / 3)) for k in range(6)]
        d.polygon(pts, fill=lerp(BG, (30, 34, 42), p))
        d.line(pts + [pts[0]], fill=lerp(BG, (96, 102, 114), p), width=4)
        for k in range(6):
            ang = k * 1.05 + 0.4
            fx = hx + math.cos(ang) * 23
            fy = hy + math.sin(ang) * 23
            d.ellipse([fx - 7, fy - 7, fx + 7, fy + 7], fill=lerp(BG, (118, 124, 136), p))
    hi = ease((t - 1.4) / 0.4)
    if hi > 0:
        dx, dy = spots[2]
        hx, hy = cx + dx, cy + dy
        rr = 60
        pts = [(hx + rr * math.cos(math.pi / 6 + k * math.pi / 3),
                hy + rr * math.sin(math.pi / 6 + k * math.pi / 3)) for k in range(6)]
        d.polygon(pts, fill=lerp((30, 34, 42), (74, 46, 30), hi))
        d.line(pts + [pts[0]], fill=lerp(BG, ORANGE, hi), width=7)
        pulse = 0.5 + 0.5 * math.sin((t - 1.4) * 3.2)
        for k in range(3):
            ang = k * 2.1 + 0.6
            fx = hx + math.cos(ang) * 20
            fy = hy + math.sin(ang) * 20
            d.ellipse([fx - 9, fy - 9, fx + 9, fy + 9],
                      fill=lerp(BG, ORANGE, hi * (0.35 + 0.65 * pulse)))
    label(d, "MUSCLE CROSS-SECTION", cx, y0 - 10, font(FONT_R, 38), DIM, ease(t / 0.5))
    chip(d, cx, cy + r + 58, "ONE FASCICLE", font(FONT_B, 32), fg=ORANGE,
         p=ease((t - 1.6) / 0.4))


def d_villi(d, box, t, dur):
    """Villi standing in the gut lumen, passing amino acids into the blood."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    lumen_top, lumen_bottom = y0 + 70, y0 + 220
    wall_top, wall_bottom = y0 + 390, y0 + 450
    vessel_top, vessel_bottom = y0 + 465, y0 + 535
    chip(d, cx, y0 + 12, "AMINO ACIDS INTO THE BLOOD", font(FONT_B, 32), fg=INK,
         p=ease(t / 0.5))
    d.rounded_rectangle([x0 + 40, lumen_top, x1 - 40, lumen_bottom], radius=30,
                        fill=(22, 20, 24), outline=(74, 68, 76), width=4)
    label(d, "INSIDE THE GUT", x0 + 210, lumen_top + 22, font(FONT_R, 32), DIM,
          ease((t - 0.2) / 0.4))
    count = 5
    span = (x1 - x0 - 260)
    step = span / (count - 1)
    centres = []
    for i in range(count):
        p = ease((t - 0.35 - i * 0.09) / 0.45)
        vx = x0 + 130 + i * step
        centres.append(vx)
        if p <= 0:
            continue
        height = 200 * p
        width = 72
        top = wall_top - height
        d.rounded_rectangle([vx - width / 2, top, vx + width / 2, wall_top + 14],
                            radius=width / 2, fill=(52, 40, 44), outline=(198, 166, 176), width=5)
        d.line([vx, top + 46, vx, wall_top - 30], fill=(206, 92, 92), width=9)
    d.rounded_rectangle([x0 + 40, wall_top, x1 - 40, wall_bottom], radius=22,
                        fill=(52, 40, 44), outline=(198, 166, 176), width=5)
    d.rounded_rectangle([x0 + 40, vessel_top, x1 - 40, vessel_bottom], radius=34,
                        fill=(46, 24, 26), outline=(210, 96, 96), width=5)
    label(d, "BLOOD", x0 + 150, vessel_top + 16, font(FONT_B, 30), (234, 144, 144))
    for k in range(7):
        phase = (t * 0.3 + k / 7.0) % 1.0
        vx = centres[k % len(centres)]
        y = y0 + 120 + phase * 390
        fade = 1.0 - abs(phase - 0.5) * 0.9
        d.ellipse([vx - 9, y - 9, vx + 9, y + 9], fill=lerp(BG, ORANGE, fade))


def d_lab_bench(d, box, t, dur):
    """The study bench: beds for the men, a rack of blood and muscle samples."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    bench_y = y0 + 410
    f_tag = font(FONT_B, 30)
    chip(d, cx, y0 + 12, "36 MEN  ·  ONE WORKOUT", f_tag, fg=INK, p=ease(t / 0.5))
    chip(d, cx, y0 + 94, "BLOOD AND MUSCLE SAMPLES, 12 H", f_tag, fg=DIM, p=ease((t - 0.6) / 0.5))
    for i in range(2):
        p = ease((t - 0.2 - i * 0.18) / 0.5)
        if p <= 0:
            continue
        bx = x0 + 10 + i * 370
        top = y0 + 170
        d.rounded_rectangle([bx, top + 62, bx + 330, top + 240], radius=18,
                            fill=lerp(BG, (54, 60, 72), p), outline=lerp(BG, (124, 130, 144), p), width=4)
        d.rounded_rectangle([bx + 14, top + 40, bx + 104, top + 92], radius=16,
                            fill=lerp(BG, (222, 228, 236), p))
        d.ellipse([bx + 42, top + 36, bx + 86, top + 80], fill=lerp(BG, (228, 198, 172), p))
        d.ellipse([bx + 120, top + 82, bx + 232, top + 142], fill=lerp(BG, (84, 102, 136), p))
        d.rounded_rectangle([bx + 92, top + 96, bx + 316, top + 240], radius=16,
                            fill=lerp(BG, (84, 102, 136), p), outline=lerp(BG, (138, 156, 194), p), width=4)
        d.ellipse([bx + 258, top + 86, bx + 318, top + 130], fill=lerp(BG, (84, 102, 136), p),
                  outline=lerp(BG, (138, 156, 194), p), width=4)
    d.rounded_rectangle([x0 + 10, bench_y, x1 - 10, bench_y + 32], radius=10,
                        fill=(50, 46, 42), outline=(158, 148, 128), width=4)
    rail = ease((t - 0.9) / 0.4)
    if rail > 0:
        d.rounded_rectangle([x1 - 250, bench_y - 104, x1 - 16, bench_y - 90], radius=6,
                            fill=lerp(BG, (150, 156, 168), rail))
    for i in range(5):
        p = ease((t - 1.05 - i * 0.09) / 0.4)
        if p <= 0:
            continue
        vx = x1 - 234 + i * 44
        d.rounded_rectangle([vx, bench_y - 92, vx + 30, bench_y], radius=9,
                            fill=lerp(BG, (62, 38, 42), p), outline=lerp(BG, (210, 96, 96), p), width=4)
        d.rounded_rectangle([vx - 3, bench_y - 104, vx + 33, bench_y - 88], radius=6,
                            fill=lerp(BG, (154, 160, 172), p))
        d.rounded_rectangle([vx + 6, bench_y - 54, vx + 24, bench_y - 8], radius=5,
                            fill=lerp(BG, (186, 66, 66), p))


DIAGRAMS = {
    "myth_plate": d_myth_plate,
    "short_window": d_short_window,
    "study_design": d_study_design,
    "response_curve": d_response_curve,
    "slow_release": d_slow_release,
    "day_total": d_day_total,
    "muscle": d_muscle_xsection,
    "villi": d_villi,
    "bench": d_lab_bench,
}

import diagram_library as _library

_library.bind(globals())
DIAGRAMS.update(_library.DIAGRAMS)


# ---------------------------------------------------------------- mascot

# The bare drawing has no jacket, so at the same 690 pixels its shoulders read
# narrower and lighter than the suit that has been on screen. The owner asked
# for it about six percent up so the mass matches what viewers already know
# (2026-12-11). Feet stay on MASCOT_BOTTOM, so the figure grows upward.
POSE_UPSCALE = {"bare": 1.06}


def load_poses():
    poses = {}
    height = int(round(MASCOT_HEIGHT * POSE_UPSCALE.get(POSE_SET, 1.0)))
    for i in range(1, 9):
        path = POSES / f"mascot_pose_{i}.png"
        if not path.exists():
            continue
        im = Image.open(path).convert("RGBA")
        scale = height / im.height
        sized = im.resize((int(im.width * scale), height), Image.LANCZOS)
        poses[(i, False)] = sized
        poses[(i, True)] = sized.transpose(Image.FLIP_LEFT_RIGHT)
    return poses


def pose_at(poses, timeline, t, flip=False):
    chosen, switched = None, 0.0
    for start, number in timeline:
        if t >= start:
            chosen, switched = number, start
    if chosen is None:
        chosen = timeline[0][1]
    return poses.get((chosen, flip)), t - switched


def build_endcard(bg, poses) -> Image.Image:
    img = bg.copy()
    d = ImageDraw.Draw(img)
    pose = poses.get((8, False))
    if pose is not None:
        img.paste(pose, (max(40, W - pose.width - MASCOT_RIGHT_GAP), MASCOT_BOTTOM - pose.height), pose)
    label(d, "FIT FUEL", W / 2, 600, font(FONT_B, 134), INK)
    label(d, "follow for more", W / 2, 790, font(FONT_R, 56), DIM)
    d.rounded_rectangle([W / 2 - 95, 900, W / 2 + 95, 908], radius=4, fill=ORANGE)
    return img


# ---------------------------------------------------------------- render

def word_times(narration: str, duration: float):
    """Split a scene's duration across its words by length, the way assemble.py does."""
    words = [w for w in narration.split() if w]
    weights = [max(len(w), 1) for w in words]
    total = sum(weights) or 1
    out, t = [], 0.0
    for word, weight in zip(words, weights):
        d = duration * weight / total
        out.append({"w": word, "t": t, "d": d})
        t += d
    return out


def build_chunks(words, duration):
    """Group words into phrases a viewer can read without the line moving under them.

    A phrase stays on screen until the next one starts, so the on screen reading rate is the
    speaking rate. Phrases are grown to five words or a natural break, then repaired so no
    phrase is shown for less than about a second.
    """
    n = len(words)
    if n == 0:
        return []

    spans, i = [], 0
    while i < n:
        j = i
        while j < n - 1:
            end = words[j]["t"] + words[j]["d"]
            gap = words[j + 1]["t"] - end
            count = j - i + 1
            if count >= 5:
                break
            if count >= 3 and words[j]["w"][-1] in ".,!?:;":
                break
            if gap > 0.42:
                break
            if end - words[i]["t"] >= 2.8:
                break
            j += 1
        spans.append([i, j])
        i = j + 1

    def shown(k):
        """How long phrase k is actually on screen: until the next phrase starts."""
        if k + 1 < len(spans):
            stop = words[spans[k + 1][0]]["t"]
        else:
            stop = max(duration, words[spans[k][1]]["t"] + words[spans[k][1]]["d"])
        return stop - words[spans[k][0]]["t"]

    k = 0
    while k < len(spans):
        while shown(k) < 1.05 and k + 1 < len(spans) and (spans[k + 1][1] - spans[k][0] + 1) <= 6:
            spans[k][1] = spans[k + 1][1]
            spans.pop(k + 1)
        if shown(k) < 1.05 and k > 0 and (spans[k][1] - spans[k - 1][0] + 1) <= 6:
            spans[k - 1][1] = spans[k][1]
            spans.pop(k)
            k -= 1
            continue
        k += 1
    return [tuple(c) for c in spans]


def draw_caption(d, words, chunks, index):
    """Whole phrase on screen, only the colour of the spoken word moves."""
    chunk = None
    for a, b in chunks:
        if a <= index <= b:
            chunk = (a, b)
            break
    if chunk is None:
        return
    a, b = chunk
    items = list(range(a, b + 1))
    max_w = 950
    size = 88
    lines = []
    while size > 40:
        f = font(FONT_B, size)
        space = d.textlength(" ", font=f)
        lines, cur, cur_w = [], [], 0.0
        for i in items:
            w = d.textlength(words[i]["w"], font=f)
            add = w if not cur else cur_w + space + w
            if cur and add > max_w:
                lines.append((cur, cur_w))
                cur, cur_w = [i], w
            else:
                cur.append(i)
                cur_w = add
        if cur:
            lines.append((cur, cur_w))
        if len(lines) <= 2:
            break
        size -= 6
    f = font(FONT_B, size)
    space = d.textlength(" ", font=f)
    line_h = int(size * 1.16)
    y = CAPTION_Y - (46 if len(lines) > 1 else 0)
    for line, lw in lines:
        x = (W - lw) / 2
        for i in line:
            col = ORANGE if i == index else (236, 236, 240)
            d.text((x, y), words[i]["w"], font=f, fill=col)
            x += d.textlength(words[i]["w"], font=f) + space
        y += line_h


def fit_lines(d, text, f, max_w, max_lines=2):
    """Wrap text to the frame, then cut it at a word with an ellipsis.

    A citation that runs off the edge looks broken, so a line that will not fit
    is shortened rather than clipped.
    """
    words = str(text or "").split()
    lines, buf = [], ""
    for word in words:
        trial = (buf + " " + word).strip()
        if buf and d.textlength(trial, font=f) > max_w:
            lines.append(buf)
            buf = word
        else:
            buf = trial
    if buf:
        lines.append(buf)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and d.textlength(last + " ...", font=f) > max_w and " " in last:
            last = last.rsplit(" ", 1)[0]
        lines[-1] = last + " ..."
    out = []
    for line in lines:
        while line and d.textlength(line, font=f) > max_w and " " in line:
            line = line.rsplit(" ", 1)[0]
        out.append(line)
    return [line for line in out if line]


def draw_citation(d, p):
    if p <= 0:
        return
    f_a = font(FONT_B, 28)
    f_b = font(FONT_R, 26)
    x = 70
    y = H - 210
    max_w = W - 140
    for line in fit_lines(d, CITATION[0], f_a, max_w, 1):
        d.text((x, y), line, font=f_a, fill=lerp(BG, (150, 156, 168), p))
    for index, line in enumerate(fit_lines(d, CITATION[1], f_b, max_w, 2)):
        d.text((x, y + 38 + index * 32), line, font=f_b, fill=lerp(BG, (104, 110, 122), p))


def scene_words(scene, duration, timings, index):
    """Real aligned timings when they line up with the scene, else the estimate."""
    words = [w for w in (scene.get("narration") or "").split() if w]
    if timings and index < len(timings) and len(timings[index]) == len(words):
        return [{"w": w, "t": float(pair[0]), "d": max(0.04, float(pair[1]) - float(pair[0]))}
                for w, pair in zip(words, timings[index])]
    return word_times(scene.get("narration", ""), duration)


def render(script, audio, out_path: Path, stills=None, timings=None):
    scenes = script["scenes"]
    durations = [round(float(item["seconds"]), 3) for item in audio]
    if len(durations) != len(scenes):
        raise SystemExit(f"script has {len(scenes)} scenes, audio has {len(durations)}")

    bg = build_background()
    poses = load_poses()
    endcard = build_endcard(bg, poses)
    total = round(sum(durations), 3)
    print(f"CARTOON: {len(scenes)} scenes, {total:.2f}s, {FPS} fps, {W}x{H}", flush=True)

    timeline = []
    acc = 0.0
    for index, (scene, dur) in enumerate(zip(scenes, durations)):
        cart = scene.get("cartoon") or {}
        scene_w = scene_words(scene, dur, timings, index)
        timeline.append({
            "scene": scene,
            "start": acc,
            "dur": dur,
            "words": scene_w,
            "chunks": build_chunks(scene_w, dur),
            "diagram": DIAGRAMS.get(cart.get("diagram") or "myth_plate", d_myth_plate),
            "poses": [(float(a), int(b)) for a, b in (cart.get("poses") or [[0, 3]])],
            "flip": bool(cart.get("flip")),
            "citation": bool(cart.get("citation")),
            "hook": cart.get("hook") or "",
            "hook_text": cart.get("hook_text") or "",
        })
        acc += dur

    def frame_at(t):
        entry = timeline[-1]
        for item in timeline:
            if t < item["start"] + item["dur"]:
                entry = item
                break
        local = t - entry["start"]
        img = bg.copy()
        d = ImageDraw.Draw(img)
        if entry["hook"] in _library.HOOKS and local < _library.HOOK_DUR:
            _library.HOOKS[entry["hook"]](d, local, _library.HOOK_DUR, entry["hook_text"], img)
        else:
            entry["diagram"](d, DIAGRAM_BOX, local, entry["dur"])

        pose_img, since = pose_at(poses, entry["poses"], local, entry["flip"])
        if pose_img is not None:
            rise = int(46 * (1 - ease(since / 0.4)))
            x = max(40, W - pose_img.width - MASCOT_RIGHT_GAP) + int(3 * math.sin(local * 1.35 + 0.6))
            y = MASCOT_BOTTOM - pose_img.height + rise + int(4 * math.sin(local * 2.1))
            img.paste(pose_img, (x, y), pose_img)

        if entry["citation"]:
            draw_citation(d, ease((local - 1.0) / 0.6))

        words = entry["words"]
        if words:
            idx = 0
            for i, w in enumerate(words):
                if local >= w["t"]:
                    idx = i
            draw_caption(d, words, entry["chunks"], idx)

        remaining = total - t
        # The end card used to fade in over the last 2.6 seconds, which on a
        # sixteen second Short is the whole verdict scene: the "what to do
        # instead" words were washed out before anyone could read them (owner,
        # 2026-12-11). It now takes the last second, after the closing line.
        if remaining < 1.1:
            return Image.blend(img, endcard, ease((1.1 - remaining) / 0.45))
        return img

    if stills:
        still_dir = OUT / "stills"
        still_dir.mkdir(parents=True, exist_ok=True)
        for t in stills:
            path = still_dir / f"still_{t:05.2f}.png"
            frame_at(min(t, total - 0.05)).save(path)
            print("still", path, flush=True)
        return None

    frames = int(round(total * FPS))
    video_only = OUT / "cartoon_silent.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", str(video_only)]
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(frames):
        proc.stdin.write(frame_at(n / FPS).tobytes())
        if n % (FPS * 5) == 0:
            print(f"CARTOON: frame {n}/{frames}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed while writing frames")

    # narration only: the reel has no music bed
    audio_list = OUT / "cartoon_audio.txt"
    audio_list.write_text("".join(f"file '{Path(a['file']).resolve()}'\n" for a in audio),
                          encoding="utf-8")
    narration = OUT / "cartoon_narration.m4a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(audio_list), "-c:a", "aac", "-b:a", "192k", str(narration)], check=True)

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_only),
                    "-i", str(narration), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", "-shortest", str(out_path)], check=True)
    print(f"CARTOON: wrote {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)", flush=True)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", default=str(OUT / "script.json"))
    parser.add_argument("--audio-info", default=str(OUT / "audio_info.json"))
    parser.add_argument("--out", default=str(OUT / "cartoon_pilot.mp4"))
    parser.add_argument("--stills", default="")
    parser.add_argument("--timings", default=str(OUT / "word_timings.json"))
    args = parser.parse_args()

    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    audio = json.loads(Path(args.audio_info).read_text(encoding="utf-8"))
    stills = [float(x) for x in args.stills.split(",") if x.strip()] if args.stills else None
    timings = None
    timing_path = Path(args.timings)
    if timing_path.exists():
        timings = json.loads(timing_path.read_text(encoding="utf-8"))
        print(f"CARTOON: real word timings from {timing_path}", flush=True)
    render(script, audio, Path(args.out), stills=stills, timings=timings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
