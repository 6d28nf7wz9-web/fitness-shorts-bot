"""Pilot: 10-second animated push-up clip with a climbing rep counter.

1080x1920, 30 fps, keyframed rig (stickman_rig.py), rendered with Pillow and
encoded by ffmpeg. No narration, no upload: this exists to judge the motion.

    python pilot_stickman_clip.py            -> output/stickman_pilot.mp4
"""
import math
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import stickman_rig as rig

W, H, FPS = 1080, 1920, 30
DURATION = 10.0
REPS = 5
FLOOR = 1440.0
OUT = Path("output/stickman_pilot.mp4")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SCALE, ORIGIN, OFFSET = 1.15, (540, 1500), (-55, 0)


def font(px):
    try:
        return ImageFont.truetype(FONT, px)
    except OSError:
        return ImageFont.load_default()


def rep_phase(t: float):
    """Return (dip 0..1, completed reps) for the push-up cycle."""
    cycle = (DURATION - 0.8) / REPS
    local = max(0.0, t - 0.4)
    index = min(REPS - 1, int(local // cycle))
    phase = (local % cycle) / cycle
    # down fast, small hold at the bottom, push up slower
    if phase < 0.35:
        dip = rig.ease_out(phase / 0.35)
    elif phase < 0.5:
        dip = 1.0
    else:
        dip = 1.0 - rig.ease_in_out((phase - 0.5) / 0.5)
    done = index + 1 if phase >= 0.5 else index
    if t < 0.4:
        dip, done = 0.0, 0
    return max(0.0, min(1.0, dip)), done


def frame(t: float) -> Image.Image:
    dip, done = rep_phase(t)
    targets = rig.pushup_targets(dip, floor=FLOOR)
    pose = rig.solve_targets(FIGURE, targets)
    image = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(image)

    ground = (FLOOR - ORIGIN[1]) * SCALE + ORIGIN[1] + OFFSET[1]
    draw.line([(70, ground), (1010, ground)], fill=rig.SOFT, width=6)

    # effort marks above the shoulders at the bottom of a rep
    if dip > 0.75:
        shoulder = targets.shoulder
        for i in range(2):
            draw.arc((shoulder[0] - 150 + i * 46, shoulder[1] - 190,
                      shoulder[0] - 40 + i * 46, shoulder[1] - 80), 300, 360, fill=rig.ACCENT, width=10)

    squash = 1.0 + 0.035 * math.sin(2 * math.pi * dip)
    joints = rig.transform(FIGURE.joints(pose, hip=targets.hip), scale=SCALE,
                           origin=ORIGIN, offset=OFFSET)
    FIGURE.draw(draw, joints, squash=squash)

    # climbing rep counter
    size = 210
    label = f"{done:02d}"
    draw.text((110, 210), label, font=font(size), fill=rig.ACCENT)
    draw.text((118, 210 + size + 6), "REPS", font=font(52), fill=rig.SOFT)

    # progress ticks
    for i in range(REPS):
        x = 110 + i * 62
        colour = rig.ACCENT if i < done else rig.SOFT
        draw.rounded_rectangle((x, 520, x + 44, 536), radius=8, fill=colour)
    return image


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frames = int(DURATION * FPS)
    command = [
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT),
    ]
    started = time.time()
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    for index in range(frames):
        process.stdin.write(frame(index / FPS).tobytes())
    process.stdin.close()
    if process.wait() != 0:
        raise SystemExit("ffmpeg failed")
    elapsed = time.time() - started
    print(f"{OUT}: {DURATION:.1f}s at {W}x{H}, {frames} frames")
    print(f"Render time: {elapsed:.1f}s ({frames / elapsed:.1f} fps), size {OUT.stat().st_size / 1e6:.1f} MB")


FIGURE = rig.Figure.default()

if __name__ == "__main__":
    main()
