"""Assemble long-form script, narration, licensed B-roll, captions and music into 1080p MP4."""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

WIDTH, HEIGHT = 1920, 1080
CUT_SECONDS = 6.0
MAX_CUT_SECONDS = 8.0
DEFAULT_VOICE = "en-US-AndrewNeural"
DEFAULT_KOKORO_VOICE = os.getenv("KOKORO_VOICE") or "am_michael"
KOKORO_SPEED = float(os.getenv("KOKORO_SPEED") or 1.08)
EDGE_VOICE_RE = re.compile(r"^[a-z]{2}-[A-Z]{2}-")


class AssemblyError(RuntimeError):
    pass


def narration_text(script: dict[str, Any]) -> str:
    parts: list[str] = []
    hook = script.get("hook") or {}
    if hook.get("narration"):
        parts.append(str(hook["narration"]).strip())
    for section in script.get("sections", []):
        if section.get("narration"):
            parts.append(str(section["narration"]).strip())
    outro = script.get("outro") or {}
    if outro.get("narration"):
        parts.append(str(outro["narration"]).strip())
    if outro.get("disclaimer"):
        parts.append(str(outro["disclaimer"]).strip())
    text = "\n\n".join(part for part in parts if part)
    if not text:
        raise AssemblyError("Script contains no narration.")
    return text


async def synthesize_edge_tts(text: str, destination: Path, voice: str = DEFAULT_VOICE) -> None:
    try:
        import edge_tts
    except ImportError as exc:
        raise AssemblyError("edge-tts is required for the edge_tts voice engine.") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(destination))


async def synthesize_kokoro(text: str, destination: Path, voice: str | None = None) -> None:
    try:
        import kokoro_voice
    except ImportError as exc:
        raise AssemblyError("kokoro-onnx is required for the kokoro voice engine.") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(
        kokoro_voice.synthesize_mp3, text, destination, voice=voice, speed=KOKORO_SPEED
    )


def resolve_narration(
    script: dict[str, Any],
    voice_engine: str,
    audio_path: str | Path | None,
    output_audio: str | Path,
    voice: str = DEFAULT_VOICE,
) -> Path:
    destination = Path(output_audio)
    if voice_engine == "recorded":
        if not audio_path:
            raise AssemblyError("voice_engine=recorded requires --recorded-audio.")
        source = Path(audio_path)
        if not source.is_file():
            raise AssemblyError(f"Recorded narration file not found: {source}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    elif voice_engine == "edge_tts":
        if audio_path:
            raise AssemblyError("Do not pass --recorded-audio when voice_engine=edge_tts.")
        asyncio.run(synthesize_edge_tts(narration_text(script), destination, voice or DEFAULT_VOICE))
    elif voice_engine == "kokoro":
        if audio_path:
            raise AssemblyError("Do not pass --recorded-audio when voice_engine=kokoro.")
        # An edge voice name cannot be used here; fall back to the Kokoro default.
        kokoro_voice = voice if voice and not EDGE_VOICE_RE.match(voice) else None
        asyncio.run(synthesize_kokoro(narration_text(script), destination, kokoro_voice))
    else:
        raise AssemblyError("voice_engine must be kokoro, edge_tts or recorded.")
    return destination


def _run_checked(command: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        tail = detail[-4000:] if detail else "(no stderr captured)"
        raise AssemblyError(f"Command failed (exit {exc.returncode}); stderr tail:\n{tail}") from exc


def probe_duration(path: str | Path) -> float:
    result = _run_checked(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=duration",
         "-of", "json", str(path)]
    )
    metadata = json.loads(result.stdout)
    def positive_seconds(value):
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return None
        return seconds if math.isfinite(seconds) and seconds > 0 else None
    duration = positive_seconds(metadata.get("format", {}).get("duration"))
    if duration is not None:
        return duration
    stream_durations = [positive_seconds(stream.get("duration")) for stream in metadata.get("streams", [])]
    valid = [value for value in stream_durations if value is not None]
    if not valid:
        raise AssemblyError(f"No positive stream or container duration for {path}")
    return max(valid)


def validate_music_license(music_path: str | Path | None, license_url: str | None) -> None:
    if not music_path:
        return
    if not Path(music_path).is_file():
        raise AssemblyError(f"Music file not found: {music_path}")
    if not license_url or not license_url.startswith("https://"):
        raise AssemblyError("Music requires an HTTPS royalty-free license/source URL; unverified music is rejected.")


def _manifest_segments(manifest: dict[str, Any], target_duration: float) -> list[dict[str, Any]]:
    """Split at assignment boundaries so valid clips are never dropped at slot edges."""
    if target_duration <= 0:
        raise AssemblyError("Narration duration must be positive.")
    assignments = []
    count = max(1, math.ceil(target_duration / CUT_SECONDS))
    while count > 1 and target_duration / count < 4.0:
        count -= 1
    slot = target_duration / count
    boundaries = {0.0, float(target_duration)}
    boundaries.update(min(float(target_duration), index * slot) for index in range(1, count))
    for section in manifest.get("sections", []):
        for item in section.get("clips", []):
            start = max(0.0, float(item.get("start_seconds", 0)))
            duration = float(item.get("duration_seconds", 0))
            if duration <= 0:
                continue
            end = min(float(target_duration), start + duration)
            if end <= start:
                continue
            clip = item.get("clip") if item.get("status") == "covered" else None
            path = Path(clip["local_path"]) if clip and clip.get("local_path") else None
            assignments.append({"start": start, "end": end,
                                "path": path if path and path.is_file() else None,
                                "section": section.get("section", "")})
            boundaries.update((start, end))
    ordered = sorted(boundaries)
    segments = []
    for start, end in zip(ordered, ordered[1:]):
        if end - start < 1 / 120:
            continue
        matching = next((item for item in assignments
                         if item["path"] and item["start"] <= start + 1e-6
                         and item["end"] >= end - 1e-6), None)
        segments.append({"path": matching["path"] if matching else None,
                         "source_start": max(0.0, start - matching["start"]) if matching else 0.0,
                         "duration": end - start,
                         "section": matching["section"] if matching else "Visual gap"})
    if not segments:
        raise AssemblyError("No renderable video segments were produced.")
    return segments


def build_video_track(manifest: dict[str, Any], duration: float, work_dir: Path) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    segments = _manifest_segments(manifest, duration)
    concat_file = work_dir / "video_segments.txt"
    segment_files: list[Path] = []
    metrics = {"covered_seconds": 0.0, "slate_seconds": 0.0, "segments": []}
    for index, segment in enumerate(segments, start=1):
        output = work_dir / f"segment_{index:04d}.mp4"
        seconds = max(1 / 30, float(segment["duration"]))
        source = segment["path"]
        if source:
            try:
                source_duration = probe_duration(source)
                source_start = float(segment["source_start"])
                if source_start >= source_duration:
                    source_start = max(0.0, source_duration - 1 / 30)
                available = max(1 / 30, source_duration - source_start)
                hold = max(0.0, seconds - available)
                video_filter = f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},setsar=1,fps=30"
                if hold > 0:
                    video_filter += f",tpad=stop_mode=clone:stop_duration={hold:.6f}"
                _run_checked(["ffmpeg", "-y", "-ss", f"{source_start:.6f}", "-i", str(source),
                              "-t", f"{seconds:.6f}", "-an", "-vf", video_filter,
                              "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                              "-movflags", "+faststart", str(output)])
                actual = probe_duration(output)
            except AssemblyError as exc:
                print(f"[visual] unusable stock cut {index}, using a slate: {exc}", file=sys.stderr)
                source = None
        if not source:
            _run_checked(["ffmpeg", "-y", "-f", "lavfi", "-i",
                          f"color=c=0x171923:s={WIDTH}x{HEIGHT}:r=30:d={seconds:.6f}",
                          "-vf", "format=yuv420p", "-an", "-c:v", "libx264",
                          "-preset", "veryfast", str(output)])
            actual = probe_duration(output)
        kind = "covered" if segment["path"] and source else "slate"
        metrics[f"{kind}_seconds"] += actual
        metrics["segments"].append({"path": str(output), "kind": kind,
                                    "actual_duration_seconds": actual,
                                    "timeline_start_seconds": sum(x["actual_duration_seconds"] for x in metrics["segments"])})
        segment_files.append(output)
    concat_file.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in segment_files), encoding="utf-8")
    video_track = work_dir / "video_track.mp4"
    _run_checked(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                  "-t", f"{duration:.6f}", "-c:v", "libx264", "-preset", "veryfast",
                  "-pix_fmt", "yuv420p", "-r", "30", str(video_track)])
    metrics["assembled_track_duration_seconds"] = probe_duration(video_track)
    # Attribute only frames that survived the final track trim to covered/slate totals.
    metrics["covered_seconds"] = 0.0
    metrics["slate_seconds"] = 0.0
    for item in metrics["segments"]:
        start = float(item["timeline_start_seconds"])
        actual = max(0.0, min(float(item["actual_duration_seconds"]),
                              metrics["assembled_track_duration_seconds"] - start))
        metrics[f"{item['kind']}_seconds"] += actual
    (work_dir / "video_track_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return video_track

def _timestamp(seconds: float) -> str:
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def transcribe_to_srt(audio_path: str | Path, destination: str | Path, model_size: str = "base") -> Path:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise AssemblyError("faster-whisper is required to create timed burned-in captions.") from exc
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(audio_path), word_timestamps=True, vad_filter=True)
    words: list[tuple[float, float, str]] = []
    for segment in segments:
        for word in (getattr(segment, "words", None) or []):
            token = str(getattr(word, "word", "")).strip()
            if token:
                words.append((float(word.start), float(word.end), token))
    if not words:
        raise AssemblyError("Speech transcription returned no timed words; refusing to render without captions.")
    captions = []
    current: list[tuple[float, float, str]] = []
    for word in words:
        current.append(word)
        text = " ".join(item[2] for item in current)
        if len(current) >= 8 or re.search(r"[.!?]$", word[2]):
            captions.append(current)
            current = []
    if current:
        captions.append(current)
    lines = []
    for index, group in enumerate(captions, start=1):
        text = " ".join(item[2] for item in group).replace("-->", "→")
        lines.extend([str(index), f"{_timestamp(group[0][0])} --> {_timestamp(group[-1][1])}", text, ""])
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")
    return output


def render_final(
    video_track: str | Path,
    narration: str | Path,
    srt_path: str | Path,
    output: str | Path,
    music_path: str | Path | None = None,
    music_license_url: str | None = None,
    music_volume: float = 0.08,
) -> Path:
    validate_music_license(music_path, music_license_url)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    subtitle_path = Path(srt_path).resolve().as_posix().replace(":", "\\:").replace("'", "\\'")
    video_filter = (
        f"subtitles='{subtitle_path}':force_style='FontName=DejaVu Sans,FontSize=15,"
        "Bold=0,Outline=1.6,Shadow=0,MarginV=38,Alignment=2'"
    )
    command = ["ffmpeg", "-y", "-i", str(video_track), "-i", str(narration)]
    if music_path:
        command += ["-stream_loop", "-1", "-i", str(music_path)]
        filter_complex = (
            f"[0:v]{video_filter}[v];"
            f"[1:a]volume=1.0[voice];[2:a]volume={music_volume:.3f}[music];"
            "[voice][music]amix=inputs=2:duration=first:dropout_transition=2[a]"
        )
        command += ["-filter_complex", filter_complex, "-map", "[v]", "-map", "[a]"]
    else:
        command += ["-vf", video_filter, "-map", "0:v:0", "-map", "1:a:0"]
    command += [
        "-t", str(probe_duration(narration)), "-c:v", "libx264", "-preset", "medium",
        "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(destination),
    ]
    _run_checked(command)
    return destination


def assemble(
    script_path: str | Path,
    manifest_path: str | Path,
    output_dir: str | Path,
    voice_engine: str = "kokoro",
    recorded_audio: str | Path | None = None,
    voice: str = DEFAULT_VOICE,
    music_path: str | Path | None = None,
    music_license_url: str | None = None,
    visual_engine: str = "stickman",
) -> Path:
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    if not isinstance(script, dict):
        raise AssemblyError("Script must be a JSON object.")
    manifest: dict[str, Any] = {}
    if visual_engine == "broll":
        if not manifest_path:
            raise AssemblyError("visual_engine=broll requires a B-roll manifest.")
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise AssemblyError("B-roll manifest must be a JSON object.")
    elif visual_engine != "stickman":
        raise AssemblyError("visual_engine must be stickman or broll.")
    validate_music_license(music_path, music_license_url)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    audio_suffix = Path(recorded_audio).suffix if voice_engine == "recorded" and recorded_audio else ".mp3"
    audio = resolve_narration(script, voice_engine, recorded_audio, output / f"narration{audio_suffix}", voice)
    duration = probe_duration(audio)
    # Fail fast on decoder/model errors before rendering the B-roll track.
    captions = transcribe_to_srt(audio, output / "captions.srt")
    if visual_engine == "stickman":
        from long_form_stickman import build_track_for_script

        video_track = build_track_for_script(script, captions, output / "segments", duration)
    else:
        video_track = build_video_track(manifest, duration, output / "segments")
    final = render_final(video_track, audio, captions, output / "final_long.mp4",
                         music_path, music_license_url)
    metadata = {
        "topic": script.get("topic", ""),
        "duration_seconds": duration,
        "resolution": "1920x1080",
        "frame_rate": 30,
        "voice_engine": voice_engine,
        "voice": (
            (voice or DEFAULT_VOICE) if voice_engine == "edge_tts"
            else (voice if voice_engine == "kokoro" and voice and not EDGE_VOICE_RE.match(voice)
                  else DEFAULT_KOKORO_VOICE if voice_engine == "kokoro" else "recorded")
        ),
        "visual_engine": visual_engine,
        "music": str(music_path) if music_path else None,
        "music_license_url": music_license_url if music_path else None,
        "music_volume": 0.08 if music_path else 0,
        "caption_file": str(captions),
    }
    if visual_engine == "stickman":
        stick = json.loads((output / "segments" / "stickman_track_metrics.json").read_text(encoding="utf-8"))
        metadata["stickman_beats"] = stick["beat_count"]
        metadata["stickman_frames"] = stick["frames"]
        metadata["stickman_scene_usage"] = stick["scene_usage"]
    else:
        track_metrics = json.loads((output / "segments" / "video_track_metrics.json").read_text(encoding="utf-8"))
        metadata.update({
            "cut_target_seconds": CUT_SECONDS,
            "broll_uncovered_seconds": manifest.get("uncovered_seconds", 0),
            "broll_covered_seconds_actual": track_metrics["covered_seconds"],
            "broll_slate_seconds_actual": track_metrics["slate_seconds"],
            "video_track_duration_actual": track_metrics["assembled_track_duration_seconds"],
        })
    (output / "assembly_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return final


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble a 1080p 16:9 long-form video.")
    parser.add_argument("--script", required=True)
    parser.add_argument("--manifest", help="B-roll manifest (required for --visual-engine broll)")
    parser.add_argument("--output-dir", default="output/long_video")
    parser.add_argument("--voice-engine", choices=("kokoro", "edge_tts", "recorded"), default="kokoro")
    parser.add_argument("--visual-engine", choices=("stickman", "broll"), default="stickman")
    parser.add_argument("--recorded-audio")
    parser.add_argument("--voice", default=os.getenv("LONG_FORM_TTS_VOICE", ""))
    parser.add_argument("--music")
    parser.add_argument("--music-license-url")
    args = parser.parse_args(argv)
    try:
        result = assemble(args.script, args.manifest, args.output_dir, args.voice_engine,
                          args.recorded_audio, args.voice, args.music, args.music_license_url,
                          args.visual_engine)
        print(f"Rendered 1080p video: {result}")
        return 0
    except (OSError, ValueError, AssemblyError, subprocess.CalledProcessError) as exc:
        print(f"Assembly failed: {str(exc)[-4200:]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
