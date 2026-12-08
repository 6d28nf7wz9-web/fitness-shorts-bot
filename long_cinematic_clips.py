"""Build long-form chapter clips from the approved cinematic shot library.

The stock-footage stage (`long_clips.py`) drops unrelated b-roll into the video.
This stage keeps the channel's own look instead: one 16:9 shot from the approved
library per chapter, the same character in the same gym under the same light,
with the chapter heading set into the frame the way the Shorts set theirs.

It writes the same `chunks.json` shape `long_assemble.py` already reads, so the
voice, the word captions, the chapter markers and the music are unchanged.

No motion inside the shot. The owner rejected a cut that shook, and ffmpeg's
zoompan snaps to whole pixels, which is exactly what shook. The plates hold
still and the captions carry the movement.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path("output/long")
CHUNK_DIR = OUT_DIR / "cinematic"
LIBRARY = Path("merged_look/cinematic/library_wide")
SIZE = (1920, 1080)
FPS = 30

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

PANEL = (14, 16, 20)
ACCENT = (255, 90, 82)
INK = (247, 242, 234)


def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _cover(path: Path) -> Image.Image:
    image = Image.open(path).convert("RGB")
    width, height = image.size
    scale = max(SIZE[0] / width, SIZE[1] / height)
    image = image.resize((int(round(width * scale)), int(round(height * scale))), Image.LANCZOS)
    left = (image.size[0] - SIZE[0]) // 2
    top = (image.size[1] - SIZE[1]) // 2
    return image.crop((left, top, left + SIZE[0], top + SIZE[1]))


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    words, lines, current = text.split(), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _plate(shot: Path, heading: str, index: int, total: int, out_path: Path) -> Path:
    image = _cover(shot)
    draw = ImageDraw.Draw(image, "RGBA")

    # Chapter panel, top left, clear of the presenter.
    title_font = _font(FONT_BOLD, 62)
    label_font = _font(FONT_BOLD, 26)
    lines = _wrap(draw, heading, title_font, 760)
    box_h = 84 + 74 * len(lines)
    draw.rounded_rectangle([70, 70, 70 + 820, 70 + box_h], radius=18,
                           fill=PANEL + (205,), outline=(255, 190, 122, 210), width=2)
    draw.text((100, 92), f"FITFUEL  ·  CHAPTER {index} OF {total}", font=label_font,
              fill=ACCENT + (255,))
    y = 140
    for line in lines:
        draw.text((100, y), line, font=title_font, fill=INK + (255,))
        y += 74

    # Small mark bottom right, so the frame never looks like an accident.
    draw.text((SIZE[0] - 250, SIZE[1] - 90), "FITFUEL", font=_font(FONT_BOLD, 34),
              fill=(255, 255, 255, 120))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path


def _clip(plate: Path, seconds: float, out_path: Path) -> Path:
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(plate),
        "-t", f"{seconds:.2f}", "-vf", f"scale={SIZE[0]}:{SIZE[1]},format=yuv420p,fps={FPS}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), str(out_path),
    ], check=True)
    return out_path


def main() -> None:
    timeline = json.loads((OUT_DIR / "timeline.json").read_text(encoding="utf-8"))
    job = json.loads((OUT_DIR / "job.json").read_text(encoding="utf-8"))
    queue = json.loads(Path(job["queue_file"]).read_text(encoding="utf-8"))

    shots = sorted(LIBRARY.glob("shot*.jpg")) + sorted(LIBRARY.glob("shot*.png"))
    if not shots:
        raise SystemExit(f"No shots in {LIBRARY}")

    sections = timeline["sections"]
    offset = int(os.environ.get("CINEMATIC_SHOT_OFFSET", "0") or 0)
    total = timeline["duration"]

    if len(sections) > len(shots):
        raise SystemExit(
            f"{len(sections)} chapters but only {len(shots)} wide shots; "
            "add shots so no chapter repeats one"
        )

    # Spread the chapters across the library instead of taking the next few in
    # order, so neighbouring chapters never look like the same photograph.
    step = max(1, len(shots) // max(len(sections), 1))

    chunks = []
    for index, section in enumerate(sections, start=1):
        shot = shots[(offset + (index - 1) * step) % len(shots)]
        heading = section.get("heading") or queue.get("title", "")
        start = float(section["start"])
        end = float(section["end"])
        if index == len(sections):
            end = max(end, total + 2.0)
        seconds = max(end - start, 1.5)

        plate = _plate(shot, heading, index, len(sections),
                       CHUNK_DIR / f"plate{index:02d}.png")
        clip = _clip(plate, seconds, CHUNK_DIR / f"chunk{index:02d}.mp4")
        chunks.append({
            "file": str(clip), "start": round(start, 2), "end": round(start + seconds, 2),
            "section": index - 1, "query": shot.stem, "asset_id": shot.stem,
        })
        print(f"  chapter {index}: {shot.stem} for {seconds:.1f}s  '{heading[:48]}'")

    (OUT_DIR / "chunks.json").write_text(json.dumps(chunks, indent=2), encoding="utf-8")
    print(f"Wrote {len(chunks)} cinematic chapters, {total:.1f}s of narration")


if __name__ == "__main__":
    main()
