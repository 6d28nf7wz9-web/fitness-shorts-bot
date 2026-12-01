"""Workout-mode Short: one no-equipment exercise, hook in the first frame,
on-screen countdown, music only (no narration).

Free sources only: CC0 Mesh2Motion/MakeHuman for push-ups; Pixabay / Pexels /
local stock_library clips for other exercises; free music in music/ and
ffmpeg drawtext. Writes output/final.mp4 plus output/script.json and
output/clips_info.json so upload.py works unchanged.

Run:  python workout_mode.py            (picks the next unused exercise)
      python workout_mode.py --id squat --clip path.mp4   (local clip, for tests)
"""
import argparse
import json
import os
import random
import re
import subprocess
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
WORK_SECONDS = int(os.getenv("WORKOUT_SECONDS", "20"))   # countdown length
HOOK_SECONDS = 1.6                                       # big hook on screen
OUT = Path("output")
FONT = os.getenv("WORKOUT_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
STATE_FILE = Path("output/workout_used.json")


# ----------------------------------------------------------------- relevance
def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def hit_text(hit):
    slug = str(hit.get("pageURL", "")).rstrip("/").split("/")[-1]
    return _norm(f"{hit.get('tags', '')} {slug}")


def clip_matches_exercise(hit, exercise):
    """Strict gate. The clip's own tags/title must name THIS exercise.

    No category fallback: a generic "gym workout" clip is rejected, because a
    viewer who sees a squat title over a treadmill swipes away.
    """
    text = hit_text(hit)
    squashed = text.replace(" ", "")
    padded = f" {text} "
    for bad in exercise.get("blocked", []):
        if f" {_norm(bad)} " in padded:
            return False
    for alias in exercise["aliases"]:
        a = _norm(alias)
        if f" {a} " in padded or a.replace(" ", "") in squashed:
            return True
    return False


def usable_duration(hit, need):
    d = int(hit.get("duration") or 0)
    return d == 0 or d >= min(need, 8)  # short clips are looped by ffmpeg


# -------------------------------------------------------------------- search
def search_hits(query):
    hits = []
    try:
        from clips import search_pixabay
        hits += search_pixabay(query)
    except Exception as exc:  # keep going with other sources
        print(f"  Pixabay unavailable: {str(exc)[:120]}")
    try:
        from stock_sources import _pexels, _local_mixkit_videvo
        hits += _pexels(query)
        hits += _local_mixkit_videvo(query)
    except Exception as exc:
        print(f"  Pexels/local unavailable: {str(exc)[:120]}")
    return hits


def find_clip(exercise, used_ids=()):
    for query in exercise["queries"]:
        accepted = [h for h in search_hits(query)
                    if clip_matches_exercise(h, exercise)
                    and usable_duration(h, WORK_SECONDS)
                    and str(h.get("id")) not in used_ids]
        print(f"  '{query}': {len(accepted)} clips pass the relevance gate")
        if accepted:
            return max(accepted, key=lambda h: int(h.get("likes") or 0) + int(h.get("downloads") or 0))
    return None


def download(hit, path):
    from clips import pick_file, download as dl
    picked = pick_file(hit)
    if not picked:
        raise RuntimeError("no downloadable file")
    url = picked[0]
    if os.path.isfile(url):  # local library clip
        Path(path).write_bytes(Path(url).read_bytes())
    else:
        dl(url, path)


# -------------------------------------------------------------------- render
def esc(text):
    return (str(text).replace("\\", "\\\\").replace(":", "\\:")
            .replace("'", "’").replace("%", "\\%"))


def fit_size(text, max_size, width=960):
    """Largest font size (<= max_size) that keeps text inside the safe width."""
    return int(min(max_size, width / (0.68 * max(1, len(text)))))


def build_filter(name, result, seconds=WORK_SECONDS, hook=HOOK_SECONDS):
    total = hook + seconds
    f = esc(FONT)
    cd = f"%{{eif\\:max(0\\,ceil({total}-t))\\:d}}"  # whole-second countdown
    parts = [
        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1",
        "eq=brightness=-0.12:saturation=1.1",
        # top and bottom scrims keep the text readable on any footage
        f"drawbox=x=0:y=0:w={W}:h=420:color=black@0.55:t=fill",
        f"drawbox=x=0:y=1380:w={W}:h=540:color=black@0.55:t=fill",
        # first frame: exercise name + result hook, big and centred
        f"drawtext=fontfile='{f}':text='{esc(name)}':fontsize={fit_size(name, 120)}:fontcolor=white:"
        f"borderw=6:bordercolor=black:x=(w-text_w)/2:y=720:enable='lt(t,{hook})'",
        f"drawtext=fontfile='{f}':text='{esc(result)}':fontsize={fit_size(result, 64)}:fontcolor=#FFD400:"
        f"borderw=4:bordercolor=black:x=(w-text_w)/2:y=880:enable='lt(t,{hook})'",
        # afterwards: name pinned at the top
        f"drawtext=fontfile='{f}':text='{esc(name)}':fontsize=84:fontcolor=white:"
        f"borderw=5:bordercolor=black:x=(w-text_w)/2:y=150:enable='gte(t,{hook})'",
        f"drawtext=fontfile='{f}':text='{esc('DO IT WITH ME')}':fontsize=48:fontcolor=#FFD400:"
        f"borderw=3:bordercolor=black:x=(w-text_w)/2:y=290:enable='gte(t,{hook})'",
        # countdown (big, bottom) + progress bar
        f"drawtext=fontfile='{f}':text='{cd}':fontsize=260:fontcolor=white:"
        f"borderw=8:bordercolor=black:x=(w-text_w)/2:y=1470:enable='gte(t,{hook})'",
        f"drawbox=x=0:y=1850:w='{W}*min(1,t/{total})':h=24:color=#FFD400:t=fill",
    ]
    return ",".join(parts)


def pick_music():
    tracks = sorted(Path("music").glob("*.mp3"))
    return random.choice(tracks) if tracks else None


def render(clip_path, exercise, out_path):
    total = HOOK_SECONDS + WORK_SECONDS
    vf = build_filter(exercise["name"], exercise["result"])
    music = pick_music()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(clip_path)]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
    cmd += ["-t", f"{total:.2f}", "-vf", vf]
    if music:
        cmd += ["-af", f"volume=0.8,afade=t=in:d=0.3,afade=t=out:st={total-1:.2f}:d=1",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k"]
    else:
        cmd += ["-an"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    if not Path(out_path).is_file() or Path(out_path).stat().st_size < 10000:
        raise RuntimeError("render produced an invalid file")
    return music


# ------------------------------------------------------------------- bundling
def load_exercises():
    return json.loads(Path("exercises.json").read_text(encoding="utf-8"))


def load_used():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def write_metadata(exercise, hit, music):
    name = exercise["name"].title()
    tags = exercise["hashtags"] + ["shorts", "workout", "fitness"]
    script = {
        "topic": f"workout:{exercise['id']}",
        "series": "Workout Mode",
        "title": f"{name} Challenge: {WORK_SECONDS} Seconds #shorts",
        "description": (f"{exercise['result']}. Do {name.lower()} with me for {WORK_SECONDS} seconds. "
                        "No equipment needed.\n\n" + " ".join("#" + t for t in tags)),
        "hashtags": tags,
        "scenes": [{"narration": f"{exercise['name']} - {exercise['result']}"}],
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    info = [{"scene": 1, "clips": [{
        "pixabay_id": str(hit.get("id", "")), "page": hit.get("pageURL", ""),
        "author": hit.get("user", ""), "tags": hit.get("tags", "")}],
        "music": music.name if music else ""}]
    (OUT / "clips_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    ap.add_argument("--clip", help="local clip (skips stock search; testing only)")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    exercises = load_exercises()
    used = load_used()
    order = (
        [e for e in exercises if e["id"] == args.id]
        if args.id
        else sorted(exercises, key=lambda e: used.count(e["id"]))
    )
    for ex in order:
        print(f"Exercise: {ex['name']}")
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw.mp4"
            if args.clip:
                raw, hit = Path(args.clip), {"id": "local", "tags": ex["aliases"][0]}
            elif ex["id"] == "pushup":
                # Push-ups use a CC0 muscular MakeHuman body + Mesh2Motion motion render.
                # Keep the existing FFmpeg hook, countdown, typography and music
                # overlay unchanged; only replace the background footage source.
                raw = Path(tmp) / "pushup_3d.mp4"
                subprocess.run([
                    "blender", "-b", "-noaudio", "--python-exit-code", "1", "-P", "render.py",
                    "--", "--input", "output/pushup_asset/push_up.glb",
                    "--output", str(raw),
                    "--duration", f"{HOOK_SECONDS + WORK_SECONDS:.2f}",
                ], check=True)
                hit = {
                    "id": "mesh2motion-cc0-pushup",
                    "pageURL": "https://github.com/Mesh2Motion/mesh2motion-assets",
                    "user": "Mesh2Motion",
                    "tags": "CC0 humanoid push-up animation",
                }
            else:
                hit = find_clip(ex)
                if not hit:
                    print("  no clip passed the relevance gate, trying next exercise")
                    continue
                download(hit, str(raw))
            music = render(raw, ex, OUT / "final.mp4")
        write_metadata(ex, hit, music)
        if not args.clip:
            STATE_FILE.write_text(json.dumps(used + [ex["id"]]), encoding="utf-8")
        print("Done: output/final.mp4")
        return
    raise SystemExit("No exercise had a relevant clip; nothing rendered (no off-topic fallback).")


if __name__ == "__main__":
    main()
