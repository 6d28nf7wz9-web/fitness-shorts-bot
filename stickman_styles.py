"""Three visual treatments for the keyframed stickman, for style comparison.

Same motion in every treatment so the only variable is the look:

    A  clean line   - tapered ink strokes, supersampled anti-aliasing, soft
                      floor shadow, no accent colour.
    B  brand two-tone - ink body with the working muscle (chest) in FitFuel red,
                      motion ghosting, subtle background wash.
    C  skia smooth  - BSD-licensed skia-python renderer: filled tapered paths,
                      gradient ink, blurred drop shadow, red accent rim.

Everything is drawn by us; no third-party artwork or fonts beyond DejaVu.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import stickman_rig as rig

W, H = 1080, 1920
FLOOR = 1440.0
SCALE = 1.16
OFFSET = (-60, 60)
SUPERSAMPLE = 2

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(px: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_PATH, px)
    except OSError:
        return ImageFont.load_default()


@dataclass
class Style:
    key: str
    label: str
    ink: tuple[int, int, int]
    accent: tuple[int, int, int]
    background: tuple[int, int, int]
    taper: float = 0.62          # end width / start width
    shadow: bool = True
    ghosts: int = 0
    glow: bool = False
    renderer: str = "pillow"
    ink_light: tuple[int, int, int] | None = None


STYLES = [
    Style("a", "A  clean line", (26, 26, 30), (26, 26, 30), (255, 255, 255), taper=0.66),
    Style("b", "B  brand two-tone", (24, 24, 28), (198, 26, 32), (250, 249, 247),
          taper=0.60, ghosts=2, glow=False),
    Style("c", "C  skia smooth", (30, 32, 40), (204, 30, 38), (255, 255, 255),
          taper=0.55, shadow=True, renderer="skia", ink_light=(86, 92, 108)),
]


# ------------------------------------------------------------------ motion
def rep_phase(t: float, duration: float = 6.0, reps: int = 3):
    cycle = duration / reps
    index = min(reps - 1, int(t // cycle))
    phase = (t % cycle) / cycle
    if phase < 0.32:
        dip = rig.ease_out(phase / 0.32)
    elif phase < 0.46:
        dip = 1.0
    else:
        dip = 1.0 - rig.ease_in_out((phase - 0.46) / 0.54)
    done = index + 1 if phase >= 0.46 else index
    return max(0.0, min(1.0, dip)), done


def pose_at(t: float):
    dip, done = rep_phase(t)
    targets = rig.pushup_targets(dip, floor=FLOOR)
    pose = rig.solve_targets(FIGURE, targets)
    joints = rig.transform(FIGURE.joints(pose, hip=targets.hip), scale=SCALE,
                           origin=(540, 1500), offset=OFFSET)
    joints = rig.shift(joints, rig.centre_x(FIGURE, joints, 1080.0, 80.0))
    ground = (FLOOR - 1500) * SCALE + 1500 + OFFSET[1]
    return joints, dip, done, targets, ground


# ------------------------------------------------------------- geometry
# Width at the near end and the far end of each segment, in pixels. The torso
# widens toward the shoulders, limbs narrow toward the hands and feet, which is
# what separates a drawn figure from a bundle of equal-width lines.
WIDTHS = {
    "torso": (30.0, 46.0),
    "neck": (26.0, 22.0),
    "l_upper_arm": (26.0, 21.0),
    "l_forearm": (21.0, 15.0),
    "r_upper_arm": (26.0, 21.0),
    "r_forearm": (21.0, 15.0),
    "l_thigh": (32.0, 23.0),
    "l_shin": (23.0, 16.0),
    "r_thigh": (32.0, 23.0),
    "r_shin": (23.0, 16.0),
}


def _limb_shapes(joints, figure: rig.Figure, taper: float, thickness_scale: float = 1.0):
    """Tapered quads for every line segment, plus round joints."""
    shapes = []
    for seg in figure._ordered():
        if seg.kind == "circle":
            continue
        (sx, sy), (ex, ey) = joints[seg.name]
        length = math.hypot(ex - sx, ey - sy) or 1.0
        nx, ny = -(ey - sy) / length, (ex - sx) / length
        base = WIDTHS.get(seg.name, (seg.thickness, seg.thickness * taper))
        w0 = base[0] * thickness_scale
        w1 = base[1] * thickness_scale
        quad = [
            (sx + nx * w0 / 2, sy + ny * w0 / 2),
            (ex + nx * w1 / 2, ey + ny * w1 / 2),
            (ex - nx * w1 / 2, ey - ny * w1 / 2),
            (sx - nx * w0 / 2, sy - ny * w0 / 2),
        ]
        shapes.append(("quad", quad, w0, w1))
        shapes.append(("disc", (sx, sy), w0 / 2, w0 / 2))
        shapes.append(("disc", (ex, ey), w1 / 2, w1 / 2))
    return shapes


def _head(joints, figure: rig.Figure):
    seg = next(s for s in figure.segments if s.name == "head")
    (sx, sy), (ex, ey) = joints["head"]
    cx, cy = (sx + ex) / 2, (sy + ey) / 2
    return cx, cy, seg.length / 2


def _chest_highlight(joints, figure: rig.Figure):
    """Accent shape over the chest/upper torso for the two-tone style."""
    (sx, sy), (ex, ey) = joints["torso"]
    t = 0.72
    cx, cy = sx + (ex - sx) * t, sy + (ey - sy) * t
    length = math.hypot(ex - sx, ey - sy) or 1.0
    angle = math.atan2(ey - sy, ex - sx)
    return cx, cy, angle, length


# ------------------------------------------------------------- renderers
def render_pillow(style: Style, t: float) -> Image.Image:
    joints, dip, done, targets, ground = pose_at(t)
    scale = SUPERSAMPLE
    image = Image.new("RGB", (W * scale, H * scale), style.background)
    draw = ImageDraw.Draw(image)

    if style.shadow:
        shadow = Image.new("L", image.size, 0)
        sdraw = ImageDraw.Draw(shadow)
        cx, cy = joints["hip"][0]
        sdraw.ellipse((cx * scale - 330 * scale, ground * scale - 26 * scale,
                       cx * scale + 330 * scale, ground * scale + 26 * scale), fill=90)
        shadow = shadow.filter(ImageFilter.GaussianBlur(16 * scale))
        image.paste(Image.new("RGB", image.size, (0, 0, 0)), (0, 0), shadow)
        draw = ImageDraw.Draw(image)

    def paint(joint_map, alpha_colour, width_scale=1.0, taper=None):
        shapes = _limb_shapes(joint_map, FIGURE, style.taper if taper is None else taper, width_scale)
        for kind, *data in shapes:
            if kind == "quad":
                pts, w0, w1 = data
                draw.polygon([(x * scale, y * scale) for x, y in pts], fill=alpha_colour)
            else:
                (cx, cy), r0, _r1 = data
                draw.ellipse((cx * scale - r0 * scale, cy * scale - r0 * scale,
                              cx * scale + r0 * scale, cy * scale + r0 * scale), fill=alpha_colour)

    if style.ghosts:
        for index in range(style.ghosts, 0, -1):
            past, _d, _done, _t2, _g = pose_at(max(0.0, t - index * 0.055))
            shade = tuple(int(style.background[i] + (style.ink[i] - style.background[i]) * (0.26 / index))
                          for i in range(3))
            paint(past, shade, width_scale=0.92)

    paint(joints, style.ink)

    hx, hy, radius = _head(joints, FIGURE)
    draw.ellipse((hx * scale - radius * scale, hy * scale - radius * scale,
                  hx * scale + radius * scale, hy * scale + radius * scale), fill=style.ink)
    for dx in (-radius * 0.30, radius * 0.28):
        draw.ellipse((hx * scale + dx * scale - 7 * scale, hy * scale - 8 * scale,
                      hx * scale + dx * scale + 7 * scale, hy * scale + 6 * scale),
                     fill=style.background)

    if style.accent != style.ink:
        cx, cy, angle, length = _chest_highlight(joints, FIGURE)
        rx, ry = length * 0.17, 34
        box = (cx * scale - rx * scale, cy * scale - ry * scale,
               cx * scale + rx * scale, cy * scale + ry * scale)
        draw.ellipse(box, fill=style.accent)

    draw.line([(70 * scale, ground * scale), (1010 * scale, ground * scale)],
              fill=(206, 206, 210), width=int(6 * scale))

    _brand_bar(draw, scale, style)
    _counter(draw, scale, done, style)
    return image.resize((W, H), Image.LANCZOS)


def render_skia(style: Style, t: float) -> Image.Image:
    import skia

    joints, dip, done, targets, ground = pose_at(t)
    surface = skia.Surface(W, H)
    canvas = surface.getCanvas()
    canvas.clear(skia.Color(*style.background))

    # soft floor shadow
    shadow_paint = skia.Paint(AntiAlias=True, Color=skia.Color(0, 0, 0, 40),
                              MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 22))
    canvas.drawOval(skia.Rect.MakeLTRB(joints["hip"][0][0] - 330, ground - 26,
                                       joints["hip"][0][0] + 330, ground + 26), shadow_paint)

    def paint(joint_map, colour, width_scale=1.0, gradient=False):
        fill = skia.Paint(AntiAlias=True)
        if gradient:
            fill.setShader(skia.GradientShader.MakeLinear(
                [skia.Point(0, 700), skia.Point(0, 1500)],
                [skia.Color(*style.ink), skia.Color(*(style.ink_light or style.ink))],
            ))
        else:
            fill.setColor(skia.Color(*colour))
        for kind, *data in _limb_shapes(joint_map, FIGURE, style.taper, width_scale):
            path = skia.Path()
            if kind == "quad":
                pts, w0, w1 = data
                path.addPoly([skia.Point(x, y) for x, y in pts], True)
            else:
                (cx, cy), r0, _r1 = data
                path.addCircle(cx, cy, r0)
            canvas.drawPath(path, fill)

    paint(joints, style.ink, gradient=True)

    hx, hy, radius = _head(joints, FIGURE)
    canvas.drawCircle(hx, hy, radius, skia.Paint(AntiAlias=True, Color=skia.Color(*style.ink)))
    eye = skia.Paint(AntiAlias=True, Color=skia.Color(*style.background))
    for dx in (-radius * 0.30, radius * 0.28):
        canvas.drawOval(skia.Rect.MakeLTRB(hx + dx - 8, hy - 9, hx + dx + 8, hy + 7), eye)

    cx, cy, angle, length = _chest_highlight(joints, FIGURE)
    accent_paint = skia.Paint(AntiAlias=True, Color=skia.Color(*style.accent))
    canvas.save()
    canvas.rotate(math.degrees(angle), cx, cy)
    canvas.drawRoundRect(skia.Rect.MakeLTRB(cx - length * 0.16, cy - 30, cx + length * 0.16, cy + 30),
                         24, 24, accent_paint)
    canvas.restore()

    line_paint = skia.Paint(AntiAlias=True, Color=skia.Color(206, 206, 210),
                            Style=skia.Paint.kStroke_Style, StrokeWidth=6,
                            StrokeCap=skia.Paint.kRound_Cap)
    canvas.drawLine(70, ground, 1010, ground, line_paint)

    image = surface.makeImageSnapshot()
    array = image.toarray(colorType=skia.kRGBA_8888_ColorType)
    pil = Image.frombytes("RGBA", (W, H), array).convert("RGB")
    draw = ImageDraw.Draw(pil)
    _brand_bar(draw, 1, style)
    _counter(draw, 1, done, style)
    return pil


def _brand_bar(draw, scale, style):
    draw.rectangle((0, 0, W * scale, 10 * scale), fill=style.accent)


def _counter(draw, scale, done, style):
    draw.text((110 * scale, 210 * scale), f"{done:02d}", font=font(210 * scale), fill=style.accent)
    draw.text((118 * scale, 430 * scale), "REPS", font=font(52 * scale), fill=(150, 150, 156))


def render(style: Style, t: float) -> Image.Image:
    if style.renderer == "skia":
        try:
            return render_skia(style, t)
        except ImportError:
            # skia-python needs libEGL; if the runner lacks it, fall back to the
            # supersampled Pillow path rather than failing the whole reel.
            return render_pillow(style, t)
    return render_pillow(style, t)


FIGURE = rig.Figure.default()
