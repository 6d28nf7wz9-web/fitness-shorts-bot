"""The camera layer: the drawings move instead of cutting.

Owner's note, 2026-12-09: the reference reel zoomed inside the muscle, showed the
fibres and made the whole thing work, and our version felt like static cards.

Two moves, both cheap and both deterministic:

* a slow push on every scene, so a held drawing is never a still frame;
* a cut becomes a move. Ordinary cuts dissolve with a small push, and when the
  next drawing is the same anatomy one step closer (whole muscle, then one
  fascicle, then one fibre) the move is a continuous zoom through the frame.

Nothing here changes what a drawing says, only where the camera stands.
"""
from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

TRANSITION = 0.6      # seconds a zoom-through takes
CUT = 0.34            # seconds an ordinary cut takes
PUSH = 0.07           # how far the camera drifts across one scene
CHAIN_ENTRY = 1.45    # a chained drawing arrives this much closer than it settles
CHAIN_EXIT = 1.95     # and the one it replaces keeps going to here
CARD_PREFIX = "hook"  # the claim card holds still so its words stay readable

# The anatomy chain: the same thing at three distances, in this order.
CHAIN = ("blk_muscle", "blk_fascicle", "blk_fiber")


def _ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def zoom(image: Image.Image, scale: float, focus=(0.5, 0.5)) -> Image.Image:
    """Crop around a focus point and scale back up: the camera moving in."""
    if scale <= 1.0001:
        return image
    w, h = image.size
    cw, ch = w / scale, h / scale
    cx, cy = focus[0] * w, focus[1] * h
    left = min(max(0.0, cx - cw / 2), w - cw)
    top = min(max(0.0, cy - ch / 2), h - ch)
    return image.crop((int(left), int(top), int(left + cw), int(top + ch))).resize((w, h), Image.LANCZOS)


def _focus(seg: dict, local: float):
    """A slow drift, so a push does not feel like a zoom lens locked on a tripod."""
    fx, fy = seg.get("focus") or (0.5, 0.5)
    return (fx + 0.03 * (local - 0.5), fy + 0.02 * (local - 0.5))


def _chained(previous: dict, current: dict) -> bool:
    a, b = str(previous.get("drawing_id") or ""), str(current.get("drawing_id") or "")
    if a in CHAIN and b in CHAIN:
        return CHAIN.index(b) == CHAIN.index(a) + 1
    return False


def frame(t: float, plan: list[dict], loader, size: tuple[int, int]) -> Image.Image | None:
    """The body frame at time `t`, with the camera move for that moment."""
    index = None
    for i, seg in enumerate(plan):
        if seg["start"] <= t < seg["end"]:
            index = i
            break
    if index is None:
        return None
    seg = plan[index]
    if not seg.get("drawing"):
        return None
    length = max(0.001, seg["end"] - seg["start"])
    local = (t - seg["start"]) / length
    still = str(seg.get("drawing_id") or "").startswith(CARD_PREFIX)

    current = loader(seg["drawing"], *size)
    scale = 1.0 if still else 1.0 + PUSH * local
    image = zoom(current, scale, _focus(seg, local))

    since = t - seg["start"]
    if index > 0 and since < TRANSITION:
        previous = plan[index - 1]
        if not previous.get("drawing"):
            return image
        p = _ease(since / TRANSITION)
        before = loader(previous["drawing"], *size)
        if _chained(previous, seg):
            # Punch through the middle: the old view rushes past the lens while the
            # closer one opens out of the focus point. An iris instead of a dissolve
            # keeps the two labels from sitting on top of each other.
            outgoing = zoom(before, 1.0 + 2.2 * p, _focus(previous, 1.0))
            incoming = zoom(current, 1.0 + 0.55 * (1.0 - p), _focus(seg, 0.0))
            mask = Image.new("L", size, 0)
            md = ImageDraw.Draw(mask)
            diag = (size[0] ** 2 + size[1] ** 2) ** 0.5
            r = int(diag * 0.62 * p) + 1
            cx, cy = size[0] * 0.5, size[1] * 0.5
            md.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(8))
            out = outgoing.copy()
            out.paste(incoming, (0, 0), mask)
            return out
        if since < CUT:
            # An ordinary cut is a pan, not a dissolve: the old card slides out as
            # the next one arrives. Two labelled drawings never sit on top of each
            # other, which a dissolve would do for a third of a second.
            q = _ease(since / CUT)
            w, h = size
            outgoing = zoom(before, 1.0 + 0.05 * q, _focus(previous, 1.0))
            incoming = zoom(current, 1.04 - 0.04 * q, _focus(seg, 0.0))
            out = Image.new("RGB", size, (252, 251, 249))
            shift = int(w * q)
            out.paste(outgoing, (-shift, 0))
            out.paste(incoming, (w - shift, 0))
            return out
        return image
    return image


def describe(plan: list[dict]) -> str:
    """One log line for the run, so the camera is visible in the log."""
    moves = 0
    chains = 0
    for i, seg in enumerate(plan):
        if not seg.get("drawing"):
            continue
        moves += 1
        if i and _chained(plan[i - 1], seg):
            chains += 1
    return "CAMERA: %d scenes with a push, %d zoom-through transitions" % (moves, chains)
