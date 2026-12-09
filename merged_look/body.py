"""Render our stickman rig as a transparent video layer for HyperFrames.

The body is drawn by our own rig (same push-up targets as the pilots) onto an
RGBA canvas, then encoded to VP9/WebM with an alpha channel, so a HyperFrames
composition can lay its typography, captions, numbers and charts over it.

    python body.py --out assets/body_short.webm --width 900 --height 620 --seconds 44.9 --reps 20

A plan segment may carry "drawing": <path to a lib_a PNG>. That scene is the
drawing itself, laid on the same white slot, instead of the vector rig.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

import stickman_rig as rig

INK = (24, 24, 28, 255)
CLEAR = (0, 0, 0, 0)
WHITE = (255, 255, 255)

# One pose per scene, held still. The owner rejected the moving rig on
# 2026-12-08 ("مش متحركة") and asked for the plain static drawings back, the way
# the stickman library draws them, so a scene shows one pose instead of a
# looping rep. The red chest marker went with it in the same change.
STATIC_PHASE = 0.5  # mid-movement: the pose that reads as the exercise

# Every pose the paper look can draw. More than one video a day uses this, so
# the plan rotates through it instead of the same three poses in the same order.
POSE_BUILDERS = {
    "pushup": lambda p: rig.pushup_targets(0.92 * p, floor=1460.0),
    "squat": lambda p: rig.squat_targets(0.06 + 0.90 * p, floor=1460.0),
    "squat_front": lambda p: rig.squat_front_targets(0.06 + 0.90 * p, floor=1460.0),
    "curl": lambda p: rig.curl_targets(0.08 + 0.86 * p, floor=1460.0),
    "press": lambda p: rig.press_targets(p, floor=1460.0),
    "stretch": lambda p: rig.stretch_targets(p, floor=1460.0),
    "row": lambda p: rig.row_targets(p, floor=1460.0),
    "hinge": lambda p: rig.hinge_targets(p, floor=1460.0),
    "lunge": lambda p: rig.lunge_targets(p, floor=1460.0),
    "run": lambda p: rig.run_targets(p, floor=1460.0),
    "idle": lambda p: rig.squat_targets(0.04, floor=1460.0),
}
SCENES = tuple(POSE_BUILDERS)


def pose_at_phase(scene: str, phase: float):
    """The targets for one pose at a fraction of its movement."""
    builder = POSE_BUILDERS.get(scene) or POSE_BUILDERS["pushup"]
    return builder(phase)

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

# The lib_a look ships drawings, not the rig: one white-background PNG per scene.
# They are loaded once and reused, because a Short asks for the same drawing on
# every frame of its scene.
_DRAWINGS: dict[str, Image.Image] = {}


def drawing_frame(path: str, width: int, height: int) -> Image.Image:
    """One lib_a drawing, fitted into the body slot on the same white ground."""
    source = _DRAWINGS.get(path)
    if source is None:
        # The drawings are transparent PNGs; lay one on white, the way the slot
        # shows it, so a transparent background never comes out black.
        raw = Image.open(path)
        if raw.mode in ("RGBA", "LA", "P"):
            raw = raw.convert("RGBA")
            raw = Image.alpha_composite(Image.new("RGBA", raw.size, (255, 255, 255, 255)), raw)
        source = raw.convert("RGB")
        _DRAWINGS[path] = source
    scale = min(width / source.width, (height * 0.96) / source.height)
    fitted = source.resize(
        (max(1, int(source.width * scale)), max(1, int(source.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", (width, height), WHITE)
    canvas.paste(fitted, ((width - fitted.width) // 2, (height - fitted.height) // 2))
    return canvas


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
    """The moving version of a pose, kept for anything that still animates."""
    cycle = max(0.9, seconds / max(reps, 1))
    phase = (t % cycle) / cycle
    ease = rig.ease_in_out(phase * 2) if phase < 0.5 else 1.0 - rig.ease_in_out((phase - 0.5) * 2)
    return pose_at_phase(scene, ease)


def body_frame(t: float, seconds: float, reps: int, scene: str = "pushup", box=None,
               phase: float | None = None, targets=None) -> Image.Image:
    if targets is None:
        targets = pose_at_phase(scene, phase) if phase is not None else pose_for(scene, t, reps, seconds)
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
    return canvas


CAMERA_ON = os.getenv("CAMERA", "1").strip().lower() not in ("0", "false", "no", "off")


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
            scene, scene_seconds, scene_reps, drawing = "pushup", seconds, reps, ""
            if plan:
                for seg in plan:
                    if seg["start"] <= t < seg["end"]:
                        scene = seg.get("scene", "pushup")
                        scene_seconds = max(1.0, seg["end"] - seg["start"])
                        scene_reps = seg.get("reps", max(1, int(scene_seconds / 2.2)))
                        drawing = seg.get("drawing") or ""
                        break
            if drawing:
                image = None
                if CAMERA_ON and plan:
                    try:
                        import camera

                        image = camera.frame(t, plan, drawing_frame, (width, height))
                    except Exception as err:  # a broken camera must never cost the video
                        print("CAMERA: skipped - %s" % err)
                        image = None
                if image is None:
                    image = drawing_frame(drawing, width, height)
            else:
                image = body_frame(0.0, scene_seconds, scene_reps, scene=scene, box=box_for(width, height, zoom), phase=STATIC_PHASE)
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
