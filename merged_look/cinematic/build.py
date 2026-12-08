"""Build the cinematic look end to end, or fail so the caller can fall back.

    python merged_look/cinematic/build.py     # standalone, needs output/ prepared

The caller (merged_look.py) keeps the current look for the day if anything here
raises: a broken render must never cost the slot.

No network: the plates are cut from the approved frame (set.py) and the opening
hook pair is drawn locally (hook_frame.py). The one thing the look needs from
the rest of the run is the audio and the end card, which come from the video
assemble.py already built, so the call to action survives the rebuild.
"""
from __future__ import annotations

import json
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

import compose  # noqa: E402
import motion  # noqa: E402
import set as scene_set  # noqa: E402


# Owner's note, 2026-12-08: the opening beat gets one more second of room, so
# the hook has time to land before the narration starts.
HOOK_HOLD = 1.0


def _run(cmd, **kwargs):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def _probe(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(video)],
        capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def _hook_pair(script: dict, out_path: Path):
    """Draw the opening contrast locally, or None when the script has no pair."""
    scenes = script.get("scenes") or []
    contrast = (scenes[0].get("hook_contrast") if scenes else None) or []
    if len(contrast) != 2 or not all(str(item).strip() for item in contrast):
        print("CINEMATIC: no hook_contrast on the opening beat, skipping the split")
        return None
    from hook_frame import render_hook_png

    render_hook_png(str(contrast[0]), str(contrast[1]), str(out_path))
    print(f"CINEMATIC: hook pair '{contrast[0]}' beside '{contrast[1]}'", flush=True)
    return out_path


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
        if len(words) < 20:
            print(f"CINEMATIC: skipped - only {len(words)} timed words")
            return False

        work = work / "cinematic"
        work.mkdir(parents=True, exist_ok=True)

        narration = round(sum(float(item["seconds"]) for item in audio), 2)
        target = _probe(final)
        if target <= 0:
            print("CINEMATIC: skipped - the assembled video has no readable duration")
            return False

        hook = _hook_pair(script, work / "hook.png")
        plates = scene_set.build_all(len(scenes), work / "scenes", hook)
        compose.build_composition(script, audio, words, plates, work)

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

        # assemble.py already appended the end card to `final`. The rebuild
        # replaces the picture only, so put the same card back on the end.
        end_card = root / "output" / "endcard.mp4"
        silent_full = silent
        if end_card.exists() and abs((narration + _probe(end_card)) - target) < 0.35:
            silent_full = work / "silent_full.mp4"
            _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(end_card),
                  "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                  "-pix_fmt", "yuv420p", "-r", "30", str(silent_full)])
        else:
            print(f"CINEMATIC: no end card found for {target:.2f}s (narration {narration:.2f}s)")

        held = silent_full
        if HOOK_HOLD > 0:
            held = work / "silent_hold.mp4"

        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent_full), "-vf",
              f"tpad=start_duration={HOOK_HOLD}:start_mode=clone",
              "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
              "-pix_fmt", "yuv420p", "-r", "30", str(held)])
        if not held.exists() or held.stat().st_size < 200_000:
            print("CINEMATIC: skipped - could not hold the opening beat")
            return False
        print(f"CINEMATIC: opening beat held {HOOK_HOLD:.2f}s longer", flush=True)

        # The voice is delayed by the same second, with real silence in the
        # samples rather than a container offset, so every player keeps the
        # words on the picture they belong to and only the opening beat gets
        # longer.
        expected = target + HOOK_HOLD
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(held),
              "-i", str(final),
              "-map", "0:v:0", "-map", "1:a:0",
              "-af", f"adelay={int(HOOK_HOLD * 1000)}:all=1",
              "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k",
              "-movflags", "+faststart", "-t", str(expected), str(temp)])

        if not temp.exists() or temp.stat().st_size < 300_000:
            print("CINEMATIC: skipped - the mux produced no usable video")
            return False

        duration = _probe(temp)
        if abs(duration - expected) > 1.5:
            print(f"CINEMATIC: skipped - duration {duration:.2f}s vs expected {expected:.2f}s")
            return False

        temp.replace(final)
        print(f"CINEMATIC: applied - {final} ({duration:.2f}s, {final.stat().st_size / 1e6:.1f} MB)")
        return True
    except Exception:
        print("CINEMATIC: failed, the caller keeps the current look")
        traceback.print_exc()
        return False


if __name__ == "__main__":
    work = ROOT / "output" / "merged"
    work.mkdir(parents=True, exist_ok=True)
    final = ROOT / "output" / "final.mp4"
    temp = ROOT / "output" / "final_cinematic.mp4"
    from merged_look import hyperframes_bin  # type: ignore

    ok = build(ROOT, work, final, temp, hyperframes_bin())
    sys.exit(0 if ok else 1)
