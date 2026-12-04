"""Branded fallback background used when no stock clip matches a scene.

The scene's key line is drawn on top by the HyperFrames overlay (title and
subtitle), so the card itself carries only the FitFuel look: dark gradient,
grid and an accent glow, with slow motion so the frame is never static.
"""
import os
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H, FPS = 1080, 1920, 30
PALETTES = [((6, 14, 24), (14, 40, 52), (114, 230, 194)),
            ((10, 12, 26), (36, 24, 52), (255, 176, 96)),
            ((8, 16, 20), (20, 46, 36), (140, 220, 120))]


def build_card_image(path, variant=0):
    top, bottom, accent = PALETTES[variant % len(PALETTES)]
    img = Image.new("RGB", (W, H))
    px = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        px.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse([W * 0.05, H * 0.28, W * 0.95, H * 0.72], fill=tuple(int(c * 0.55) for c in accent))
    glow = glow.filter(ImageFilter.GaussianBlur(200))
    img = ImageChops.add(img, glow)
    grid = ImageDraw.Draw(img)
    for x in range(0, W, 90):
        grid.line([(x, 0), (x, H)], fill=tuple(int(c * 0.22 + 20) for c in accent), width=1)
    for y in range(0, H, 90):
        grid.line([(0, y), (W, y)], fill=tuple(int(c * 0.22 + 20) for c in accent), width=1)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    img.save(path)


def make_card_clip(out, seconds, variant=0):
    png = f"{out}.card.png"
    build_card_image(png, variant)
    frames = max(1, int(round(seconds * FPS)))
    vf = (f"zoompan=z='1+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          f"d={frames}:s={W}x{H}:fps={FPS},setsar=1")
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-vf", vf, "-t", f"{seconds:.3f}",
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", out],
                       check=True)
    finally:
        if os.path.exists(png):
            os.remove(png)
    return out
