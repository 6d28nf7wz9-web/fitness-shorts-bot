"""Presenter layer: the stickman as a narrator, not a performer.

The figure stands in one spot on a paper sheet and talks with a small set of
gestures: point at a figure, count on fingers, open-hand explain, nod, thumbs
up. Same rig as the exercise drawings, so the body reads the same; nothing here
lifts, squats or lies down.

    python presenter.py --sheet poses.png                     # pose contact sheet
    python presenter.py --out assets/presenter.mp4 --plan plan.json --width 620 --height 880
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

import stickman_library as library
import stickman_rig as rig

INK = (24, 24, 28, 255)
WHITE = (255, 255, 255)
RULE = (150, 150, 156)

FIGURE = rig.Figure.default()
FLOOR = library.FLOOR
ARM = library.ARM
LEG = library.LEG
TORSO = library.TORSO


@dataclass(frozen=True)
class Pose:
    """One presenter pose. Angles are screen degrees: 0 right, 90 down, -90 up."""
    height: float = LEG
    hip_x: float = 540.0
    torso: float = -90.0
    head: float = 0.0
    hand_l: tuple = (58.0, 0.86)
    hand_r: tuple = (122.0, 0.86)
    bend_l: float = 1.0
    bend_r: float = 1.0
    foot_l: tuple = (84.0, 1.0)
    foot_r: tuple = (97.0, 1.0)


def mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def blend(a: Pose, b: Pose, u: float) -> Pose:
    def pair(x, y):
        return (mix(x[0], y[0], u), mix(x[1], y[1], u))

    return Pose(
        height=mix(a.height, b.height, u),
        hip_x=mix(a.hip_x, b.hip_x, u),
        torso=mix(a.torso, b.torso, u),
        head=mix(a.head, b.head, u),
        hand_l=pair(a.hand_l, b.hand_l),
        hand_r=pair(a.hand_r, b.hand_r),
        bend_l=mix(a.bend_l, b.bend_l, u),
        bend_r=mix(a.bend_r, b.bend_r, u),
        foot_l=pair(a.foot_l, b.foot_l),
        foot_r=pair(a.foot_r, b.foot_r),
    )


def targets_for(p: Pose) -> rig.Targets:
    hip = (p.hip_x, FLOOR - p.height)
    t = math.radians(p.torso)
    shoulder = (hip[0] + TORSO * math.cos(t), hip[1] + TORSO * math.sin(t))

    def hand(spec):
        a, r = spec
        return (shoulder[0] + ARM * r * math.cos(math.radians(a)),
                shoulder[1] + ARM * r * math.sin(math.radians(a)))

    def foot(spec):
        a, r = spec
        return (hip[0] + LEG * r * math.cos(math.radians(a)),
                min(hip[1] + LEG * r * math.sin(math.radians(a)), FLOOR))

    return rig.Targets(
        hip=hip,
        shoulder=shoulder,
        head_dir=math.radians(p.torso + p.head),
        hand_l=hand(p.hand_l),
        hand_r=hand(p.hand_r),
        foot_l=foot(p.foot_l),
        foot_r=foot(p.foot_r),
        arm_bend=p.bend_l,
        arm_bend_r=p.bend_r,
        leg_bend=-1.0,
    )


POSES: dict[str, Pose] = {
    "idle": Pose(),
    # arm out toward the sheet, chest turned a little that way
    "point": Pose(torso=-86.0, head=4.0, hand_r=(-22.0, 1.0), bend_r=1.0, hand_l=(70.0, 0.8)),
    "point_high": Pose(torso=-85.0, head=7.0, hand_r=(-48.0, 0.99), bend_r=1.0, hand_l=(70.0, 0.8)),
    # open palm, explaining: both hands up and out toward the sheet
    "open": Pose(torso=-87.0, head=3.0, hand_r=(-12.0, 0.95), hand_l=(18.0, 0.92),
                 bend_r=1.0, bend_l=-1.0),
    # counting on fingers: forearm up in front of the chest, elbow down
    "count": Pose(torso=-88.0, head=-2.0, hand_r=(36.0, 0.52), bend_r=-1.0, hand_l=(74.0, 0.8)),
    # thumbs up: hand up beside the shoulder, thumb stroke drawn on top
    "thumbs": Pose(torso=-89.0, head=-4.0, hand_r=(-14.0, 0.42), bend_r=-1.0, hand_l=(74.0, 0.8)),
}

FINGERS = {"point": 1, "point_high": 1, "open": 4, "count": 3, "thumbs": 1, "idle": 0}


def breath(t: float) -> Pose:
    """A presenter still has to breathe, or it reads as a frozen image."""
    lift = 2.0 * math.sin(2 * math.pi * t / 3.4)
    sway = 1.4 * math.sin(2 * math.pi * t / 5.1 + 0.7)
    return Pose(height=LEG + lift, hip_x=540.0 + sway,
                torso=-90.0 + 1.2 * math.sin(2 * math.pi * t / 4.3),
                hand_l=(58.0 + 2.0 * sway, 0.86), hand_r=(122.0 + 2.0 * sway, 0.86))


def ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def state_at(gesture: str, t: float, dur: float) -> tuple[Pose, float, str]:
    """Blend idle -> gesture -> idle across one scene.

    Returns (pose, finger progress 0..1, gesture actually showing).
    """
    base = breath(t)
    if gesture not in POSES:
        gesture = "idle"
    pose = POSES.get(gesture, Pose())
    nod = 0.0
    if t < 0.85:
        nod = math.sin(math.pi * (t / 0.85)) * 7.0
    hold = 0.5 + 0.5 * math.cos(2 * math.pi * t / 2.6)

    rise = ease(t / 0.55)
    fall = ease((dur - t) / 0.6) if dur > 1.2 else 1.0
    amount = 0.0 if gesture == "idle" else min(rise, fall)
    blended = blend(base, pose, amount)
    if gesture in ("count", "thumbs"):
        blended = blend(blended, pose, 0.16 * hold)
    blended = Pose(**{**blended.__dict__, "head": blended.head + nod})
    fingers = amount * (0.4 + 0.6 * hold) if gesture != "idle" else 0.0
    return blended, fingers, gesture


def _tapered(draw, points, width=26, color=INK):
    points = [tuple(p) for p in points]
    spans = max(1, len(points) - 1)
    for index in range(spans):
        a, b = points[index], points[index + 1]
        w = width * (1.0 - 0.3 * index / spans)
        draw.line([a, b], fill=color, width=max(2, int(round(w))))
        r = w / 2
        draw.ellipse((a[0] - r, a[1] - r, a[0] + r, a[1] + r), fill=color)
    r = width * 0.66 / 2
    end = points[-1]
    draw.ellipse((end[0] - r, end[1] - r, end[0] + r, end[1] + r), fill=color)


def _head(draw, cx, cy, r=54):
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=INK)
    for dx in (-19, 19):
        draw.ellipse((cx + dx - 8, cy - 9, cx + dx + 8, cy + 6), fill=WHITE)


def _fingers(draw, hand, forearm_angle, kind, progress, scale=1.0):
    """Short strokes off the hand so a raised hand reads as a hand."""
    count = FINGERS.get(kind, 0)
    if not count or progress <= 0.02:
        return
    if kind == "thumbs":
        length = 30 * scale
        angle = forearm_angle - math.pi / 2
        tip = (hand[0] + length * math.cos(angle), hand[1] + length * math.sin(angle))
        draw.line([hand, tip], fill=INK, width=max(3, int(9 * scale)))
        r = 5 * scale
        draw.ellipse((tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r), fill=INK)
        return
    shown = count if count == 1 else max(1, int(round(count * min(1.0, progress * 1.25))))
    if kind == "count":
        # a counting hand holds its fingers up, whatever the forearm does
        span = math.radians(40)
        spread = [(-span / 2 + span * i / max(1, count - 1)) for i in range(count)]
        length, base = 28 * scale, -math.pi / 2
    elif count == 1:
        spread, length, base = [0.0], 34 * scale, forearm_angle
    else:
        span = math.radians(34)
        spread = [(-span / 2 + span * i / max(1, count - 1)) for i in range(count)]
        length, base = 26 * scale, forearm_angle
    for index, offset in enumerate(spread):
        if index >= shown:
            continue
        angle = base + offset
        tip = (hand[0] + length * math.cos(angle), hand[1] + length * math.sin(angle))
        draw.line([hand, tip], fill=INK, width=max(3, int(8 * scale)))
        r = 4.5 * scale
        draw.ellipse((tip[0] - r, tip[1] - r, tip[0] + r, tip[1] + r), fill=INK)


BOX = (300.0, 646.0, 800.0, 1500.0)


def box_for(width: int, height: int, zoom: float = 1.0):
    h = (BOX[3] - BOX[1]) / zoom
    w = h * width / height
    cx = (BOX[0] + BOX[2]) / 2
    return (cx - w / 2, BOX[3] - h, cx + w / 2, BOX[3])


def frame(pose: Pose, fingers: float, kind: str, box, scale: float = 1.0) -> Image.Image:
    targets = targets_for(pose)
    solved = rig.solve_targets(FIGURE, targets)
    joints = FIGURE.joints(solved, hip=targets.hip)
    x0, y0, x1, y1 = box
    canvas = Image.new("RGB", (int(x1 - x0), int(y1 - y0)), WHITE)
    draw = ImageDraw.Draw(canvas)

    def pt(p):
        return (p[0] - x0, p[1] - y0)

    draw.line([pt((x0 + 24, FLOOR + 2)), pt((x1 - 24, FLOOR + 2))], fill=RULE, width=6)
    for seg in FIGURE._ordered():
        (sx, sy), (ex, ey) = joints[seg.name]
        a, b = pt((sx, sy)), pt((ex, ey))
        if seg.kind == "circle":
            _head(draw, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, seg.length / 2)
        else:
            _tapered(draw, [a, b], width=seg.thickness * scale)
    (fx0, fy0), (fx1, fy1) = joints["r_forearm"]
    _fingers(draw, pt((fx1, fy1)), math.atan2(fy1 - fy0, fx1 - fx0), kind, fingers, scale)
    return canvas


def render(out: Path, width: int, height: int, plan, fps: int = 30, zoom: float = 1.0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    total = max(seg["end"] for seg in plan)
    command = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
               "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-pix_fmt", "yuv420p", str(out)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    box = box_for(width, height, zoom)
    frames = int(round(total * fps))
    try:
        for index in range(frames):
            t = index / fps
            seg = plan[-1]
            for candidate in plan:
                if candidate["start"] <= t < candidate["end"]:
                    seg = candidate
                    break
            dur = max(0.8, seg["end"] - seg["start"])
            pose, fingers, kind = state_at(seg.get("gesture", "idle"), t - seg["start"], dur)
            image = frame(pose, fingers, kind, box)
            process.stdin.write(image.resize((width, height), Image.LANCZOS).tobytes())
    finally:
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError("ffmpeg failed while writing the presenter layer")
    print(f"{out}: {frames} frames, {out.stat().st_size / 1e6:.2f} MB")


def sheet(out: Path) -> None:
    names = list(POSES) + ["count_bend_up", "thumbs_bend_up", "point_high"]
    cols, cell_w, cell_h = 4, 340, 480
    rows = (len(names) + cols - 1) // cols
    image = Image.new("RGB", (cols * cell_w, rows * cell_h), WHITE)
    draw = ImageDraw.Draw(image)
    box = BOX
    for index, name in enumerate(names):
        pose = POSES.get(name.replace("_bend_up", ""), Pose())
        if name.endswith("_bend_up"):
            pose = Pose(**{**pose.__dict__, "bend_r": 1.0})
        fingers, kind = (1.0, name.replace("_bend_up", ""))
        tile = frame(pose, fingers, kind, box)
        tile = tile.resize((cell_w, int(cell_w * tile.height / tile.width)), Image.LANCZOS)
        col, row = index % cols, index // cols
        image.paste(tile, (col * cell_w, row * cell_h))
        draw.text((col * cell_w + 10, row * cell_h + 6), name, fill=INK)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    print(f"{out}: {len(names)} poses")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    parser.add_argument("--sheet", default="")
    parser.add_argument("--plan", default="")
    parser.add_argument("--width", type=int, default=500)
    parser.add_argument("--height", type=int, default=850)
    parser.add_argument("--zoom", type=float, default=1.0)
    args = parser.parse_args()
    if args.sheet:
        sheet(Path(args.sheet))
        return 0
    plan = json.load(open(args.plan)) if args.plan else [
        {"start": 0.0, "end": 3.0, "gesture": "point"},
        {"start": 3.0, "end": 6.0, "gesture": "count"},
        {"start": 6.0, "end": 9.0, "gesture": "thumbs"},
    ]
    render(Path(args.out or "assets/presenter.mp4"), args.width, args.height, plan, zoom=args.zoom)
    return 0


if __name__ == "__main__":
    sys.exit(main())
