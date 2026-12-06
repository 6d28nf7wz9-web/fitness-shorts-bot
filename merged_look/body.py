"""Render our stickman rig as a transparent video layer for HyperFrames.

The body is drawn by our own rig (same push-up targets as the pilots) onto an
RGBA canvas, then encoded to VP9/WebM with an alpha channel, so a HyperFrames
composition can lay its typography, captions, numbers and charts over it.

    python body.py --out assets/body_short.webm --width 900 --height 620 --seconds 44.9 --reps 20
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import stickman_rig as rig
import stickman_library as library

INK = (24, 24, 28, 255)
ACCENT = (214, 32, 39, 255)
CLEAR = (0, 0, 0, 0)
WHITE = (255, 255, 255)

# fixed crop box in rig coordinates, taken once so the figure never jitters
BOX = (140.0, 620.0, 1060.0, 1490.0)
FLOOR_Y = 1490.0
BOX_H = 870.0


def box_for(width: int, height: int, zoom: float = 1.0):
    """Crop the world at the clip aspect so the figure is never stretched."""
    w = (BOX_H / zoom) * width / height
    x0 = 540.0 - w / 2.0
    h = BOX_H / zoom
    return (x0, FLOOR_Y - h, x0 + w, FLOOR_Y)

FIGURE = rig.Figure.default()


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


def pose_for(scene: str, t: float, reps: int, seconds: float):
    """One pose per scene: the body follows the script, not one endless loop."""
    cycle = max(0.9, seconds / max(reps, 1))
    phase = (t % cycle) / cycle
    ease = rig.ease_in_out(phase * 2) if phase < 0.5 else 1.0 - rig.ease_in_out((phase - 0.5) * 2)
    if scene == "squat":
        return rig.squat_targets(0.06 + 0.9 * ease, floor=1460.0)
    if scene == "curl":
        return rig.curl_targets(0.08 + 0.86 * ease, floor=1460.0)
    if scene == "idle":
        breath = 0.03 + 0.03 * math.sin(t * 1.6)
        return rig.squat_targets(breath, floor=1460.0)
    return rig.pushup_targets(ease, floor=1460.0)


def body_frame(t: float, seconds: float, reps: int, accent: bool = True, scene: str = "pushup", box=None, targets=None, props=()) -> Image.Image:
    targets = targets if targets is not None else pose_for(scene, t, reps, seconds)
    pose = rig.solve_targets(FIGURE, targets)
    joints = FIGURE.joints(pose, hip=targets.hip)

    x0, y0, x1, y1 = box or BOX
    canvas = Image.new("RGB", (int(x1 - x0), int(y1 - y0)), WHITE)
    draw = ImageDraw.Draw(canvas)

    def pt(p):
        return (p[0] - x0, p[1] - y0)

    # ground line
    draw.line([pt((150, 1460)), pt((1050, 1460))], fill=(150, 150, 156), width=6)
    for seg in FIGURE._ordered():
        (sx, sy), (ex, ey) = joints[seg.name]
        a, b = pt((sx, sy)), pt((ex, ey))
        if seg.kind == "circle":
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            _head(draw, cx, cy, seg.length / 2)
        else:
            _tapered(draw, [a, b], width=seg.thickness)
    if props:
        library._props(draw, props, joints, pt, 1.0)
    if accent:
        # brand red on the working muscle: a soft chest marker that pulses
        shoulder = pt(joints["neck"][1])
        hip = pt(joints["hip"][0])
        cx = shoulder[0] + (hip[0] - shoulder[0]) * 0.42
        cy = shoulder[1] + (hip[1] - shoulder[1]) * 0.42
        pulse = 0.55 + 0.45 * math.sin(t * 3.2)
        r = 26 + 6 * pulse
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(214, 32, 39))
    return canvas


def render(out: Path, width: int, height: int, seconds: float, reps: int, fps: int = 30, plan=None, zoom: float = 1.0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    total = int(round(seconds * fps))
    try:
        for index in range(total):
            t = index / fps
            scene, scene_seconds, scene_reps = "pushup", seconds, reps
            pose_targets = None
            seg_props = ()
            if plan:
                for seg in plan:
                    if seg["start"] <= t < seg["end"]:
                        scene = seg.get("scene", "pushup")
                        scene_seconds = max(1.0, seg["end"] - seg["start"])
                        scene_reps = seg.get("reps", max(1, int(scene_seconds / 2.2)))
                        if seg.get("id"):
                            entry = library.BY_ID[seg["id"]]
                            pose_targets = entry.targets(t - seg["start"])
                            seg_props = entry.props
                        break
            image = body_frame(t, scene_seconds, scene_reps, scene=scene,
                               box=box_for(width, height, zoom), targets=pose_targets,
                               props=seg_props)
            image = image.resize((width, height), Image.LANCZOS).convert("RGB")
            process.stdin.write(image.tobytes())
    finally:
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError("ffmpeg failed while writing the body layer")
    print(f"{out}: {total} frames, {out.stat().st_size / 1e6:.2f} MB")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--width", type=int, default=900)
    parser.add_argument("--height", type=int, default=620)
    parser.add_argument("--seconds", type=float, default=44.9)
    parser.add_argument("--reps", type=int, default=20)
    parser.add_argument("--plan", default="")
    parser.add_argument("--zoom", type=float, default=1.0)
    args = parser.parse_args()
    plan = json.load(open(args.plan)) if args.plan else None
    render(Path(args.out), args.width, args.height, args.seconds, args.reps, plan=plan, zoom=args.zoom)
    return 0


if __name__ == "__main__":
    sys.exit(main())
