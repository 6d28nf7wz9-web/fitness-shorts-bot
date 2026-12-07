"""Build the cinematic look end to end, or fail so the caller can fall back.

    python merged_look/cinematic/build.py     # standalone, needs output/ prepared

The caller (merged_look.py) keeps the current look for the day if anything here
raises: a generation failure or a drifting scene must never cost the slot.
"""
from __future__ import annotations

import json
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402
import generate  # noqa: E402
import motion  # noqa: E402


def _run(cmd, **kwargs):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def build(root: Path, work: Path, final: Path, temp: Path, hf_bin: str) -> bool:
    """Replace `final` with the cinematic cut. Returns False instead of raising.

    `work` is the shared merged-look work dir: words.json lives there, and the
    cinematic render gets its own subdirectory beside it.
    """
    try:
        script = json.loads((root / "output" / "script.json").read_text(encoding="utf-8"))
        audio = json.loads((root / "output" / "audio_info.json").read_text(encoding="utf-8"))
        scenes = script.get("scenes", [])
        if not scenes or len(scenes) != len(audio):
            print(f"CINEMATIC: skipped - {len(scenes)} scenes vs {len(audio)} audio files")
            return False

        words = json.loads((work / "words.json").read_text(encoding="utf-8"))
        work = work / "cinematic"
        if len(words) < 20:
            print(f"CINEMATIC: skipped - only {len(words)} timed words")
            return False

        total = round(sum(float(item["seconds"]) for item in audio), 2)
        images = generate.generate_all(scenes, work / "scenes")
        compose.build_composition(script, audio, words, images, work)

        silent = work / "silent.mp4"
        _run([hf_bin, "render", str(work), "-c", "index.html", "-o", str(silent), "-q", "looks"],
             cwd=str(work))
        if not silent.exists() or silent.stat().st_size < 200_000:
            print("CINEMATIC: skipped - the renderer produced no usable video")
            return False

        # The owner rejected a cut that shook. Refuse to ship another one.
        shake = motion.jitter(silent)
        print(f"CINEMATIC: camera jitter {shake:.3f} px, limit {motion.MAX_JITTER}", flush=True)
        if shake > motion.MAX_JITTER:
            print("CINEMATIC: skipped - the camera move is uneven, not shipping a shaking frame")
            return False

        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(final),
              "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k",
              "-movflags", "+faststart", "-t", str(total), str(temp)])

        if not temp.exists() or temp.stat().st_size < 300_000:
            print("CINEMATIC: skipped - the mux produced no usable video")
            return False

        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "default=nw=1:nk=1", str(temp)],
                               capture_output=True, text=True)
        try:
            duration = float(probe.stdout.strip())
        except ValueError:
            duration = 0.0
        if abs(duration - total) > 1.5:
            print(f"CINEMATIC: skipped - duration {duration:.2f}s vs expected {total:.2f}s")
            return False

        temp.replace(final)
        print(f"CINEMATIC: applied - {final} ({duration:.2f}s, {final.stat().st_size / 1e6:.1f} MB)")
        return True
    except Exception:
        print("CINEMATIC: failed, the caller keeps the current look")
        traceback.print_exc()
        return False


if __name__ == "__main__":
    root = HERE.parent.parent
    work = root / "output" / "cinematic"
    work.mkdir(parents=True, exist_ok=True)
    final = root / "output" / "final.mp4"
    temp = root / "output" / "final_cinematic.mp4"
    from merged_look import hyperframes_bin  # type: ignore

    ok = build(root, work, final, temp, hyperframes_bin())
    sys.exit(0 if ok else 1)
