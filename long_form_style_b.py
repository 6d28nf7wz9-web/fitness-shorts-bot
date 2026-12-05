"""Style B for long-form: ink body, brand red accent, plus the science cards.

The long-form stickman scenes in `long_form_anim` keep their motion and their
variety; this module only changes how they are drawn (tapered ink strokes, solid
head with paper eyes, paper background, brand bar) and adds three science cards
that take over a beat when the narration earns it: an anatomy panel, a
mechanics panel and a progression chart.

    from long_form_style_b import frame_for_beat, mark_science
"""
from __future__ import annotations

import re

from PIL import Image, ImageDraw, ImageFont

import long_form_anim as anim

W, H = 1920, 1080
INK = (24, 24, 28)
ACCENT = (198, 26, 32)
PAPER = (252, 251, 249)
SOFT = (150, 150, 156)
MUTED = (138, 138, 146)

BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

_fonts: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def font(px: int, bold: bool = True):
    key = (px, bold)
    if key not in _fonts:
        try:
            _fonts[key] = ImageFont.truetype(BOLD if bold else REGULAR, px)
        except OSError:
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


# ------------------------------------------------------------ style B drawing
def _tapered(draw, points, width=26, color=INK):
    """Rounded stroke that narrows toward the far end of the limb."""
    points = [tuple(p) for p in points]
    spans = max(1, len(points) - 1)
    for index in range(spans):
        a, b = points[index], points[index + 1]
        w = width * (1.0 - 0.32 * index / spans)
        draw.line([a, b], fill=color, width=max(2, int(round(w))))
        r = w / 2
        draw.ellipse((a[0] - r, a[1] - r, a[0] + r, a[1] + r), fill=color)
    r = width * 0.68 / 2
    end = points[-1]
    draw.ellipse((end[0] - r, end[1] - r, end[0] + r, end[1] + r), fill=color)


def _head(draw, cx, cy, r=54):
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=INK)
    for dx in (-19, 19):
        draw.ellipse((cx + dx - 7, cy - 8, cx + dx + 7, cy + 5), fill=PAPER)


def _label(draw, text, xy, size=52, color=ACCENT, anchor="mm"):
    draw.text(xy, str(text), font=font(size), fill=color, anchor=anchor)


def _install():
    """Point the shared scene library at the style B drawing primitives."""
    anim._limb = _tapered
    anim._head = _head
    anim._label = _label
    anim.INK = INK
    anim.ACCENT = ACCENT
    anim.SOFT = SOFT
    anim.BG = PAPER


_install()


def _brand(image: Image.Image) -> Image.Image:
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, W, 12), fill=ACCENT)
    draw.rectangle((0, H - 8, W, H), fill=INK)
    return image


def stickman_frame(scene: str, t: float, duration: float, size=(W, H)) -> Image.Image:
    return _brand(anim.frame_for(scene, t, duration, size=size))


# ---------------------------------------------------------------- science cards
_PANELS = {}


def _panel(kind: str):
    if kind not in _PANELS:
        import science_layer as sl

        _PANELS[kind] = {"anatomy": sl.Anatomy, "mechanics": sl.Mechanics, "chart": sl.Chart}[kind]()
    return _PANELS[kind]


CARD_TITLES = {
    "anatomy": ("THE SCIENCE", "Where the work happens"),
    "mechanics": ("THE SCIENCE", "Form: elbow angle through the rep"),
    "chart": ("THE SCIENCE", "Weekly volume climbs"),
}


def _wrap(draw, text: str, f, width: float) -> list[str]:
    words, lines, line = (text or "").split(), [], ""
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


def science_card(kind: str, t: float, duration: float, text: str = "", size=(W, H)) -> Image.Image:
    image = Image.new("RGB", size, PAPER)
    draw = ImageDraw.Draw(image)
    panel = _panel(kind)
    frame = panel.frame(t, duration) if kind == "chart" else panel.frame(t)
    height = size[1] - 80
    width = int(1080 * height / 1920)
    frame = frame.resize((width, height), Image.LANCZOS)
    px = size[0] - width - 60
    image.paste(frame, (px, 40))
    draw.rectangle((px - 6, 40, px, 40 + height), fill=INK)

    kicker, title = CARD_TITLES.get(kind, ("THE SCIENCE", kind.title()))
    left = 90
    draw.text((left, 210), kicker, font=font(32), fill=ACCENT)
    y = 265
    for line in _wrap(draw, title, font(64), px - left - 70):
        draw.text((left, y), line, font=font(64), fill=INK)
        y += 74
    y += 24
    body = font(30, bold=False)
    for line in _wrap(draw, text, body, px - left - 70)[:6]:
        draw.text((left, y), line, font=body, fill=MUTED)
        y += 44
    draw.text((left, size[1] - 90), "Figure and chart drawn by us. Gray's Anatomy plate: public domain.",
              font=font(22, bold=False), fill=SOFT)
    return _brand(image)


# ------------------------------------------------------------- beat selection
_RULES = (
    ("anatomy", r"protein|amino|muscle (?:tissue|fibre|fiber|protein)|build muscle|hypertroph"),
    ("mechanics", r"press|overload|form|lift|rep|technique|squat"),
    ("chart", r"progress|week|consistent|volume|results"),
)


def mark_science(grouped: list[dict]) -> list[dict]:
    """Tag up to three beats to hand the screen to a science card."""
    taken: set[int] = set()
    for kind, pattern in _RULES:
        choice = None
        for index, beat in enumerate(grouped):
            if index in taken or index == 0:
                continue
            if re.search(pattern, beat.get("text", "").lower()):
                choice = index
                break
        if choice is None:
            for index in range(1, len(grouped)):
                if index not in taken:
                    choice = index
                    break
        if choice is not None:
            grouped[choice]["science"] = kind
            taken.add(choice)
    return grouped


def frame_for_beat(beat: dict, t: float, duration: float, size=(W, H)) -> Image.Image:
    kind = beat.get("science")
    if kind:
        return science_card(kind, t, duration, beat.get("text", ""), size=size)
    return stickman_frame(beat.get("scene", "idle"), t, duration, size=size)
