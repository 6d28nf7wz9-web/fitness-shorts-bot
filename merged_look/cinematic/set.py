"""Build the cinematic plates from the approved frame, with no network call.

The owner approved this look on 2026-12-07 from one filmed frame of the
character in the dark gym: `reference.png`. On 2026-12-08 he asked for a set of
shots rather than one frame, so the beats stop reading as the same picture
cropped differently.

`library/` holds those shots: twenty distinct poses of the same character, in
the same gym, under the same amber and teal light, generated once from
`reference.png` with the platform image tool and committed as assets. Each
video takes a different handful, rotating so no shot repeats inside one video
and the same shot does not open two videos in a row. The opening beat keeps its
two hook boards, drawn on a pose with clear floor on both sides.

If the library is missing or too small for the script, the beats fall back to
framings cut from `reference.png`, exactly as before. Nothing here talks to a
model at render time: it is Pillow, a few hundred milliseconds per video.
"""
from __future__ import annotations

import os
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

# Hook boards: narrow, low and hard against the edges of the frame, so the two
# states stand on the gym floor beside him instead of in front of him. Owner's
# rule, 2026-12-08: the boards must never hide the character or sit over his face.
SCREEN_LEFT = (8, 1010, 326, 1450)
SCREEN_RIGHT = (754, 1010, 1072, 1450)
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


LIBRARY = HERE / "library"

# Poses with clear floor on both sides, so the two hook boards can stand beside
# him without covering a raised arm.
HOOK_SAFE = ("pose01", "pose06", "pose13", "pose18")


def library_files() -> list[Path]:
    """The shot library: distinct poses of one character in one gym."""
    if not LIBRARY.is_dir():
        return []
    return sorted(LIBRARY.glob("pose*.jpg")) + sorted(LIBRARY.glob("pose*.png"))


def _cover(path: Path) -> Image.Image:
    """Fill 1080x1920 with the shot, cropping the overflow instead of squashing it."""
    image = Image.open(path).convert("RGB")
    width, height = image.size
    scale = max(SIZE[0] / width, SIZE[1] / height)
    image = image.resize((int(round(width * scale)), int(round(height * scale))), Image.LANCZOS)
    left = (image.size[0] - SIZE[0]) // 2
    top = (image.size[1] - SIZE[1]) // 2
    return image.crop((left, top, left + SIZE[0], top + SIZE[1]))


def _offset(span: int) -> int:
    """Which shot the next video starts on, so two videos do not open alike."""
    raw = os.environ.get("CINEMATIC_SHOT_OFFSET", "").strip()
    if raw.lstrip("-").isdigit():
        return int(raw) % span
    import datetime as _dt

    return (_dt.date.today().toordinal() * 7) % span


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


def build_all(count: int, out_dir: Path, hook_png: Path | None = None,
              reference: Path = REFERENCE) -> list[Path]:
    """One plate per beat, each a different shot from the library when it fits."""
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = library_files()
    if len(shots) >= count:
        offset = _offset(len(shots))
        picks = [shots[(offset + i) % len(shots)] for i in range(count)]
        # The hook shot has to be one the opening boards can sit on, but it
        # must not also be a shot the rest of the video already uses: on
        # 2026-12-31 that put pose06 in beat 1 and beat 5 and the cut became
        # two beats of the same shot. Prefer a hook-safe shot that is not
        # already in picks; when every hook-safe shot is taken, keep the
        # distinct shot the rotation gave us.
        safe = [p for p in shots if p.stem in HOOK_SAFE and p not in picks[1:]]
        if safe:
            picks[0] = safe[offset % len(safe)]
        plates = []
        for index, source in enumerate(picks):
            image = _cover(source)
            if index == 0:
                image = _hook_plate(image, hook_png)
            out_path = out_dir / f"scene{index + 1}.png"
            image.save(out_path)
            plates.append(out_path)
        print("CINEMATIC: shots " + ", ".join(p.stem for p in picks), flush=True)
        return plates
    print(f"CINEMATIC: {len(shots)} shots in the library, cutting framings from the frame")
    return [plate(i, out_dir / f"scene{i + 1}.png", hook_png, reference) for i in range(count)]
