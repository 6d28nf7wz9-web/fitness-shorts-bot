"""The cartoon mascot look: pilot renderer (preview only, never publishes).

Draws every frame itself from the pinned pilot script and the narration that
voice.py produced: a near-black stage, kinetic captions at the top with the
current word in white, one labelled diagram per scene, and the approved mascot
in the pose each beat asks for. Nothing here touches a slot, the Diet Basics
schedule or the published pipeline.

    python cartoon_pilot.py                     # render output/cartoon_pilot.mp4
    python cartoon_pilot.py --stills 1,6,14.5   # write PNG stills instead

The script carries a "cartoon" block per scene: {"diagram": name,
"poses": [[seconds_into_scene, pose_number], ...], "citation": true}.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
POSES = ROOT / "cartoon_look" / "poses"
OUT = ROOT / "output"
W, H, FPS = 1080, 1920, 30

BG = (11, 13, 16)
INK = (238, 241, 246)
DIM = (122, 128, 140)
FAINT = (58, 63, 74)
ORANGE = (255, 122, 26)
BLUE = (96, 126, 206)
RED = (226, 74, 74)

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

CAPTION_Y = 232
DIAGRAM_BOX = (80, 470, 1000, 1090)
MASCOT_HEIGHT = 690
MASCOT_BOTTOM = 1720
MASCOT_RIGHT_GAP = 150  # keeps clear of the Shorts buttons on the right edge
CITATION = ("TROMMELEN ET AL., 2023", "Cell Rep Med 4(12), 101324")


def clamp01(x: float) -> float:
    return 0.0 if x < 0 else (1.0 if x > 1 else x)


def ease(x: float) -> float:
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def lerp(a, b, p):
    p = clamp01(p)
    return tuple(int(a[i] + (b[i] - a[i]) * p) for i in range(3))


def font(path: str, size: int):
    return ImageFont.truetype(path, max(8, int(size)))


def build_background() -> Image.Image:
    base = Image.new("RGB", (W, H), BG)
    glow = Image.new("RGB", (W, H), BG)
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-180, 180, W + 180, 1220], fill=(24, 28, 35))
    gd.ellipse([60, 940, W - 60, 1780], fill=(19, 23, 29))
    glow = glow.filter(ImageFilter.GaussianBlur(150))
    return Image.blend(base, glow, 0.9)


def chip(d, cx, cy, text, f, fg=INK, bg=(23, 26, 32), border=FAINT, padx=34, pady=16, p=1.0):
    """A rounded label chip centred on (cx, cy), faded in by p."""
    if p <= 0:
        return
    tw = d.textlength(text, font=f)
    x0, y0 = cx - tw / 2 - padx, cy - pady - f.size * 0.62
    x1, y1 = cx + tw / 2 + padx, cy + pady + f.size * 0.62
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(min(28, (y1 - y0) / 2.6)),
                        fill=lerp(BG, bg, p), outline=lerp(BG, border, p), width=3)
    d.text((cx - tw / 2, cy - f.size * 0.62), text, font=f, fill=lerp(BG, fg, p))


def label(d, text, cx, y, f, fill=INK, p=1.0):
    if p <= 0:
        return
    d.text((cx - d.textlength(text, font=f) / 2, y), text, font=f, fill=lerp(BG, fill, p))


# ---------------------------------------------------------------- diagrams

def d_myth_plate(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    pop = ease(t / 0.5)
    f_big = font(FONT_B, 168 * (0.7 + 0.3 * pop))
    f_small = font(FONT_R, 46)
    f_tag = font(FONT_B, 34)
    cw, ch = 430, 300
    cy = y0 + 200
    d.rounded_rectangle([cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2], radius=38,
                        fill=(26, 21, 17), outline=lerp(BG, ORANGE, pop), width=6)
    tw = d.textlength("30 g", font=f_big)
    d.text((cx - tw / 2, cy - 168 * (0.7 + 0.3 * pop) * 0.66), "30 g", font=f_big,
           fill=lerp(BG, INK, pop))
    label(d, "PER MEAL", cx, cy + ch / 2 + 34, f_small, DIM, ease((t - 0.5) / 0.4))
    strike = ease((t - 1.15) / 0.4)
    if strike > 0:
        sx0, sy0 = cx - cw / 2 - 34, cy + ch / 2 + 26
        sx1 = sx0 + (cw + 68) * strike
        sy1 = sy0 - (ch + 52) * strike
        d.line([sx0, sy0, sx1, sy1], fill=RED, width=13)
    chip(d, cx, y0 + 10, "THE RULE", f_tag, fg=ORANGE, p=ease((t - 1.6) / 0.4))


def d_short_window(d, box, t, dur):
    x0, y0, x1, y1 = box
    f_tick = font(FONT_B, 36)
    f_small = font(FONT_R, 40)
    cx_axis = (x0 + x1) / 2
    left, right = x0 + 60, x1 - 60
    axis_y = y0 + 320

    def px(hours):
        return left + (right - left) * hours / 12.0

    d.line([left, axis_y, right, axis_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        d.line([px(h), axis_y - 12, px(h), axis_y + 12], fill=FAINT, width=4)
        label(d, f"{h} h", px(h), axis_y + 26, f_tick, DIM)
    grow = ease(t / 0.7)
    if grow > 0:
        d.rounded_rectangle([px(0), axis_y - 62, px(0) + (px(4) - px(0)) * grow, axis_y - 26],
                            radius=16, fill=ORANGE)
    ghost = ease((t - 0.8) / 0.6)
    if ghost > 0:
        xa, xb = px(4), px(4) + (px(12) - px(4)) * ghost
        x = xa
        while x < xb:
            d.line([x, axis_y - 44, min(x + 13, xb), axis_y - 44], fill=(46, 51, 60), width=6)
            x += 26
    label(d, "MEASURED FOR 4 HOURS", (px(0) + px(4)) / 2, axis_y - 140, f_small, INK,
          ease((t - 0.7) / 0.4))
    chip(d, cx_axis, axis_y + 120, "THE REST WAS NEVER MEASURED",
         font(FONT_R, 32), fg=DIM, p=ease((t - 1.7) / 0.5))


def d_study_design(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_val = font(FONT_B, 44)
    base_y = y0 + 380
    bars = [("0 g", 34, (58, 63, 74), 0.0), ("25 g", 190, ORANGE, 0.12), ("100 g", 330, BLUE, 0.24)]
    width, gap = 132, 96
    total = len(bars) * width + (len(bars) - 1) * gap
    start = cx - total / 2
    for i, (name, height, colour, delay) in enumerate(bars):
        g = ease((t - delay) / 0.6)
        x = start + i * (width + gap)
        if g <= 0:
            continue
        d.rounded_rectangle([x, base_y - height * g, x + width, base_y], radius=20,
                            fill=lerp(BG, colour, g))
        label(d, name, x + width / 2, base_y + 22, f_val, lerp(BG, INK, g))
    d.line([start - 30, base_y, start + total + 30, base_y], fill=FAINT, width=4)
    label(d, "PROTEIN AFTER A WORKOUT", cx, y0 - 22, font(FONT_R, 40), DIM, ease(t / 0.5))
    chip(d, cx, base_y + 108, "36 MEN  ·  MEASURED 12 H", font(FONT_B, 34), fg=INK,
         p=ease((t - 1.2) / 0.5))


def _curve_25(h):
    return 0.95 * (1 - math.exp(-2.3 * h)) * math.exp(-0.52 * h)


def _curve_100(h):
    return 0.80 * (1 - math.exp(-0.42 * h)) * math.exp(-0.028 * h)


def d_response_curve(d, box, t, dur):
    x0, y0, x1, y1 = box
    left, right = x0 + 70, x1 - 40
    top, base_y = y0 + 50, y0 + 370
    f_tick = font(FONT_B, 32)
    f_leg = font(FONT_B, 36)

    def px(h):
        return left + (right - left) * h / 12.0

    def py(v):
        return base_y - (base_y - top) * (v / 1.05)

    for v in (0.25, 0.5, 0.75):
        d.line([left, py(v), right, py(v)], fill=(34, 38, 46), width=2)
    d.line([left, base_y, right, base_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        label(d, f"{h} h", px(h), base_y + 20, f_tick, DIM)
    reveal = ease(t / (dur * 0.55)) * 12.0
    for fn, colour, delay in ((_curve_25, ORANGE, 0.0), (_curve_100, BLUE, 0.25)):
        pts = []
        h = 0.0
        limit = min(12.0, max(0.0, reveal - delay))
        while h <= limit:
            pts.append((px(h), py(fn(h))))
            h += 0.15
        if len(pts) > 1:
            d.line(pts, fill=colour, width=11, joint="curve")
    chip(d, left + 120, y0 - 10, "25 g", f_leg, fg=ORANGE, p=ease((t - 0.4) / 0.4))
    chip(d, left + 330, y0 - 10, "100 g", f_leg, fg=BLUE, p=ease((t - 0.6) / 0.4))
    label(d, "MUSCLE PROTEIN SYNTHESIS", (left + right) / 2, base_y + 84, font(FONT_R, 34), DIM,
          ease((t - 0.8) / 0.4))


def d_slow_release(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_tick = font(FONT_B, 34)
    axis_y = y0 + 330
    left, right = x0 + 70, x1 - 70

    def px(h):
        return left + (right - left) * h / 12.0

    d.line([left, axis_y, right, axis_y], fill=FAINT, width=4)
    for h in (0, 4, 8, 12):
        d.line([px(h), axis_y - 10, px(h), axis_y + 10], fill=FAINT, width=4)
        label(d, f"{h} h", px(h), axis_y + 24, f_tick, DIM)
    sweep = clamp01(t / max(0.1, dur * 0.9))
    if sweep > 0:
        d.rounded_rectangle([px(0), axis_y - 74, px(0) + (px(12) - px(0)) * sweep, axis_y - 40],
                            radius=17, fill=(120, 96, 60))
        dot = px(12 * sweep)
        d.ellipse([dot - 17, axis_y - 74, dot + 17, axis_y - 40], fill=ORANGE)
    label(d, "AMINO ACIDS KEEP ARRIVING", cx, y0 + 16, font(FONT_R, 40), DIM, ease(t / 0.5))
    chip(d, cx, axis_y + 140, "THE SIGNAL STAYS ON", font(FONT_B, 36), fg=INK,
         p=ease((t - 1.0) / 0.5))


def d_day_total(d, box, t, dur):
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    f_name = font(FONT_B, 30)
    f_sub = font(FONT_R, 26)
    f_plus = font(FONT_B, 44)
    chip(d, cx, y0 + 40, "1.6 g / kg / DAY", font(FONT_B, 50), fg=ORANGE, p=ease((t - 0.3) / 0.5))
    names = ("BREAKFAST", "LUNCH", "DINNER")
    w, gap, top = 250, 40, y0 + 190
    total = len(names) * w + (len(names) - 1) * gap
    start = cx - total / 2
    for i, name in enumerate(names):
        p = ease((t - 0.7 - i * 0.18) / 0.4)
        if p <= 0:
            continue
        x = start + i * (w + gap)
        d.rounded_rectangle([x, top, x + w, top + 180], radius=26,
                            fill=lerp(BG, (23, 26, 32), p), outline=lerp(BG, FAINT, p), width=3)
        label(d, name, x + w / 2, top + 52, f_name, INK, p)
        label(d, "any size", x + w / 2, top + 100, f_sub, DIM, p)
        if i < len(names) - 1:
            label(d, "+", x + w + gap / 2, top + 62, f_plus, DIM, p)
    label(d, "SAME TOTAL, ANY SPLIT", cx, top + 230, font(FONT_R, 38), DIM,
          ease((t - 1.5) / 0.5))


DIAGRAMS = {
    "myth_plate": d_myth_plate,
    "short_window": d_short_window,
    "study_design": d_study_design,
    "response_curve": d_response_curve,
    "slow_release": d_slow_release,
    "day_total": d_day_total,
}


# ---------------------------------------------------------------- mascot

def load_poses():
    poses = {}
    for i in range(1, 9):
        path = POSES / f"mascot_pose_{i}.png"
        if not path.exists():
            continue
        im = Image.open(path).convert("RGBA")
        scale = MASCOT_HEIGHT / im.height
        sized = im.resize((int(im.width * scale), MASCOT_HEIGHT), Image.LANCZOS)
        poses[(i, False)] = sized
        poses[(i, True)] = sized.transpose(Image.FLIP_LEFT_RIGHT)
    return poses


def pose_at(poses, timeline, t, flip=False):
    chosen, switched = None, 0.0
    for start, number in timeline:
        if t >= start:
            chosen, switched = number, start
    if chosen is None:
        chosen = timeline[0][1]
    return poses.get((chosen, flip)), t - switched


def build_endcard(bg, poses) -> Image.Image:
    img = bg.copy()
    d = ImageDraw.Draw(img)
    pose = poses.get((8, False))
    if pose is not None:
        img.paste(pose, (max(40, W - pose.width - MASCOT_RIGHT_GAP), MASCOT_BOTTOM - pose.height), pose)
    label(d, "FIT FUEL", W / 2, 600, font(FONT_B, 134), INK)
    label(d, "follow for more", W / 2, 790, font(FONT_R, 56), DIM)
    d.rounded_rectangle([W / 2 - 95, 900, W / 2 + 95, 908], radius=4, fill=ORANGE)
    return img


# ---------------------------------------------------------------- render

def word_times(narration: str, duration: float):
    """Split a scene's duration across its words by length, the way assemble.py does."""
    words = [w for w in narration.split() if w]
    weights = [max(len(w), 1) for w in words]
    total = sum(weights) or 1
    out, t = [], 0.0
    for word, weight in zip(words, weights):
        d = duration * weight / total
        out.append({"w": word, "t": t, "d": d})
        t += d
    return out


def draw_caption(d, words, index):
    window = words[max(0, index - 3): index + 1]
    size = 92
    while size > 44:
        f_b = font(FONT_B, size)
        widths = [d.textlength(w["w"], font=f_b) for w in window]
        total = sum(widths) + 24 * (len(window) - 1)
        if total <= 960:
            break
        size -= 6
    f_b, f_r = font(FONT_B, size), font(FONT_R, size)
    x = (W - total) / 2
    for j, w in enumerate(window):
        active = j == len(window) - 1
        d.text((x, CAPTION_Y), w["w"], font=f_b if active else f_r,
               fill=(255, 255, 255) if active else DIM)
        x += d.textlength(w["w"], font=f_b) + 24


def draw_citation(d, p):
    if p <= 0:
        return
    f_a = font(FONT_B, 28)
    f_b = font(FONT_R, 26)
    x = 70
    y = H - 210
    d.text((x, y), CITATION[0], font=f_a, fill=lerp(BG, (150, 156, 168), p))
    d.text((x, y + 38), CITATION[1], font=f_b, fill=lerp(BG, (104, 110, 122), p))


def render(script, audio, out_path: Path, stills=None):
    scenes = script["scenes"]
    durations = [round(float(item["seconds"]), 3) for item in audio]
    if len(durations) != len(scenes):
        raise SystemExit(f"script has {len(scenes)} scenes, audio has {len(durations)}")

    bg = build_background()
    poses = load_poses()
    endcard = build_endcard(bg, poses)
    total = round(sum(durations), 3)
    print(f"CARTOON: {len(scenes)} scenes, {total:.2f}s, {FPS} fps, {W}x{H}", flush=True)

    timeline = []
    acc = 0.0
    for scene, dur in zip(scenes, durations):
        cart = scene.get("cartoon") or {}
        timeline.append({
            "scene": scene,
            "start": acc,
            "dur": dur,
            "words": word_times(scene.get("narration", ""), dur),
            "diagram": DIAGRAMS.get(cart.get("diagram") or "myth_plate", d_myth_plate),
            "poses": [(float(a), int(b)) for a, b in (cart.get("poses") or [[0, 3]])],
            "flip": bool(cart.get("flip")),
            "citation": bool(cart.get("citation")),
        })
        acc += dur

    def frame_at(t):
        entry = timeline[-1]
        for item in timeline:
            if t < item["start"] + item["dur"]:
                entry = item
                break
        local = t - entry["start"]
        img = bg.copy()
        d = ImageDraw.Draw(img)
        entry["diagram"](d, DIAGRAM_BOX, local, entry["dur"])

        pose_img, since = pose_at(poses, entry["poses"], local, entry["flip"])
        if pose_img is not None:
            rise = int(46 * (1 - ease(since / 0.4)))
            x = max(40, W - pose_img.width - MASCOT_RIGHT_GAP)
            y = MASCOT_BOTTOM - pose_img.height + rise
            img.paste(pose_img, (x, y), pose_img)

        if entry["citation"]:
            draw_citation(d, ease((local - 1.0) / 0.6))

        words = entry["words"]
        if words:
            idx = 0
            for i, w in enumerate(words):
                if local >= w["t"]:
                    idx = i
            draw_caption(d, words, idx)

        remaining = total - t
        if remaining < 2.6:
            return Image.blend(img, endcard, ease((2.6 - remaining) / 0.45))
        return img

    if stills:
        still_dir = OUT / "stills"
        still_dir.mkdir(parents=True, exist_ok=True)
        for t in stills:
            path = still_dir / f"still_{t:05.2f}.png"
            frame_at(min(t, total - 0.05)).save(path)
            print("still", path, flush=True)
        return None

    frames = int(round(total * FPS))
    video_only = OUT / "cartoon_silent.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", str(video_only)]
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(frames):
        proc.stdin.write(frame_at(n / FPS).tobytes())
        if n % (FPS * 5) == 0:
            print(f"CARTOON: frame {n}/{frames}", flush=True)
    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg failed while writing frames")

    # narration only: the reel has no music bed
    audio_list = OUT / "cartoon_audio.txt"
    audio_list.write_text("".join(f"file '{Path(a['file']).resolve()}'\n" for a in audio),
                          encoding="utf-8")
    narration = OUT / "cartoon_narration.m4a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(audio_list), "-c:a", "aac", "-b:a", "192k", str(narration)], check=True)

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_only),
                    "-i", str(narration), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", "-shortest", str(out_path)], check=True)
    print(f"CARTOON: wrote {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)", flush=True)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", default=str(OUT / "script.json"))
    parser.add_argument("--audio-info", default=str(OUT / "audio_info.json"))
    parser.add_argument("--out", default=str(OUT / "cartoon_pilot.mp4"))
    parser.add_argument("--stills", default="")
    args = parser.parse_args()

    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    audio = json.loads(Path(args.audio_info).read_text(encoding="utf-8"))
    stills = [float(x) for x in args.stills.split(",") if x.strip()] if args.stills else None
    render(script, audio, Path(args.out), stills=stills)
    return 0


if __name__ == "__main__":
    sys.exit(main())
