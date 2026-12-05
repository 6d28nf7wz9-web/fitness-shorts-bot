"""Kokoro narration engine for the FitFuel Shorts pipeline (CPU only).

Set TTS_ENGINE=kokoro to narrate with Kokoro v1.0 instead of edge-tts. Kokoro
runs through onnxruntime on the CPU, so a GitHub runner needs no GPU, and once
the model files are cached the narration step needs no network at all.

Licences: kokoro-onnx code is MIT; the Kokoro v1.0 weights are Apache-2.0.
Both allow commercial use.

The model files are downloaded once into KOKORO_MODEL_DIR (default
~/.cache/kokoro) and reused by the workflow cache.

    from kokoro_voice import synthesize_mp3
    seconds = synthesize_mp3("Twenty push-ups a day.", "output/audio/scene_1.mp3")
"""
from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.request
import wave
from pathlib import Path

MODEL_VERSION = "v1.0"
MODEL_FILES = {
    "kokoro-v1.0.onnx": (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/kokoro-v1.0.onnx",
        325532387,
    ),
    "voices-v1.0.bin": (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/"
        "model-files-v1.0/voices-v1.0.bin",
        28214398,
    ),
}

# `or` rather than a getenv default: a workflow input that passes an empty
# string must fall back to the default, not ask Kokoro for a voice named "".
DEFAULT_VOICE = os.getenv("KOKORO_VOICE") or "am_michael"
DEFAULT_SPEED = float(os.getenv("KOKORO_SPEED") or 1.08)
SAMPLE_RATE = 24000
# kokoro-onnx handles a few hundred characters per call; split long scenes on
# sentence boundaries so a long narration never gets cut short.
MAX_CHARS = 480

_kokoro = None


def model_dir() -> Path:
    return Path(os.getenv("KOKORO_MODEL_DIR") or Path.home() / ".cache" / "kokoro")


def _download(url: str, dest: Path, expected_size: int, attempts: int = 3) -> None:
    part = dest.with_suffix(dest.suffix + ".part")
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            print(f"Downloading {dest.name} (attempt {attempt}/{attempts})")
            with urllib.request.urlopen(url, timeout=120) as response, open(part, "wb") as fh:
                while True:
                    block = response.read(1024 * 256)
                    if not block:
                        break
                    fh.write(block)
            size = part.stat().st_size
            if size != expected_size:
                raise RuntimeError(f"{dest.name}: got {size} bytes, expected {expected_size}")
            part.replace(dest)
            return
        except Exception as exc:  # noqa: BLE001 - retried, then raised
            last_error = exc
            print(f"  {dest.name} download failed: {str(exc)[:200]}")
            if part.exists():
                part.unlink()
            if attempt < attempts:
                time.sleep(5 * attempt)
    raise RuntimeError(f"Could not download {dest.name}: {last_error}")


def ensure_models() -> tuple[Path, Path]:
    """Return (model, voices) paths, downloading them once if they are missing."""
    directory = model_dir()
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, (url, size) in MODEL_FILES.items():
        path = directory / name
        if not path.exists() or path.stat().st_size != size:
            _download(url, path, size)
        paths.append(path)
    return paths[0], paths[1]


def get_kokoro():
    """Load (and cache) the Kokoro engine. The first call takes about a second."""
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro  # lazy: edge-tts runs never import onnx

        model, voices = ensure_models()
        started = time.time()
        _kokoro = Kokoro(str(model), str(voices))
        print(f"Kokoro loaded in {time.time() - started:.2f}s from {model_dir()}")
    return _kokoro


def _chunks(text: str) -> list[str]:
    text = " ".join(text.split())
    if len(text) <= MAX_CHARS:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks, current = [], ""
    for sentence in sentences:
        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= MAX_CHARS:
            current = f"{current} {sentence}"
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def synthesize_samples(text: str, voice: str | None = None, speed: float | None = None,
                       lang: str = "en-us"):
    """Return (float32 samples, sample_rate) for one narration string."""
    import numpy as np

    engine = get_kokoro()
    voice = voice or DEFAULT_VOICE
    speed = DEFAULT_SPEED if speed is None else speed
    pieces = []
    rate = SAMPLE_RATE
    for chunk in _chunks(text):
        samples, rate = engine.create(chunk, voice=voice, speed=speed, lang=lang)
        pieces.append(samples)
    if len(pieces) == 1:
        return pieces[0], rate
    gap = np.zeros(int(rate * 0.12), dtype=pieces[0].dtype)
    joined = []
    for index, piece in enumerate(pieces):
        if index:
            joined.append(gap)
        joined.append(piece)
    return np.concatenate(joined), rate


def synthesize_wav(text: str, out_path: str | Path, voice: str | None = None,
                   speed: float | None = None, lang: str = "en-us") -> float:
    """Write one narration string as 24 kHz mono WAV. Returns its duration."""
    import numpy as np

    samples, rate = synthesize_samples(text, voice=voice, speed=speed, lang=lang)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(out_path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(pcm.tobytes())
    return len(samples) / rate


def synthesize_mp3(text: str, out_path: str | Path, voice: str | None = None,
                   speed: float | None = None, lang: str = "en-us") -> float:
    """Narrate to MP3 (the format the rest of the pipeline expects). Returns duration."""
    out_path = Path(out_path)
    wav_path = out_path.with_suffix(".wav")
    duration = synthesize_wav(text, wav_path, voice=voice, speed=speed, lang=lang)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path),
             "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", "-ac", "1", str(out_path)],
            check=True,
        )
    finally:
        wav_path.unlink(missing_ok=True)
    return duration


if __name__ == "__main__":
    import sys

    text = " ".join(sys.argv[1:]) or "Twenty push-ups a day. Here is what happens in thirty days."
    target = Path("output/kokoro_sample.mp3")
    started = time.time()
    seconds = synthesize_mp3(text, target)
    print(f"{target}: {seconds:.2f}s audio, voice {DEFAULT_VOICE}, {time.time() - started:.2f}s wall")
