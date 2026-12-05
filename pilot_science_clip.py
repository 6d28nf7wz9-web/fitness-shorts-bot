"""Science-layer pilot: anatomy highlight, mechanics figure, progression chart.

15 seconds at 1080x1920, 30fps, no narration. Every frame is drawn here; the
only third-party asset is the public-domain Gray's Anatomy plate.

    python pilot_science_clip.py  ->  output/science_pilot.mp4
"""
import subprocess
import time
from pathlib import Path

import science_layer as sl

W, H, FPS = 1080, 1920, 30
SEGMENTS = [("anatomy", 5.0), ("mechanics", 5.0), ("chart", 5.0)]
OUT = Path("output/science_pilot.mp4")


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    anatomy, mechanics, chart = sl.Anatomy(), sl.Mechanics(), sl.Chart()
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)]
    started = time.time()
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    total = 0
    for name, duration in SEGMENTS:
        frames = int(duration * FPS)
        for index in range(frames):
            t = index / FPS
            if name == "anatomy":
                image = anatomy.frame(t)
            elif name == "mechanics":
                image = mechanics.frame(t)
            else:
                image = chart.frame(t, duration)
            process.stdin.write(image.tobytes())
            total += 1
    process.stdin.close()
    if process.wait() != 0:
        raise SystemExit("ffmpeg failed")
    elapsed = time.time() - started
    print(f"{OUT}: {sum(d for _n, d in SEGMENTS):.1f}s, {total} frames")
    print(f"Render time: {elapsed:.1f}s ({total / elapsed:.1f} fps), size {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
