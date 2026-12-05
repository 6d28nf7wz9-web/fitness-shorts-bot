"""Science layer: anatomy highlight, body-mechanics figure and an animated chart.

All three layers are legally safe for a monetised channel:
  * the anatomy plate is the public-domain Gray's Anatomy figure
    ("Muscles anterior", Mikael Haggstrom, Wikimedia Commons, public domain);
    we only duotone and recolour it, which the licence allows;
  * the mechanics figure is our own keyframed stickman;
  * the chart is drawn here from numbers we choose, no third-party asset.

Every frame is 1080x1920. Nothing here touches the daily Shorts pipeline.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import stickman_rig as rig

W, H = 1080, 1920
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

INK = (24, 24, 28)
PAPER = (252, 251, 249)
ACCENT = (198, 26, 32)
MUTED = (138, 138, 146)
HAIRLINE = (222, 222, 226)

ANATOMY_PATH = Path("assets/anatomy/muscles_anterior.png")
ANATOMY_CREDIT = "Gray's Anatomy plate, public domain (M. Haggstrom, Wikimedia Commons)"


def font(px: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT, px)
    except OSError:
        return ImageFont.load_default()


def _duotone(image: Image.Image, ink=INK, paper=PAPER) -> Image.Image:
    gray = image.convert("L")
    gray = ImageOps.autocontrast(gray, cutoff=1)
    return ImageOps.colorize(gray, black=ink, white=paper).convert("RGB")


def _glow(size, centre, radius, colour=ACCENT):
    """Full-canvas soft radial blob used for the muscle highlight pulse."""
    small = Image.new("L", (160, 160), 0)
    draw = ImageDraw.Draw(small)
    for step in range(40, 0, -1):
        value = int(255 * (1 - step / 40) ** 1.6)
        r = step * 2
        draw.ellipse((80 - r, 80 - r, 80 + r, 80 + r), fill=value)
    blob = small.resize((int(radius * 2), int(radius * 2)), Image.LANCZOS)
    blob = blob.filter(ImageFilter.GaussianBlur(radius * 0.18))
    mask = Image.new("L", size, 0)
    mask.paste(blob, (int(centre[0] - radius), int(centre[1] - radius)))
    layer = Image.new("RGB", size, colour)
    return layer, mask


class Anatomy:
    """Public-domain muscle plate, duotoned, with a pulsing highlight."""

    def __init__(self, path: Path = ANATOMY_PATH, height: int = 1180):
        source = Image.open(path).convert("RGBA")
        background = Image.new("RGBA", source.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(background, source).convert("RGB")
        width = int(flat.width * height / flat.height)
        self.plate = _duotone(flat.resize((width, height), Image.LANCZOS))
        self.x = 60
        self.y = 300
        self.height = height
        self.width = width
        # Chest (pectoralis major) centre, in fractions of the plate.
        self.chest = (self.x + 0.50 * width, self.y + 0.245 * height)
        self.chest_radius = 0.20 * width

    def frame(self, t: float) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        image.paste(self.plate, (self.x, self.y))
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t / 1.6 - math.pi / 2)
        alpha = int(70 + 110 * pulse)
        layer, mask = _glow((W, H), self.chest, self.chest_radius * (1.0 + 0.06 * pulse))
        mask = mask.point(lambda v: int(v * alpha / 255))
        image.paste(layer, (0, 0), mask)
        draw = ImageDraw.Draw(image)

        # leader line + label for the working muscle
        cx, cy = self.chest
        anchor = (cx + self.chest_radius * 0.62, cy - self.chest_radius * 0.28)
        end = (1030, cy - 120)
        elbow = (anchor[0] + 60, end[1])
        draw.line([anchor, elbow, end], fill=ACCENT, width=5, joint="curve")
        draw.ellipse((anchor[0] - 9, anchor[1] - 9, anchor[0] + 9, anchor[1] + 9), fill=ACCENT)
        draw.text((end[0], end[1] - 116), "Pectoralis major", font=font(38), fill=INK, anchor="ra")
        draw.text((end[0], end[1] - 74), "primary mover · push-up", font=font(30, False),
                  fill=(120, 120, 128), anchor="ra")

        _header(draw, "ANATOMY", "The muscle doing the work")
        _footer(draw, ANATOMY_CREDIT)
        return image


class Mechanics:
    """Our own keyframed push-up with joint angle, force arrow and body line."""

    def __init__(self, floor: float = 1460.0):
        self.floor = floor
        self.figure = rig.Figure.default()

    def frame(self, t: float) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        draw = ImageDraw.Draw(image)
        phase = (t % 2.0) / 2.0
        dip = rig.ease_in_out(phase * 2) if phase < 0.5 else 1.0 - rig.ease_in_out((phase - 0.5) * 2)
        targets = rig.pushup_targets(dip, floor=self.floor)
        pose = rig.solve_targets(self.figure, targets)
        joints = rig.transform(self.figure.joints(pose, hip=targets.hip), scale=1.10,
                               origin=(540, 1500), offset=(-65, 100))
        joints = rig.shift(joints, rig.centre_x(self.figure, joints, 1080.0, 90.0))
        ground = (self.floor - 1500) * 1.10 + 1500 + 100

        draw.line([(60, ground), (1020, ground)], fill=HAIRLINE, width=6)

        # neutral-spine guide from the head through the hip to the heels
        head = joints["head"][1]
        heel = joints["r_shin"][1]
        draw.line([head, heel], fill=(210, 210, 214), width=4)
        mid = ((head[0] + heel[0]) / 2, (head[1] + heel[1]) / 2 - 150)
        draw.text((mid[0], mid[1]), "neutral spine", font=font(28, False), fill=(120, 120, 128), anchor="mm")

        self.figure.draw(draw, joints)

        # elbow angle arc
        shoulder = joints["l_upper_arm"][0]
        elbow = joints["l_upper_arm"][1]
        hand = joints["l_forearm"][1]
        a1 = math.degrees(math.atan2(shoulder[1] - elbow[1], shoulder[0] - elbow[0]))
        a2 = math.degrees(math.atan2(hand[1] - elbow[1], hand[0] - elbow[0]))
        v1 = (shoulder[0] - elbow[0], shoulder[1] - elbow[1])
        v2 = (hand[0] - elbow[0], hand[1] - elbow[1])
        norm = math.hypot(*v1) * math.hypot(*v2) or 1.0
        angle = math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / norm))))
        radius = 86
        draw.arc((elbow[0] - radius, elbow[1] - radius, elbow[0] + radius, elbow[1] + radius),
                 min(a1, a2), max(a1, a2), fill=ACCENT, width=7)
        badge = f"{angle:.0f}°"
        bw = draw.textlength(badge, font=font(44))
        bx1, by = 1040, elbow[1]
        draw.rounded_rectangle((bx1 - bw - 34, by - 40, bx1, by + 40), radius=14, fill=ACCENT)
        draw.text((bx1 - 17, by), badge, font=font(44), fill=(255, 255, 255), anchor="rm")

        # ground reaction force at the hands
        hx, hy = joints["r_forearm"][1]
        draw.line([(hx + 34, hy + 10), (hx + 34, hy - 160)], fill=ACCENT, width=8)
        draw.polygon([(hx + 34, hy - 186), (hx + 14, hy - 150), (hx + 54, hy - 150)], fill=ACCENT)
        draw.text((hx + 92, hy - 40), "ground force", font=font(28, False), fill=(120, 120, 128), anchor="la")

        _header(draw, "MECHANICS", "Elbow angle through the rep")
        _footer(draw, "Figure drawn by us")
        return image


class Chart:
    """Animated weekly volume chart, drawn from numbers we choose."""

    WEEKS = ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"]
    VALUES = [12, 14, 13, 16, 18, 17, 21, 24]
    MAX = 30

    def frame(self, t: float, duration: float = 4.0) -> Image.Image:
        image = Image.new("RGB", (W, H), PAPER)
        draw = ImageDraw.Draw(image)
        left, right = 150, 960
        top, bottom = 760, 1500
        progress = min(1.0, t / (duration * 0.75))
        draw.line([(left, top - 40), (left, bottom)], fill=INK, width=4)
        draw.line([(left, bottom), (right, bottom)], fill=INK, width=4)
        for value in range(0, self.MAX + 1, 10):
            y = bottom - (value / self.MAX) * (bottom - top)
            draw.line([(left, y), (right, y)], fill=HAIRLINE, width=3)
            draw.text((left - 24, y), str(value), font=font(30, False), fill=MUTED, anchor="rm")

        slot = (right - left) / len(self.WEEKS)
        points = []
        for index, (week, value) in enumerate(zip(self.WEEKS, self.VALUES)):
            grow = max(0.0, min(1.0, (progress * len(self.WEEKS)) - index))
            height = (value / self.MAX) * (bottom - top) * grow
            x0 = left + index * slot + slot * 0.18
            x1 = left + (index + 1) * slot - slot * 0.18
            colour = ACCENT if index == len(self.WEEKS) - 1 else (58, 60, 70)
            if height > 0:
                draw.rounded_rectangle((x0, bottom - height, x1, bottom), radius=10, fill=colour)
            if grow >= 1.0:
                draw.text(((x0 + x1) / 2, bottom - height - 30), str(value),
                          font=font(32), fill=INK, anchor="mm")
            points.append(((x0 + x1) / 2, bottom - height))
        if progress >= 1.0:
            draw.line(points, fill=ACCENT, width=5, joint="curve")

        draw.text((left, top - 130), "Weekly volume", font=font(52), fill=INK)
        draw.text((left, top - 76), "working sets per week", font=font(32, False), fill=MUTED)
        _header(draw, "PROGRESSION", "Volume climbs week to week")
        _footer(draw, "Chart drawn by us")
        return image


def _header(draw, kicker: str, title: str):
    draw.rectangle((0, 0, W, 10), fill=ACCENT)
    draw.text((90, 150), kicker, font=font(30), fill=ACCENT)
    draw.text((90, 196), title, font=font(56), fill=INK)


def _footer(draw, credit: str):
    draw.text((90, 1830), credit, font=font(24, False), fill=MUTED)
