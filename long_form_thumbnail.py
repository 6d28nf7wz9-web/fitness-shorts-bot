"""Create high-contrast, face-free long-form YouTube thumbnails with Pillow.

Backgrounds are sampled from the royalty-free Pexels/Pixabay B-roll bank.
OpenCV is used only to inspect video frames and reject frames containing faces;
Pillow handles cropping, darkening, typography, and PNG output.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, PngImagePlugin


WIDTH = 1280
HEIGHT = 720
PROVIDER_LICENSES = {
    "pexels": "https://www.pexels.com/license/",
    "pixabay": "https://pixabay.com/service/license-summary/",
}
VARIANTS = (
    {"name": "bold", "accent": (255, 214, 10), "position": "left"},
    {"name": "electric", "accent": (0, 235, 255), "position": "right"},
    {"name": "energy", "accent": (183, 255, 0), "position": "bottom"},
)
FACE_FRAME_POINTS = (0.12, 0.24, 0.36, 0.48, 0.60, 0.72, 0.84, 0.94)


class ThumbnailError(RuntimeError):
    """Raised when a safe, relevant thumbnail cannot be created."""


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    )
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _normal_word(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def headline_words(title: str, key_word: str) -> list[str]:
    """Build a truthful 3–5 word headline from title words plus the key word."""
    title_words = re.findall(r"[A-Za-z0-9]+(?:[-’'][A-Za-z0-9]+)*", title)
    key_parts = re.findall(r"[A-Za-z0-9]+(?:[-’'][A-Za-z0-9]+)*", key_word)
    if len(title_words) < 3 or len(key_parts) != 1:
        raise ThumbnailError("Provide a title with at least three words and a single-word key word.")
    key = key_parts[0]
    key_index = next(
        (index for index, word in enumerate(title_words) if _normal_word(word) == _normal_word(key)),
        None,
    )
    if key_index is None:
        raise ThumbnailError("The key word must appear in the title; headline text is never invented.")
    if len(title_words) <= 5:
        return title_words
    start = max(0, min(key_index - 2, len(title_words) - 5))
    return title_words[start:start + 5]


def _face_free_frame(video_path: str | Path) -> Image.Image | None:
    """Return a video frame with no detected frontal/profile face, else None."""
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover - exercised in runtime environments
        raise ThumbnailError(
            "OpenCV is required for the no-real-faces safety check. Install requirements.txt."
        ) from exc

    video = cv2.VideoCapture(str(video_path))
    if not video.isOpened():
        video.release()
        return None
    frontal = cv2.CascadeClassifier(
        str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
    )
    profile_path = Path(cv2.data.haarcascades) / "haarcascade_profileface.xml"
    profile = cv2.CascadeClassifier(str(profile_path))
    if frontal.empty() or profile.empty():
        video.release()
        raise ThumbnailError("OpenCV face-detection models are unavailable; refusing an unchecked background.")
    frame_count = int(video.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    if frame_count <= 0:
        video.release()
        return None
    try:
        for fraction in FACE_FRAME_POINTS:
            video.set(cv2.CAP_PROP_POS_FRAMES, min(frame_count - 1, int(frame_count * fraction)))
            ok, frame = video.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = list(frontal.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5))
            faces.extend(profile.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5))
            flipped = cv2.flip(gray, 1)
            faces.extend(profile.detectMultiScale(flipped, scaleFactor=1.1, minNeighbors=5))
            if faces:
                continue
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb)
    finally:
        video.release()
    return None


def _manifest_candidates(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: dict[tuple[str, str], dict[str, Any]] = {}
    for section in manifest.get("sections", []):
        for segment in section.get("clips", []):
            clip = segment.get("clip") or {}
            provider = clip.get("provider")
            expected_license = PROVIDER_LICENSES.get(provider)
            if not expected_license or (clip.get("license") or {}).get("url") != expected_license:
                continue
            local_path = clip.get("local_path")
            if not local_path:
                continue
            key = (provider, str(clip.get("id", local_path)))
            previous = candidates.get(key)
            if previous is None or float(clip.get("relevance_score", 0)) > float(previous.get("relevance_score", 0)):
                candidates[key] = clip
    return sorted(
        candidates.values(),
        key=lambda clip: (-float(clip.get("relevance_score", 0)), clip["provider"], str(clip.get("id", ""))),
    )


def _cover_crop(image: Image.Image) -> Image.Image:
    image = image.convert("RGB")
    source_ratio = image.width / image.height
    target_ratio = WIDTH / HEIGHT
    if source_ratio > target_ratio:
        new_width = int(image.height * target_ratio)
        left = (image.width - new_width) // 2
        image = image.crop((left, 0, left + new_width, image.height))
    else:
        new_height = int(image.width / target_ratio)
        top = (image.height - new_height) // 2
        image = image.crop((0, top, image.width, top + new_height))
    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def _wrap_words(words: list[str], font: Any, draw: ImageDraw.ImageDraw, max_width: int) -> list[list[str]]:
    lines: list[list[str]] = []
    current: list[str] = []
    for word in words:
        candidate = current + [word]
        if current and draw.textbbox((0, 0), " ".join(candidate), font=font, stroke_width=2)[2] > max_width:
            lines.append(current)
            current = [word]
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _draw_headline(image: Image.Image, words: list[str], key_word: str, variant: dict[str, Any]) -> None:
    draw = ImageDraw.Draw(image)
    position = variant["position"]
    max_width = 690 if position != "bottom" else 1080
    font_size = 116
    while font_size >= 66:
        font = _font(font_size)
        lines = _wrap_words(words, font, draw, max_width)
        line_height = font_size + 18
        if len(lines) <= 2 and len(lines) * line_height <= 290:
            break
        font_size -= 6
    if font_size < 66:
        raise ThumbnailError("Title is too long to fit legibly in a 3–5 word thumbnail headline.")

    stroke = 8
    shadow = (0, 0, 0)
    line_widths = [
        draw.textbbox((0, 0), " ".join(line), font=font, stroke_width=stroke)[2]
        for line in lines
    ]
    total_height = len(lines) * line_height
    if position == "left":
        x = 76
        y = (HEIGHT - total_height) // 2
        align = "left"
    elif position == "right":
        x = WIDTH - 76
        y = (HEIGHT - total_height) // 2
        align = "right"
    else:
        x = 76
        y = HEIGHT - total_height - 78
        align = "left"

    key_norm = _normal_word(key_word)
    for line, width in zip(lines, line_widths):
        words_in_line = line
        line_text = " ".join(words_in_line)
        line_width = width
        line_x = x if align == "left" else x - line_width
        cursor_x = line_x
        for index, word in enumerate(words_in_line):
            display = word + (" " if index < len(words_in_line) - 1 else "")
            color = variant["accent"] if _normal_word(word) == key_norm else (255, 255, 255)
            draw.text(
                (cursor_x + 4, y + 7),
                display,
                font=font,
                fill=shadow,
                stroke_width=stroke + 2,
                stroke_fill=shadow,
            )
            draw.text(
                (cursor_x, y),
                display,
                font=font,
                fill=color,
                stroke_width=stroke,
                stroke_fill=(8, 8, 8),
            )
            cursor_x += draw.textlength(display, font=font)
        y += line_height


class LongFormThumbnailGenerator:
    def __init__(self, frame_loader=None):
        self.frame_loader = frame_loader or _face_free_frame

    def generate(
        self,
        title: str,
        key_word: str,
        manifest: dict[str, Any] | None,
        output_dir: str | Path,
    ) -> list[Path]:
        words = headline_words(title, key_word)
        candidates = _manifest_candidates(manifest or {})
        background = None
        selected_clip = None
        for clip in candidates:
            path = Path(clip["local_path"])
            if not path.is_file():
                continue
            try:
                background = self.frame_loader(path)
            except (OSError, ThumbnailError):
                continue
            if background is not None:
                selected_clip = clip
                break
        if background is None:
            if manifest is not None:
                raise ThumbnailError(
                    "No suitable royalty-free B-roll frame without a detected face was found. "
                    "Add relevant Pexels/Pixabay clips to the B-roll bank; no fallback image is used."
                )
            # Stickman mode has no B-roll bank: use the brand's dark card instead of failing.
            background = Image.new("RGB", (WIDTH, HEIGHT), (23, 25, 35))

        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        paths = []
        for index, variant in enumerate(VARIANTS, start=1):
            canvas = _cover_crop(background)
            canvas = ImageEnhance.Brightness(canvas).enhance(0.48)
            overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 62))
            canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
            _draw_headline(canvas, words, key_word, variant)
            destination = output / f"thumbnail_{index}_{variant['name']}.png"
            png_metadata = PngImagePlugin.PngInfo()
            if selected_clip:
                png_metadata.add_text("B-roll provider", str(selected_clip["provider"]))
                png_metadata.add_text("B-roll creator", str(selected_clip.get("creator", "Unknown")))
                png_metadata.add_text("B-roll source", str(selected_clip.get("source_url", "")))
                png_metadata.add_text("B-roll license", str((selected_clip.get("license") or {}).get("url", "")))
            else:
                png_metadata.add_text("Background", "stickman brand card (no B-roll)")
            canvas.save(destination, format="PNG", optimize=True, pnginfo=png_metadata)
            paths.append(destination)
        return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate three long-form YouTube thumbnail variants.")
    parser.add_argument("--title", required=True)
    parser.add_argument("--key-word", required=True)
    parser.add_argument("--manifest", help="JSON manifest produced by long_form_broll.py (omit for stickman videos).")
    parser.add_argument("--output-dir", default="output/long_form_thumbnails")
    args = parser.parse_args(argv)
    try:
        manifest = None
        if args.manifest:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            if not isinstance(manifest, dict):
                raise ThumbnailError("B-roll manifest must be a JSON object.")
        paths = LongFormThumbnailGenerator().generate(
            args.title, args.key_word, manifest, args.output_dir
        )
        print("Created thumbnails:")
        for path in paths:
            print(path)
        return 0
    except (OSError, ValueError, ThumbnailError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
