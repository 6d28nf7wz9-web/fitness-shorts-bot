"""Style comparison reel: the same push-up drawn three ways, 4s each.

A  clean line      tapered ink strokes, soft floor shadow, no accent colour
B  brand two-tone  ink body, working muscle in FitFuel red, motion ghosting
C  skia smooth     skia-python paths, gradient ink, blurred shadow, red accent

    python pilot_style_reel.py   ->  output/style_reel.mp4
"""
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import stickman_styles as styles

W, H, FPS = 1080, 1920, 30
PER_STYLE = 4.0
OUT = Path("output/style_reel.mp4")
LABEL_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def label(draw, text):
    try:
        font = ImageFont.truetype(LABEL_FONT, 46)
    except OSError:
        font = ImageFont.load_default()
    draw.rounded_rectangle((70, 1700, 70 + 22 + len(text) * 24, 1770), radius=12, fill=(238, 238, 240))
    draw.text((84, 1712), text, font=font, fill=(28, 28, 32))


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    frames = int(PER_STYLE * FPS)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)]
    started = time.time()
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    for style in styles.STYLES:
        for index in range(frames):
            image = styles.render(style, index / FPS)
            label(ImageDraw.Draw(image), style.label)
            process.stdin.write(image.tobytes())
    process.stdin.close()
    if process.wait() != 0:
        raise SystemExit("ffmpeg failed")
    elapsed = time.time() - started
    total = frames * len(styles.STYLES)
    print(f"{OUT}: {PER_STYLE * len(styles.STYLES):.1f}s, {total} frames")
    print(f"Render time: {elapsed:.1f}s ({total / elapsed:.1f} fps), size {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    sys.exit(main())
