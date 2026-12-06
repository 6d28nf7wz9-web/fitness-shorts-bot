"""Native landscape (1920x1080) science panels for the long-form.

Three panels, drawn at the frame's own aspect ratio instead of a portrait card
scaled into it: an anatomy panel, a mechanics panel and a progression chart.
Same palette and same assets as the portrait pilots.

    python science_landscape.py --out assets   ->  sci_anatomy_l.mp4, sci_mechanics_l.mp4, sci_chart_l.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

import science_layer as sl
import stickman_rig as rig

W, H = 1920, 1080
INK, ACCENT, PAPER, MUTED, SOFT = sl.INK, sl.ACCENT, sl.PAPER, (138, 138, 146), (150, 150, 156)


def _wrap(draw, text, f, width):
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=f) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _copy_block(draw, kicker, title, body, x, y, width):
    draw.text((x, y), kicker, font=sl.font(30), fill=ACCENT)
    cursor = y + 56
    for line in _wrap(draw, title, sl.font(66), width):
        draw.text((x, cursor), line, font=sl.font(66), fill=INK)
        cursor += 76
    cursor += 24
    for line in _wrap(draw, body, sl.font(32, False), width)[:6]:
        draw.text((x, cursor), line, font=sl.font(32, False), fill=MUTED)
        cursor += 46


def _chrome(draw, tag):
    draw.rectangle((0, 0, W, 12), fill=ACCENT)
    draw.rectangle((0, H - 8, W, H), fill=INK)
    draw.text((90, 70), tag, font=sl.font(26), fill=ACCENT)


class AnatomyLandscape:
    """Muscle loss on a crash diet: the same body before and after."""

    BODY = ("Protein is the raw material your body rebuilds muscle from. "
            "In a calorie deficit that raw material is scarce, so the muscle you already have is what gets broken down.")

    def __init__(self):
        self.plate_source = sl.Anatomy()

    def frame(self, t: float) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        height = 620
        plate = self.plate_source.plate.resize(
            (int(self.plate_source.plate.width * height / self.plate_source.plate.height), height), Image.LANCZOS)
        faded = Image.blend(plate, Image.new("RGB", plate.size, PAPER), 0.55)

        gap = 150
        total = plate.width * 2 + gap
        left_x = W - 90 - total
        y = 170
        image.paste(plate, (left_x, y))
        image.paste(faded, (left_x + plate.width + gap, y))

        draw = ImageDraw.Draw(image)
        chest = (left_x + 0.50 * plate.width, y + 0.30 * plate.height)
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t / 1.6 - math.pi / 2)
        layer, mask = sl._glow((W, H), chest, 0.16 * plate.width * (1.0 + 0.06 * pulse))
        mask = mask.point(lambda v: int(v * (50 + 90 * pulse) / 255))
        image.paste(layer, (0, 0), mask)

        label_y = y + height + 26
        draw.text((left_x, label_y), "TODAY", font=sl.font(30), fill=INK)
        draw.text((left_x, label_y + 42), "muscle you have", font=sl.font(24, False), fill=MUTED)
        right_x = left_x + plate.width + gap
        draw.text((right_x, label_y), "AFTER A CRASH DIET", font=sl.font(30), fill=INK)
        draw.text((right_x, label_y + 42), "muscle broken down for energy", font=sl.font(24, False), fill=MUTED)

        ax0 = left_x + plate.width + 26
        ax1 = right_x - 26
        ay = y + height * 0.45
        draw.line([(ax0, ay), (ax1, ay)], fill=ACCENT, width=7)
        draw.polygon([(ax1, ay), (ax1 - 26, ay - 16), (ax1 - 26, ay + 16)], fill=ACCENT)
        draw.text(((ax0 + ax1) / 2, ay - 56), "lose it", font=sl.font(26), fill=ACCENT, anchor="ma")

        _chrome(draw, "ANATOMY")
        _copy_block(draw, "THE SCIENCE", "Muscle is what a crash diet costs",
                    copy_for("anatomy", self.BODY), 90, 300, left_x - 200)
        draw.text((90, H - 80), sl.ANATOMY_CREDIT, font=sl.font(22, False), fill=SOFT)
        return image


class MechanicsLandscape:
    BODY = ("Overload means a little more than last time: one cleaner rep, one more rep, a little more load. "
            "The elbow angle is the honest measure of how much of the rep you actually control.")

    def __init__(self):
        self.figure = rig.Figure.default()

    def frame(self, t: float) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        draw = ImageDraw.Draw(image)
        phase = (t % 2.4) / 2.4
        dip = rig.ease_in_out(phase * 2) if phase < 0.5 else 1.0 - rig.ease_in_out((phase - 0.5) * 2)
        targets = rig.pushup_targets(dip, floor=1460.0)
        pose = rig.solve_targets(self.figure, targets)
        joints = self.figure.joints(pose, hip=targets.hip)
        x0, y0, x1, y1 = rig.bounds(self.figure, joints)
        scale = min(780.0 / (x1 - x0), 430.0 / (y1 - y0))
        joints = {k: (((a[0] - x0) * scale + 120, (a[1] - y0) * scale + 470),
                      ((b[0] - x0) * scale + 120, (b[1] - y0) * scale + 470)) for k, (a, b) in joints.items()}
        ground = 470 + (1460.0 - y0) * scale
        draw.line([(90, ground), (960, ground)], fill=(226, 226, 230), width=5)
        for seg in self.figure._ordered():
            (sx, sy), (ex, ey) = joints[seg.name]
            if seg.kind == "circle":
                r = seg.length * scale / 2
                cx, cy = (sx + ex) / 2, (sy + ey) / 2
                draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=INK)
                for dx in (-0.34 * r, 0.34 * r):
                    draw.ellipse((cx + dx - 6, cy - 8, cx + dx + 6, cy + 5), fill=PAPER)
            else:
                draw.line([(sx, sy), (ex, ey)], fill=INK, width=max(4, int(seg.thickness * scale)))
                r = seg.thickness * scale / 2
                for px, py in ((sx, sy), (ex, ey)):
                    draw.ellipse((px - r, py - r, px + r, py + r), fill=INK)

        shoulder = joints["l_upper_arm"][0]
        elbow = joints["l_upper_arm"][1]
        hand = joints["l_forearm"][1]
        v1 = (shoulder[0] - elbow[0], shoulder[1] - elbow[1])
        v2 = (hand[0] - elbow[0], hand[1] - elbow[1])
        norm = math.hypot(*v1) * math.hypot(*v2) or 1.0
        angle = math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / norm))))
        a1 = math.degrees(math.atan2(v1[1], v1[0]))
        a2 = math.degrees(math.atan2(v2[1], v2[0]))
        radius = 70
        draw.arc((elbow[0] - radius, elbow[1] - radius, elbow[0] + radius, elbow[1] + radius),
                 min(a1, a2), max(a1, a2), fill=ACCENT, width=7)
        badge = f"{angle:.0f}deg"
        bw = draw.textlength(badge, font=sl.font(40))
        bx, by = elbow[0] - bw - 150, elbow[1] - 120
        draw.line([(bx + bw + 20, by + 6), (elbow[0] - radius * 0.72, elbow[1] - radius * 0.72)],
                  fill=ACCENT, width=5)
        draw.rounded_rectangle((bx, by - 34, bx + bw + 30, by + 34), radius=12, fill=ACCENT)
        draw.text((bx + 15, by), badge, font=sl.font(40), fill=(255, 255, 255), anchor="lm")

        _chrome(draw, "MECHANICS")
        _copy_block(draw, "THE SCIENCE", "Form: elbow angle through the rep", copy_for("mechanics", self.BODY), 1020, 260, 800)
        draw.text((90, H - 80), "Figure drawn by us", font=sl.font(22, False), fill=SOFT)
        return image


class ChartLandscape:
    WEEKS = ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"]
    VALUES = [12, 14, 13, 16, 18, 17, 21, 24]
    MAX = 30

    def frame(self, t: float) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        draw = ImageDraw.Draw(image)
        left, right, top, bottom = 220, 1760, 470, 880
        progress = min(1.0, t / 6.0)
        draw.line([(left, top - 30), (left, bottom)], fill=INK, width=4)
        draw.line([(left, bottom), (right, bottom)], fill=INK, width=4)
        for value in range(0, self.MAX + 1, 10):
            y = bottom - (value / self.MAX) * (bottom - top)
            draw.line([(left, y), (right, y)], fill=(232, 232, 236), width=3)
            draw.text((left - 26, y), str(value), font=sl.font(30, False), fill=MUTED, anchor="rm")
        slot = (right - left) / len(self.WEEKS)
        points = []
        for index, (week, value) in enumerate(zip(self.WEEKS, self.VALUES)):
            grow = max(0.0, min(1.0, progress * len(self.WEEKS) - index))
            height = (value / self.MAX) * (bottom - top) * grow
            x0 = left + index * slot + slot * 0.2
            x1 = left + (index + 1) * slot - slot * 0.2
            colour = ACCENT if index == len(self.WEEKS) - 1 else (58, 60, 70)
            if height > 0:
                draw.rounded_rectangle((x0, bottom - height, x1, bottom), radius=10, fill=colour)
            if grow >= 1.0:
                draw.text(((x0 + x1) / 2, bottom - height - 34), str(value), font=sl.font(32), fill=INK, anchor="mm")
            draw.text(((x0 + x1) / 2, bottom + 34), week, font=sl.font(28, False), fill=MUTED, anchor="mm")
            points.append(((x0 + x1) / 2, bottom - height))
        if progress >= 1.0:
            draw.line(points, fill=ACCENT, width=5, joint="curve")
        _chrome(draw, "PROGRESSION")
        _copy_block(draw, "THE SCIENCE", "Weekly volume climbs",
                    copy_for("chart", "Small increases, week after week, are what move the line."),
                    90, 170, 1500)
        draw.text((90, H - 80), "Chart drawn by us", font=sl.font(22, False), fill=SOFT)
        return image


PANELS = {"anatomy": AnatomyLandscape, "mechanics": MechanicsLandscape, "chart": ChartLandscape}
COPY: dict[str, str] = {}


def copy_for(kind: str, fallback: str) -> str:
    return COPY.get(kind) or fallback


def render(kind: str, out: Path, seconds: float = 8.0, fps: int = 30) -> None:
    panel = PANELS[kind]()
    out.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        for index in range(int(round(seconds * fps))):
            process.stdin.write(panel.frame(index / fps).tobytes())
    finally:
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError(f"ffmpeg failed for {kind}")
    print(f"{out}: {seconds}s, {out.stat().st_size / 1e6:.2f} MB")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="assets")
    parser.add_argument("--seconds", type=float, default=8.0)
    parser.add_argument("--copy", default="")
    args = parser.parse_args()
    if args.copy:
        COPY.update(json.load(open(args.copy)))
    base = Path(args.out)
    for kind in PANELS:
        render(kind, base / f"sci_{kind}_l.mp4", args.seconds)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
