"""Stickman visual track for long-form videos.

Turns the narration into a sequence of animated stickman beats: one animation
per beat, timed to the burned-in captions, cut together into a silent 1080p
track that the assembler muxes with the narration.

Beats come from the caption timings, so the picture changes where the voice
does. Each beat gets the animation that matches what is being said (push-up
reps, a walker, a growing muscle, rising bars, a clock, a pulse), never the
same one twice in a row.

    track, metrics = build_track(script, "captions.srt", "segments/video_track.mp4", 162.8)
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import long_form_anim as anim
import long_form_style_b as style_b

W, H = 1920, 1080
FPS = 30
BEAT_SECONDS = 11.0
_TIME = re.compile(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)")


def _seconds(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(path: str | Path) -> list[dict]:
    blocks = []
    for raw in Path(path).read_text(encoding="utf-8").replace("\r", "").split("\n\n"):
        lines = [line for line in raw.strip().split("\n") if line.strip()]
        if len(lines) < 2:
            continue
        match = _TIME.search(lines[1] if _TIME.search(lines[1] or "") else lines[0])
        if not match:
            continue
        text = " ".join(lines[2:] if _TIME.search(lines[1]) else lines[1:]).strip()
        if not text:
            continue
        start = _seconds(*match.groups()[:4])
        end = _seconds(*match.groups()[4:])
        if end > start:
            blocks.append({"start": start, "end": end, "text": text})
    return blocks


def beats(captions: list[dict], target: float = BEAT_SECONDS) -> list[dict]:
    """Group caption blocks into beats of roughly `target` seconds."""
    grouped: list[dict] = []
    for block in captions:
        if grouped and (block["end"] - grouped[-1]["start"]) <= target:
            grouped[-1]["end"] = block["end"]
            grouped[-1]["text"] = f"{grouped[-1]['text']} {block['text']}".strip()
        else:
            grouped.append(dict(block))
    return grouped


def assign_scenes(grouped: list[dict]) -> list[dict]:
    previous = None
    counts: dict[str, int] = {}
    for beat in grouped:
        name = anim.scene_for(beat["text"])
        if name == previous:
            alternatives = [s for s in anim.SCENES if s != previous and s != "idle"]
            name = min(alternatives, key=lambda s: counts.get(s, 0))
        counts[name] = counts.get(name, 0) + 1
        beat["scene"] = name
        previous = name
    return grouped


def build_track(
    script: dict,
    srt_path: str | Path,
    out_path: str | Path,
    duration: float,
    size: tuple[int, int] = (W, H),
    fps: int = FPS,
) -> tuple[Path, dict]:
    grouped = style_b.mark_science(assign_scenes(beats(parse_srt(srt_path))))
    if not grouped:
        raise RuntimeError("No caption timings to build stickman beats from.")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_frames = max(1, int(round(duration * fps)))
    command = [
        "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", str(out_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    written = 0
    try:
        for index, beat in enumerate(grouped):
            beat_start = beat["start"]
            beat_end = grouped[index + 1]["start"] if index + 1 < len(grouped) else duration
            beat_duration = max(0.2, beat_end - beat_start)
            frames = int(round((beat_end - beat_start) * fps))
            for frame_index in range(frames):
                if written >= total_frames:
                    break
                image = style_b.frame_for_beat(beat, frame_index / fps, beat_duration, size=size)
                process.stdin.write(image.tobytes())
                written += 1
        while written < total_frames:
            image = style_b.frame_for_beat(grouped[-1], 0.0, 1.0, size=size)
            process.stdin.write(image.tobytes())
            written += 1
    finally:
        process.stdin.close()
        if process.wait() != 0:
            raise RuntimeError("ffmpeg failed while writing the stickman track")

    metrics = {
        "beats": [{"scene": b["scene"], "science": b.get("science", ""), "start": round(b["start"], 2), "text": b["text"][:90]} for b in grouped],
        "beat_count": len(grouped),
        "frames": written,
        "fps": fps,
        "scene_usage": {name: sum(1 for b in grouped if b["scene"] == name) for name in anim.SCENES},
    }
    (out_path.parent / "stickman_track_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return out_path, metrics


def build_track_for_script(script: dict, srt_path: str | Path, work_dir: str | Path, duration: float) -> Path:
    track, metrics = build_track(script, srt_path, Path(work_dir) / "video_track.mp4", duration)
    print(f"[stickman] {metrics['beat_count']} beats, {metrics['frames']} frames, "
          f"scenes: {', '.join(f'{k}={v}' for k, v in metrics['scene_usage'].items() if v)}")
    return track
