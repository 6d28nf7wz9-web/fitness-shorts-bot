"""Rebuild the assembled Short in the merged look (stickman body + HyperFrames type).

Runs after assemble.py and replaces output/final.mp4 only when the whole rebuild
succeeds. Any failure leaves the assembled video untouched, so a broken render
can never kill the scheduled publish.

    python merged_look.py            # rebuild and replace output/final.mp4
    MERGED_LOOK=0 python ...         # skip entirely
"""
from __future__ import annotations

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


def hyperframes_candidates() -> list[str]:
    """Every HyperFrames CLI this run can use, best first.

    The workflow already installs one globally; using it avoids a second
    network install that can fail mid-run. A pinned copy is installed only when
    no global CLI exists, and a failed install is not fatal.
    """
    found = []
    global_bin = shutil.which("hyperframes")
    if global_bin:
        found.append(global_bin)
    local = WORK / "hf" / "node_modules" / ".bin" / "hyperframes"
    if local.exists():
        found.append(str(local))
    else:
        for attempt in (1, 2):
            try:
                (WORK / "hf").mkdir(parents=True, exist_ok=True)
                run(["npm", "install", "--no-save", "--prefix", str(WORK / "hf"),
                     f"hyperframes@{HF_VERSION}"], cwd=str(WORK / "hf"))
                if local.exists():
                    found.append(str(local))
                break
            except Exception:
                print(f"MERGED_LOOK: npm install attempt {attempt} failed")
        else:
            print("MERGED_LOOK: no pinned HyperFrames CLI available")
    return found


def build() -> bool:
    script = json.loads((ROOT / "output" / "script.json").read_text(encoding="utf-8"))
    audio = json.loads((ROOT / "output" / "audio_info.json").read_text(encoding="utf-8"))
    scenes = script.get("scenes", [])
    if not scenes or len(scenes) != len(audio):
        print(f"MERGED_LOOK: skipped - {len(scenes)} scenes vs {len(audio)} audio files")
        return False

    words = words_from_ass(ROOT / "output" / "captions.ass")
    if len(words) < 20:
        print(f"MERGED_LOOK: skipped - only {len(words)} timed words in captions.ass")
        return False

    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "assets").mkdir(exist_ok=True)
    shutil.copyfile(HERE / "hyperframes.json", WORK / "hyperframes.json")
    (WORK / "words.json").write_text(json.dumps(words), encoding="utf-8")

    presenter = os.getenv("PRESENTER_LOOK", "0").lower() in ("1", "true", "yes", "on")
    compose = "compose_presenter.py" if presenter else "compose_short.py"
    run([sys.executable, str(HERE / compose),
         "--words", str(WORK / "words.json"),
         "--script", str(ROOT / "output" / "script.json"),
         "--audio-info", str(ROOT / "output" / "audio_info.json"),
         "--out-dir", str(WORK), "--here", str(HERE)],
        env=dict(os.environ, PYTHONPATH=str(ROOT)))

    total = round(sum(float(item["seconds"]) for item in audio), 2)
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    if presenter:
        run([sys.executable, str(HERE / "presenter.py"),
             "--out", str(WORK / "assets" / "presenter.mp4"),
             "--width", "500", "--height", "850",
             "--plan", str(WORK / "assets" / "presenter_plan.json")], env=env)
    else:
        run([sys.executable, str(HERE / "body.py"),
             "--out", str(WORK / "assets" / "body_short.mp4"),
             "--width", "900", "--height", "620", "--seconds", str(total),
             "--plan", str(WORK / "assets" / "body_plan.json")], env=env)

    silent = WORK / "silent.mp4"
    rendered = False
    for binary in hyperframes_candidates():
        try:
            print(f"MERGED_LOOK: rendering with {binary}")
            run([binary, "render", str(WORK), "-c", "index.html", "-o", str(silent), "-q", "looks"],
                cwd=str(WORK))
        except Exception:
            print(f"MERGED_LOOK: render failed with {binary}")
            continue
        if silent.exists() and silent.stat().st_size >= 200_000:
            rendered = True
            break
    if not rendered:
        print("MERGED_LOOK: skipped - HyperFrames produced no usable video")
        return False

    # keep the narration + music track assemble.py already mixed
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(FINAL),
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


def main() -> int:
    if os.getenv("MERGED_LOOK", "1").lower() in ("0", "false", "no", "off"):
        print("MERGED_LOOK: disabled by env")
        return 0
    if not FINAL.exists():
        print("MERGED_LOOK: skipped - output/final.mp4 missing")
        return 0
    try:
        build()
    except Exception:
        # the assembled video stays in place; the scheduled publish still happens
        print("MERGED_LOOK: failed, keeping the assembled video")
        traceback.print_exc()
    return 0


if __name__ == "__main__":
    sys.exit(main())
