"""Build the cinematic plates from the approved frame, with no network call.

The owner approved this look on 2026-12-07 from one filmed frame of the
character in the dark gym: `reference.png`. Generating a new frame per beat
needs a paid image API, and he ruled paid APIs out ("image-to-video is out
unless it is free"), so every plate is cut from that one approved frame: a
different framing per beat, and for the opening beat a split screen that puts
the two hook states side by side in the same gym, with the same character and
the same light.

Nothing here talks to a model. It is Pillow, a few hundred milliseconds per
video.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / "reference.png"

SIZE = (1080, 1920)

# Framing per beat: (zoom, centre x, centre y) as fractions of the frame.
# Beat 1 is the hook and ignores this, since it is built as a split screen.
FRAMINGS = (
    (1.00, 0.50, 0.50),
    (1.06, 0.50, 0.46),
    (1.24, 0.46, 0.44),
    (1.00, 0.50, 0.52),
    (1.16, 0.55, 0.48),
)

# Hook screens: the two states stand on the gym floor either side of the
# presenter, clear of his head, of the counter and of the caption band.
SCREEN_LEFT = (62, 800, 482, 1360)
SCREEN_RIGHT = (598, 800, 1018, 1360)
SCREEN_RADIUS = 18


def _framed(reference: Image.Image, zoom: float, cx: float, cy: float) -> Image.Image:
    width, height = reference.size
    crop_w, crop_h = int(width / zoom), int(height / zoom)
    left = int(min(max(cx * width - crop_w / 2, 0), width - crop_w))
    top = int(min(max(cy * height - crop_h / 2, 0), height - crop_h))
    return reference.crop((left, top, left + crop_w, top + crop_h)).resize(SIZE, Image.LANCZOS)


def screen_variant(pair: Image.Image) -> Image.Image:
    """White paper and dark ink become a dark screen with light ink.

    The saturated red accent is left alone, so the "worked" and "did not"
    signal survives the inversion instead of turning into a different colour.
    """
    hsv = pair.convert("RGB").convert("HSV")
    hue, sat, value = hsv.split()
    # Paper lands on charcoal rather than black, so the board reads as a lit
    # surface in the room instead of a hole cut in the frame.
    inverted = value.point(lambda p: 20 + int((255 - p) * 0.80))
    keep = sat.point(lambda p: 255 if p > 120 else 0)
    merged = Image.composite(value, inverted, keep)
    return Image.merge("HSV", (hue, sat, merged)).convert("RGB")


def _paste_screen(plate: Image.Image, screen: Image.Image, box) -> None:
    """Stand one state board on the gym floor: frame, rim light, warm halo."""
    x0, y0, x1, y1 = box
    size = (x1 - x0, y1 - y0)
    panel = screen.resize(size, Image.LANCZOS)

    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1],
                                           radius=SCREEN_RADIUS, fill=255)

    # warm halo, as if the lamp were catching the board's edge
    halo = Image.new("L", size, 0)
    ImageDraw.Draw(halo).rounded_rectangle([-6, -6, size[0] + 6, size[1] + 6],
                                           radius=SCREEN_RADIUS + 6, fill=110)
    halo = halo.filter(ImageFilter.GaussianBlur(34))
    warm = Image.new("RGB", size, (255, 176, 112))
    plate.paste(warm, (x0, y0), halo)

    # the board itself, with a thin rim so it is a made object, not a cut-out
    board = Image.new("RGB", size, (18, 21, 26))
    board.paste(panel, (0, 0), mask)
    draw = ImageDraw.Draw(board)
    draw.rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=SCREEN_RADIUS,
                           outline=(255, 190, 122), width=2)
    draw.line([(SCREEN_RADIUS, 1), (size[0] - SCREEN_RADIUS, 1)],
              fill=(255, 214, 170), width=3)

    # Slight perspective: the top edge is further away than the bottom, so the
    # board sits on the floor instead of floating flat against the lens.
    inset = 14
    quad = (inset, 0, 0, size[1], size[0], size[1], size[0] - inset, 0)
    board = board.transform(size, Image.QUAD, quad, Image.BICUBIC)
    mask = mask.transform(size, Image.QUAD, quad, Image.BICUBIC)
    plate.paste(board, (x0, y0), mask)


def _reflection(plate: Image.Image, box) -> None:
    """Mirror a lit board onto the wet floor under it."""
    x0, y0, x1, y1 = box
    floor = min(y1 - y0, 1520 - y1)
    strip = plate.crop((x0, y1 - floor, x1, y1)).transpose(Image.FLIP_TOP_BOTTOM)
    strip = strip.filter(ImageFilter.GaussianBlur(4))
    strip = Image.eval(strip, lambda p: int(p * 0.42))
    fade = Image.new("L", strip.size, 0)
    draw = ImageDraw.Draw(fade)
    for y in range(floor):
        draw.line([(0, y), (strip.size[0], y)], fill=max(0, int(96 * (1 - y / floor) ** 2)))
    plate.paste(strip, (x0, y1), fade)


def _hook_plate(reference: Image.Image, hook_png: Path | None) -> Image.Image:
    """The two states side by side, in the same gym, beside the same character.

    One set, one light, one character: the states are lit boards standing on the
    gym floor, so the opening contrast lives inside the scene instead of on a
    card over it.
    """
    plate = _framed(reference, 1.0, 0.5, 0.5)
    if hook_png is None:
        return plate

    pair = Image.open(hook_png).convert("RGB")
    # The pair is drawn 1080 wide with one panel per half: left at x 288, right
    # at x 792, each 430 across, drawing band 780-1240, caption underneath.
    panel_w = 480
    for centre, box in ((288, SCREEN_LEFT), (792, SCREEN_RIGHT)):
        panel = pair.crop((centre - panel_w // 2, 770, centre + panel_w // 2, 1390))
        _paste_screen(plate, screen_variant(panel), box)
        _reflection(plate, box)
    return plate


def plate(index: int, out_path: Path, hook_png: Path | None = None,
          reference: Path = REFERENCE) -> Path:
    """Write one beat's plate and return its path."""
    ref = Image.open(reference).convert("RGB")
    if index == 0:
        image = _hook_plate(ref, hook_png)
    else:
        zoom, cx, cy = FRAMINGS[min(index, len(FRAMINGS) - 1)]
        image = _framed(ref, zoom, cx, cy)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path


def build_all(count: int, out_dir: Path, hook_png: Path | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    return [plate(i, out_dir / f"scene{i + 1}.png", hook_png) for i in range(count)]
