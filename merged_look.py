"""Rebuild the assembled Short in the merged look (stickman body + HyperFrames type).

Runs after assemble.py and replaces output/final.mp4 only when the whole rebuild
succeeds. Any failure leaves the assembled video untouched, so a broken render
can never kill the scheduled publish.

    python merged_look.py            # rebuild and replace output/final.mp4
    MERGED_LOOK=0 python ...         # skip entirely
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HERE = ROOT / "merged_look"
WORK = ROOT / "output" / "merged"
FINAL = ROOT / "output" / "final.mp4"
TEMP = ROOT / "output" / "final_merged.mp4"
HF_VERSION = "0.10.15"
# Stable string: another agent watches the run log for this line.
CINEMATIC_FALLBACK_MARKER = "CINEMATIC: fell back to the current look for this video"
STATUS = ROOT / "output" / "look_status.json"
LOOK_STATE = {"cinematic_applied": False, "showman_applied": False}


def write_status(requested: str, applied: str | None, fallback: bool) -> None:
    """Record which look this video actually got, for upload.py to read.

    A cinematic slot that falls back must not be published as if it were the
    test: the 2026-12-07 videos were paper renders of cinematic scripts and
    they held 13-20% of viewers against 42% the day before.
    """
    try:
        STATUS.parent.mkdir(parents=True, exist_ok=True)
        STATUS.write_text(
            json.dumps({"requested": requested, "applied": applied, "fallback": fallback}),
            encoding="utf-8",
        )
    except OSError as error:
        print(f"LOOK STATUS: could not write {STATUS}: {error}")


def ass_seconds(value: str) -> float:
    h, m, s = value.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def words_from_ass(path: Path):
    """Word timings out of the karaoke tags assemble.py writes."""
    words = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue
        t = ass_seconds(parts[1])
        for match in re.finditer(r"\{[^}]*\\k(\d+)\}([^{]*)", parts[9]):
            cs = int(match.group(1))
            word = match.group(2).strip()
            if word:
                words.append({"w": word, "t": round(t, 3), "d": round(cs / 100.0, 3)})
            t += cs / 100.0
    return words


def run(cmd, **kwargs):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def hyperframes_bin() -> str:
    """A pinned HyperFrames CLI just for this step, so the rest of the run is untouched."""
    local = WORK / "hf"
    binary = local / "node_modules" / ".bin" / "hyperframes"
    if not binary.exists():
        local.mkdir(parents=True, exist_ok=True)
        run(["npm", "install", "--no-save", "--prefix", str(local), f"hyperframes@{HF_VERSION}"],
            cwd=str(local))
    return str(binary)


def mux_with_audio(video: Path, total: float) -> bool:
    """Put the narration and music assemble.py already mixed back over a silent look."""
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(FINAL),
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", "-t", str(total), str(TEMP)])

    if not TEMP.exists() or TEMP.stat().st_size < 300_000:
        print("MERGED_LOOK: skipped - mux produced no usable video")
        return False

    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(TEMP)],
                           capture_output=True, text=True)
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        duration = 0.0
    if abs(duration - total) > 1.5:
        print(f"MERGED_LOOK: skipped - duration {duration:.2f}s vs expected {total:.2f}s")
        return False

    os.replace(TEMP, FINAL)
    print(f"MERGED_LOOK: applied - {FINAL} ({duration:.2f}s, {FINAL.stat().st_size / 1e6:.1f} MB)")
    return True


def build_showman(audio) -> bool:
    """The showman base look: the approved mascot, drawn locally, no model call."""
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("showman_build", ROOT / "showman_look.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    video = ROOT / "output" / "showman.mp4"
    module.build(ROOT / "output" / "script.json", ROOT / "output" / "audio_info.json", video)
    if not video.exists() or video.stat().st_size < 300_000:
        print("SHOWMAN: no usable video")
        return False
    total = round(sum(float(item["seconds"]) for item in audio), 2)
    if not mux_with_audio(video, total):
        return False
    LOOK_STATE["showman_applied"] = True
    return True


def build(requested: str = "paper") -> bool:
    script = json.loads((ROOT / "output" / "script.json").read_text(encoding="utf-8"))
    audio = json.loads((ROOT / "output" / "audio_info.json").read_text(encoding="utf-8"))
    scenes = script.get("scenes", [])
    if not scenes or len(scenes) != len(audio):
        print(f"MERGED_LOOK: skipped - {len(scenes)} scenes vs {len(audio)} audio files")
        return False

    if requested == "showman":
        try:
            return build_showman(audio)
        except Exception:
            traceback.print_exc()
            return False

    words = words_from_ass(ROOT / "output" / "captions.ass")
    if len(words) < 20:
        print(f"MERGED_LOOK: skipped - only {len(words)} timed words in captions.ass")
        return False

    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "assets").mkdir(exist_ok=True)
    shutil.copyfile(HERE / "hyperframes.json", WORK / "hyperframes.json")
    (WORK / "words.json").write_text(json.dumps(words), encoding="utf-8")

    if os.getenv("CINEMATIC_LOOK", "0").lower() in ("1", "true", "yes", "on"):
        # The approved cinematic look: generated filmed scenes instead of the
        # flat page. Any failure here falls through to the current look below,
        # so a bad generation can never cost the day's video.
        print("CINEMATIC: enabled, building the cinematic look", flush=True)
        try:
            spec = importlib.util.spec_from_file_location(
                "cinematic_build", HERE / "cinematic" / "build.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            built = module.build(ROOT, WORK, FINAL, TEMP, hyperframes_bin())
        except Exception:
            traceback.print_exc()
            built = False
        if built:
            LOOK_STATE["cinematic_applied"] = True
            return True
        # One stable marker, on every failure path, so a watcher can alert on it.
        print(CINEMATIC_FALLBACK_MARKER, flush=True)

    run([sys.executable, str(HERE / "compose_short.py"),
         "--words", str(WORK / "words.json"),
         "--script", str(ROOT / "output" / "script.json"),
         "--audio-info", str(ROOT / "output" / "audio_info.json"),
         "--out-dir", str(WORK), "--here", str(HERE)])

    total = round(sum(float(item["seconds"]) for item in audio), 2)
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    run([sys.executable, str(HERE / "body.py"),
         "--out", str(WORK / "assets" / "body_short.mp4"),
         "--width", "900", "--height", "620", "--seconds", str(total),
         "--plan", str(WORK / "assets" / "body_plan.json")], env=env)

    silent = WORK / "silent.mp4"
    run([hyperframes_bin(), "render", str(WORK), "-c", "index.html", "-o", str(silent), "-q", "looks"],
        cwd=str(WORK))
    if not silent.exists() or silent.stat().st_size < 200_000:
        print("MERGED_LOOK: skipped - HyperFrames produced no usable video")
        return False

    # keep the narration + music track assemble.py already mixed
    return mux_with_audio(silent, total)


def look_fallback(requested: str, applied_look: str | None) -> bool:
    """A look the slot asked for and did not get must not publish.

    lib_a is the owner's standing look, and a paper render of it is not the video
    he approved. The showman is the base look from 2026-12-10 by the same rule,
    and the cinematic test keeps the rule it already had.
    """
    return bool(requested in ("cinematic", "lib_a", "showman") and applied_look != requested)


def main() -> int:
    cinematic = os.getenv("CINEMATIC_LOOK", "0").lower() in ("1", "true", "yes", "on")
    requested = (os.getenv("LOOK") or "").strip().lower() or ("cinematic" if cinematic else "paper")
    if os.getenv("MERGED_LOOK", "1").lower() in ("0", "false", "no", "off"):
        print("MERGED_LOOK: disabled by env")
        write_status(requested, None, False)
        return 0
    if not FINAL.exists():
        print("MERGED_LOOK: skipped - output/final.mp4 missing")
        write_status(requested, None, False)
        return 0
    applied = False
    try:
        applied = build(requested)
    except Exception:
        # the assembled video stays in place; the scheduled publish still happens
        print("MERGED_LOOK: failed, keeping the assembled video")
        traceback.print_exc()
    cinematic_applied = LOOK_STATE["cinematic_applied"]
    if cinematic_applied:
        applied_look = "cinematic"
    elif LOOK_STATE["showman_applied"]:
        applied_look = "showman"
    elif applied:
        applied_look = "lib_a" if requested == "lib_a" else "paper"
    else:
        applied_look = None
    # A look the slot asked for and did not get must not publish: lib_a is the
    # owner's standing look now, so a paper render of it is not the video he
    # approved. The cinematic test keeps the rule it already had.
    fallback = look_fallback(requested, applied_look)
    write_status(requested, applied_look, fallback)
    if fallback:
        print(f"LOOK STATUS: the {requested} look was requested and did not build; "
              "this video must not publish", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
