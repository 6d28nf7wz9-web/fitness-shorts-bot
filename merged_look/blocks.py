"""The code-drawn diagram blocks, dressed as lib_a drawings.

The 35 blocks in `diagram_library.py` are drawn on the cartoon stage: a near black
ground with orange accents. The daily Shorts use the lib_a look the owner picked on
2026-12-08: white paper, one uniform black line, a single red accent. This module
renders each block on its own stage and then maps it to that language, so a diagram
can sit in a daily video without changing the look of the video around it.

Two things come out of here:
  * block drawings, written to drawings/blk_<name>.png and listed in drawings/blocks.json,
    so the existing drawing planner can pick them like any other drawing;
  * hook cards, rendered per video with that episode's claim, in the same ink style.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
DRAWINGS = HERE / "drawings"
INDEX = DRAWINGS / "blocks.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PAPER = (252, 251, 249)
INK = (22, 24, 28)
RED = (214, 32, 39)
MUTED = (108, 112, 122)

# The block stage, cropped to the diagram itself plus a small margin.
CROP = (60, 440, 1020, 1110)
HOOK_CROP = (40, 380, 1040, 1170)

_renderer = None


def renderer():
    """cartoon_pilot, imported once: it owns the helpers and the block registry."""
    global _renderer
    if _renderer is None:
        import cartoon_pilot  # noqa: F401  (imports and binds diagram_library)
        _renderer = cartoon_pilot
    return _renderer


def to_ink(image: Image.Image, background: Image.Image | None = None) -> Image.Image:
    """Map a dark-stage drawing to paper, ink and one red accent.

    Background and panel fills are dark and flat, so they fall away to paper; lines,
    text and solid shapes are light and stay as ink; warm colours become the red
    accent and the one blue accent is pulled back to a grey so the page keeps a
    single accent colour.
    """
    a = np.asarray(image.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # What the block added on top of the empty stage. Working from the difference
    # keeps the stage's own glow out of the paper, which a brightness threshold
    # alone would turn into grey waves.
    if background is None:
        base = np.zeros_like(a)
    else:
        base = np.asarray(background.convert("RGB")).astype(np.float32)
    sig = (a - base).max(axis=2)

    ink_t = np.clip((sig - 7.0) / 17.0, 0.0, 1.0)
    warm = np.clip((r - np.maximum(g, b) - 18.0) / 55.0, 0.0, 1.0) * ink_t
    cool = np.clip((b - np.maximum(r, g) - 20.0) / 55.0, 0.0, 1.0) * ink_t

    paper = np.array(PAPER, np.float32)
    ink = np.array(INK, np.float32)
    out = paper + (ink - paper) * ink_t[..., None]
    out = out * (1 - warm[..., None]) + np.array(RED, np.float32) * warm[..., None]
    out = out * (1 - cool[..., None]) + np.array(MUTED, np.float32) * cool[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


SLOT_ASPECT = 900.0 / 620.0


def _tighten(img: Image.Image, margin: int = 48) -> Image.Image:
    """Crop to the drawing itself, so a block fills the slot like a hand-drawn one."""
    paper = Image.new("RGB", img.size, PAPER)
    bbox = ImageChops.difference(img, paper).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if not bbox:
        return img
    x0, y0, x1, y1 = bbox
    x0, y0 = max(0, x0 - margin), max(0, y0 - margin)
    x1, y1 = min(img.width, x1 + margin), min(img.height, y1 + margin)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = x1 - x0, y1 - y0
    if w / h < SLOT_ASPECT:
        w = h * SLOT_ASPECT
    else:
        h = w / SLOT_ASPECT
    x0, x1 = int(max(0, cx - w / 2)), int(min(img.width, cx + w / 2))
    y0, y1 = int(max(0, cy - h / 2)), int(min(img.height, cy + h / 2))
    return img.crop((x0, y0, x1, y1))


def block_image(name: str) -> Image.Image:
    cp = renderer()
    stage = cp.build_background()
    frame = stage.copy()
    d = ImageDraw.Draw(frame)
    cp.DIAGRAMS[name](d, cp.DIAGRAM_BOX, 2.6, 6.0)
    return _tighten(to_ink(frame.crop(CROP), stage.crop(CROP)))


HOOK_SIZE = (1000, 790)
FALLBACK_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _bold(size: int):
    from PIL import ImageFont
    try:
        path = renderer().FONT_B or FALLBACK_FONT
    except Exception:
        path = FALLBACK_FONT
    return ImageFont.truetype(str(path), size)


def _wrap(d, text: str, max_w: float, f) -> list[str]:
    lines, buf = [], ""
    for word in str(text).split():
        trial = (buf + " " + word).strip()
        if not buf or d.textlength(trial, font=f) <= max_w:
            buf = trial
        else:
            lines.append(buf)
            buf = word
    if buf:
        lines.append(buf)
    return lines


def _fit_text(d, text: str, max_w: float, max_h: float, top: int = 108, bottom: int = 34, gap: float = 1.18):
    """Largest bold size whose wrapped lines fit the box. A long claim wraps, never clips."""
    chosen = None
    for size in range(top, bottom - 1, -6):
        f = _bold(size)
        lines = _wrap(d, text, max_w, f)
        if len(lines) * size * gap <= max_h:
            chosen = (f, lines, size)
            break
    if chosen is None:
        f = _bold(bottom)
        chosen = (f, _wrap(d, text, max_w, f), bottom)
    return chosen


def _block_text(d, text: str, cx: float, top: float, f, lines: list[str], size: int, fill=INK) -> None:
    for i, line in enumerate(lines):
        w = d.textlength(line, font=f)
        d.text((cx - w / 2, top + i * size * 1.18), line, font=f, fill=fill)


def _stamp(img: Image.Image, word: str, cx: float, cy: float, angle: float, color=RED, size: int = 96) -> None:
    """A rotated outline stamp, drawn on its own layer so it never paints over the page."""
    f = _bold(size)
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    w = tmp.textlength(word, font=f)
    pad = 34
    lay = Image.new("RGBA", (int(w + pad * 2), int(size * 1.9)), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle([6, 6, lay.width - 6, lay.height - 6], radius=18, outline=color + (255,), width=10)
    ld.text(((lay.width - w) / 2, size * 0.34), word, font=f, fill=color + (255,))
    lay = lay.rotate(angle, expand=True, resample=Image.BICUBIC)
    img.paste(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)), lay)


def _card(d, x0, y0, x1, y1, radius=30, width=8) -> None:
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=PAPER, outline=INK, width=width)


def hook_image(device: str, text: str, myth: bool = False) -> Image.Image:
    """One episode's claim, drawn as a card in the lib_a ink language.

    Every device puts the claim on the page in the same words; only the treatment
    changes, so the rotation can never change what the video claims. myth=True is
    for a card that states the myth being tested; the default draws the claim.
    """
    claim = " ".join(str(text or "").split()).upper() or "THE RULE IS WRONG"
    img = Image.new("RGB", HOOK_SIZE, PAPER)
    d = ImageDraw.Draw(img)
    W, H = HOOK_SIZE

    if device == "stamp":
        _card(d, 60, 130, W - 60, 570)
        f, lines, size = _fit_text(d, claim, W - 220, 330, top=104, bottom=40)
        _block_text(d, claim, W / 2, 130 + (440 - len(lines) * size * 1.18) / 2, f, lines, size)
        _stamp(img, card_word("stamp", myth), W - 330, 615, -9, size=88)

    elif device == "question":
        d.text((92, 40), "?", font=_bold(210), fill=RED)
        f, lines, size = _fit_text(d, claim, W - 200, 300, top=104, bottom=40)
        _block_text(d, claim, W / 2, 330, f, lines, size)
        chip_f = _bold(34)
        label = "SO WHAT ACTUALLY MATTERS?"
        cw = d.textlength(label, font=chip_f)
        d.rounded_rectangle([W / 2 - cw / 2 - 34, 640, W / 2 + cw / 2 + 34, 716], radius=38,
                            fill=PAPER, outline=INK, width=6)
        d.text((W / 2 - cw / 2, 656), label, font=chip_f, fill=INK)

    elif device == "split":
        _card(d, 50, 110, 480, 660)
        _card(d, 520, 110, W - 50, 660)
        hf = _bold(32)
        d.text((110, 150), card_word("split", myth), font=hf, fill=RED)
        d.text((580, 150), "THE DATA", font=hf, fill=INK)
        f, lines, size = _fit_text(d, claim, 310, 380, top=54, bottom=28)
        _block_text(d, claim, 265, 230, f, lines, size)
        for i, (wid, col) in enumerate(((300, MUTED), (250, MUTED), (330, MUTED))):
            y = 260 + i * 96
            d.line([580, y, 580 + wid, y], fill=col, width=9)
        d.line([580, 548, 900, 548], fill=RED, width=9)

    else:  # slam, a myth treatment: pick_hook sends claim cards to "question"
        _card(d, 60, 140, W - 60, 560)
        f, lines, size = _fit_text(d, claim, W - 240, 320, top=104, bottom=40)
        _block_text(d, claim, W / 2, 140 + (420 - len(lines) * size * 1.18) / 2, f, lines, size)
        d.line([120, 512, W - 130, 196], fill=RED, width=15)
        _stamp(img, "MYTH", W - 330, 615, 11, size=88)

    return img


def hook_png(device: str, text: str, path: Path | str, myth: bool = False) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    hook_image(device, text, myth=myth).save(path)
    return str(path)


DASHES = {"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
          "\u2015": "-", "\u2212": "-", "\u00a0": " "}


def clean_text(text: str) -> str:
    """The card font has no typographic dashes, so they become plain hyphens."""
    return "".join(DASHES.get(ch, ch) for ch in str(text or ""))


def claim_for(script: dict) -> str:
    """The words on the opening card: the episode's own claim, never a stock line."""
    scenes = script.get("scenes") or []
    first = scenes[0] if scenes else {}
    cartoon = first.get("cartoon") or {}
    # The claim card says what the episode claims, so the episode title wins: a
    # scene headline can be a metaphor ("clogged vs clear") that means nothing on
    # its own, and hook_text is the generator's note for the cartoon beat.
    for candidate in (script.get("title"), first.get("visual_title"),
                      cartoon.get("hook_text"), script.get("topic")):
        text = " ".join(clean_text(candidate).split())
        if text:
            return text
    return ""


def tags_for(name: str) -> list[str]:
    """Words the drawing planner matches on: the block name plus its own description."""
    cp = renderer()
    import inspect
    import re
    import diagram_library as lib

    doc = inspect.getdoc(cp.DIAGRAMS[name]) or ""
    words = set(re.findall(r"[a-z]+", (name + " " + doc).lower()))
    words = {w for w in words if len(w) > 2}
    family = next((f for f, names in lib.FAMILY.items() if name in names), "")
    if family:
        words.add(family)
    return sorted(words)


def build_all(verbose: bool = True) -> dict:
    """Render every block to drawings/blk_<name>.png and rewrite blocks.json."""
    cp = renderer()
    entries = []
    for name in sorted(cp.DIAGRAMS):
        file_name = "blk_%s.png" % name
        block_image(name).save(DRAWINGS / file_name)
        entries.append({
            "id": "blk_" + name,
            "file": file_name,
            "text": (cp.DIAGRAMS[name].__doc__ or "").strip().split("\n")[0],
            "tags": tags_for(name),
            "gate": gate_for(name),
            "source": "diagram_library",
        })
        if verbose:
            print("BLOCK DRAWING: %s" % file_name)
    data = {"version": 1, "count": len(entries), "drawings": entries}
    INDEX.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return data


def load_blocks() -> list[dict]:
    if not INDEX.exists():
        return []
    try:
        return json.loads(INDEX.read_text(encoding="utf-8")).get("drawings", [])
    except (OSError, ValueError):
        return []


# A block carries its own claim on the page ("MEASURED 4 H", "36 MEN, ONE
# WORKOUT", "SAME TOTAL, ANY SPLIT"). Text that the narration does not back is a
# wrong claim on a public video, so a block whose claim is about something
# specific is only allowed into a scene that is about that thing. The gate is
# the words that make the claim true; a scene that shares none of them cannot
# use the block, and the hand-drawn set fills in instead.
GATES = {
    "amino_pool": "amino protein acid pool",
    "barbell": "lift lifting training workout",
    "bench": "men workout samples blood dose protein study participants",
    "biopsy": "biopsy muscle sample needle",
    "checkin_bubble": "check adjust progress week",
    "clock_24h": "measure measured window hours study",
    "coach_clipboard": "coach plan list",
    "cost_per_gram": "cost price cheap grams money budget",
    "damage_repair": "recovery sore repair damage training",
    "day_total": "protein grams day target total",
    "deficit_slider": "deficit gap calories fat",
    "dice_card": "chance random luck",
    "dose_ladder": "dose grams protein ladder",
    "effect_size": "protein synthesis dose grams signal",
    "energy_arrows": "energy balance calories",
    "error_bars": "spread error result study",
    "evidence_pyramid": "evidence study review trial",
    "fascicle": "muscle fibre fascicle bundle",
    "fat_vs_muscle": "muscle fat body",
    "fiber": "muscle fibre fiber striation",
    "fibre_types": "fibre fibers twitch muscle training",
    "food_grid": "protein food serving grams eat",
    "forest_plot": "study studies effect meta",
    "funnel_plot": "effect study size",
    "grocery_basket": "food grocery week basket shop",
    "hunger_scale": "hunger appetite full satiety score",
    "hydration_drops": "water hydration drink",
    "appetite_hormones": "hormone hormones ghrelin appetite hunger glp",
    "kidney": "kidney liver nitrogen protein",
    "label_read": "label pack read grams protein carbs fat",
    "liver_loop": "amino protein liver kidney digest gut",
    "meal_split": "total split meals day calories same",
    "meta_stack": "study meta answer",
    "mps_balance": "muscle protein balance breakdown made",
    "muscle": "muscle fibre cross section",
    "myth_plate": "protein meal grams rule myth",
    "one_vs_many": "study evidence picture",
    "participants_grid": "men participants workout dose study",
    "per_100kcal": "calories kcal protein food",
    "plate_stack": "serving portion plate food much",
    "photo_grid": "photo progress picture",
    "pie_split": "meals protein day split",
    "pre_post_window": "protein session workout before after",
    "protein_gauge": "protein target grams day daily",
    "rep_ranges": "reps sets training strength hypertrophy",
    "response_curve": "protein synthesis hours dose grams response",
    "rest_train_week": "training sessions rest week days train",
    "ribosome": "protein muscle build synthesis",
    "scale_gauge": "scale weigh number",
    "scale_up": "zoom small effect",
    "scoop": "scoop powder grams protein serving",
    "short_window": "measure measured window hours study protein",
    "sleep_bar": "sleep night hours slept",
    "slow_release": "amino protein acid digest signal release",
    "staircase": "overload training progress lift",
    "study_design": "men workout dose protein study grams",
    "supplement_shelf": "supplement supplements powder creatine shelf pills",
    "tape_measure": "waist measure trend tape",
    "tdee_meter": "burn maintenance calories energy metabolism",
    "timeline_dots": "samples blood hours study timeline",
    "traffic_light": "traffic food meal green red",
    "trend_noise": "trend scale weigh noise",
    "two_arms": "groups dose grams protein arms",
    "villi": "gut amino absorb digest protein",
    "warmup_ramp": "warm warmup training workout",
}


def gate_for(name: str) -> list[str]:
    """The words that make this block's own claim true, empty for a neutral block."""
    return sorted(set(GATES.get(name, "").split()))


HOOK_ORDER = ("slam", "stamp", "question", "split")

# Three of the four devices were built for a myth card: "slam" stamps MYTH,
# "stamp" stamps WRONG and "split" labels the claim "YOU HEARD". Put any of those
# over the episode's own finding and the first second says the opposite of the
# video. Owner's rule, 2026-12-09: they are only for a card that states the myth.
# On the episode's own claim the same layouts draw a neutral treatment instead,
# and "slam" has no neutral form, so it falls back to the question card.
CLAIM_DEVICE = {"slam": "question", "stamp": "stamp", "question": "question", "split": "split"}

# The one word each treatment puts on the page, per card type.
CARD_WORDS = {
    ("stamp", "claim"): "CHECKED",
    ("stamp", "myth"): "WRONG",
    ("split", "claim"): "THE CLAIM",
    ("split", "myth"): "YOU HEARD",
}


def card_word(device: str, myth: bool) -> str:
    """The stamp or label word for this card, empty for a device without one."""
    return CARD_WORDS.get((device, "myth" if myth else "claim"), "")


def is_myth_card(script: dict) -> bool:
    """A script declares its opening card a myth; everything else is the claim."""
    hook = script.get("hook") or {}
    mark = script.get("hook_card") or (hook.get("card") if isinstance(hook, dict) else "")
    return str(mark or "").strip().lower() == "myth"


def pick_hook(seed: str, myth: bool = False) -> str:
    """Walk the hook devices from a point set by the script, so two videos differ.

    A claim card only ever gets a neutral treatment; the myth treatments are
    reached by a script that says its card states the myth.
    """
    offset = sum(ord(ch) for ch in str(seed)) % len(HOOK_ORDER)
    device = HOOK_ORDER[offset]
    return device if myth else CLAIM_DEVICE[device]


if __name__ == "__main__":
    data = build_all()
    print("BLOCKS: %d drawings written to %s" % (data["count"], INDEX))
