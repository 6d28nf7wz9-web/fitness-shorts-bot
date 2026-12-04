"""FitFuel stickman scene renderer.

Static hand-drawn-look stills (thick black line, red accent, white background)
with light motion: pop-in, slow push or drift, optional caption.
No jointed rig. Needs Pillow and ffmpeg on PATH.

Entry points:
    render_frame(scene, text="", t=0.0, duration=3.0, size=(1080, 1920)) -> PIL.Image
    render_clip(scene, text, duration, out_path, fps=30, audio=None, size=(1080, 1920)) -> str
    pick_scene(text) -> scene id
"""
import json
import math
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_cache = {}


def _scenes():
    if "scenes" not in _cache:
        with open(os.path.join(HERE, "scenes.json")) as f:
            _cache["scenes"] = json.load(f)
    return _cache["scenes"]


def list_scenes():
    """Return {scene_id: description}."""
    return {k: v["desc"] for k, v in _scenes().items()}


def pick_scene(text, default="s6"):
    """Pick the scene whose keywords best match the text. Falls back to default."""
    low = (text or "").lower()
    best, score = default, 0
    for sid, s in _scenes().items():
        n = sum(1 for k in s["keywords"] if k in low)
        if n > score:
            best, score = sid, n
    return best


def _img(scene):
    if scene not in _cache:
        meta = _scenes()
        if scene not in meta:
            raise KeyError("unknown scene %r; have %s" % (scene, sorted(meta)))
        _cache[scene] = Image.open(os.path.join(HERE, meta[scene]["file"])).convert("RGB").point(lambda v: 255 if v >= 232 else int(v * 255 / 232))
    return _cache[scene]


def _font(px):
    for p in _FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def _ease_pop(t, dur=0.28):
    """0 -> 1 with a small overshoot."""
    if t >= dur:
        return 1.0
    x = t / dur
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def _wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for w in text.split():
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_frame(scene, text="", t=0.0, duration=3.0, size=(1080, 1920), top_clear=0.0):
    """One frame at time t (seconds) of a scene clip. White background, 9:16."""
    W, H = size
    art = _img(scene)
    # Normal scenes keep the art above the caption zone (bottom ~22%); the hook scene uses the lower part.
    avail_h = H * (1 - top_clear) if top_clear else H * 0.76
    s0 = min(W / art.width, avail_h / art.height)
    motion = _scenes()[scene].get("motion", "pop+push")
    prog = 0.0 if duration <= 0 else max(0.0, min(1.0, t / duration))
    push = 1.0 + 0.06 * prog
    pop = 0.86 + 0.14 * _ease_pop(t)
    sc = s0 * push * pop
    w, h = int(art.width * sc), int(art.height * sc)
    im = art.resize((w, h), Image.LANCZOS)
    dx = 0
    if "drift" in motion:
        dx = int(-30 + 60 * prog)
    canvas = Image.new("RGB", (W, H), "white")
    y0 = int((H * 0.76 - h) // 2 + 30) if not top_clear else int(H - h - 30)
    canvas.paste(im, ((W - w) // 2 + dx, y0))
    if text:
        d = ImageDraw.Draw(canvas)
        font = _font(74)
        lines = _wrap(d, text.upper(), font, W - 160)[:3]
        y = H - 300 - 90 * (len(lines) - 1)
        for ln in lines:
            x = (W - d.textlength(ln, font=font)) / 2
            for ox in (-4, 0, 4):
                for oy in (-4, 0, 4):
                    d.text((x + ox, y + oy), ln, font=font, fill="white")
            d.text((x, y), ln, font=font, fill=(200, 20, 20))
            y += 90
    return canvas


def render_clip(scene, text, duration, out_path, fps=30, audio=None, size=(1080, 1920), top_clear=0.0):
    """Render an mp4 (h264, yuv420p, 1080x1920 by default). Optional audio file is muxed in.
    Returns out_path."""
    n = max(1, int(round(duration * fps)))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % size, "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", audio, "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast"]
    if audio:
        cmd += ["-c:a", "aac"]
    cmd += [out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(render_frame(scene, text, i / fps, duration, size, top_clear).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return out_path
