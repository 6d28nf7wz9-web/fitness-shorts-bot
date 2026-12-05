"""Render one complete FitFuel Short with the Kokoro narration engine.

Pilot only: fixed script, stickman visuals, no YouTube upload, no state files
touched. Everything else is the real pipeline (voice.py -> stickman clips ->
assemble.py), so what you hear is what the daily run would produce.

    TTS_ENGINE=kokoro python pilot_voice_short.py
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_SOURCE = Path("pilot/script.json")
FINAL = Path("output/final.mp4")


def pick_unique(text, used, default="s6", pinned=None):
    """Best keyword match that this Short has not already shown."""
    from fitfuel_stickman.render import _scenes

    if pinned:
        return pinned

    low = (text or "").lower()
    scored = []
    for scene_id, scene in _scenes().items():
        if scene.get("alt") or not scene.get("keywords"):
            continue
        # Word-boundary match, same rule as clips_fast: plain substring matching
        # reads "rice" inside "triceps" and shows a chicken dinner over a push-up.
        score = sum(1 for k in scene["keywords"] if re.search(r"\b" + re.escape(k), low))
        order = int(scene_id.lstrip("s")) if scene_id.lstrip("s").isdigit() else 99
        scored.append((score, order, scene_id))
    scored.sort(key=lambda row: (-row[0], row[1]))
    for score, _, scene_id in scored:
        if score > 0 and scene_id not in used:
            return scene_id
    for _, _, scene_id in scored:
        if scene_id not in used:
            return scene_id
    return default


def log(stage, started):
    print(f"[{stage}] {time.time() - started:.1f}s", flush=True)


def main():
    if not SCRIPT_SOURCE.is_file():
        raise SystemExit(f"missing {SCRIPT_SOURCE}")

    total_started = time.time()
    script = json.loads(SCRIPT_SOURCE.read_text(encoding="utf-8"))
    Path("output").mkdir(exist_ok=True)
    Path("output/script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Script: {script['title']} ({len(script['scenes'])} scenes)")

    # 1. Narration through voice.py, the same step the daily run uses.
    started = time.time()
    import voice

    audio = asyncio.run(voice.build_audio())
    voice_seconds = time.time() - started
    log("narration", started)

    # 2. One stickman scene per narration line, sized to that line's audio.
    started = time.time()
    from fitfuel_stickman.render import render_clip
    from hyperframes_render import hook_text

    hook = hook_text(script, script["scenes"])

    Path("output/clips").mkdir(parents=True, exist_ok=True)
    used = set()
    for index, item in enumerate(audio, 1):
        narration = script["scenes"][index - 1]["narration"]
        scene_id = pick_unique(narration, used, pinned=script["scenes"][index - 1].get("pilot_stickman"))
        used.add(scene_id)
        target = f"output/clips/scene_{index}.mp4"
        # The legacy visual path skips scene-1 captions because HyperFrames draws
        # the hook; with stickman stills the hook has to be drawn here instead.
        text = hook if index == 1 else ""
        render_clip(scene_id, text, item["seconds"], target)
        print(f"  scene {index}: stickman {scene_id}, {item['seconds']}s -> {target}", flush=True)
    log("visuals", started)

    # 3. Captions, music and the final mux, unchanged from the daily pipeline.
    started = time.time()
    env = dict(os.environ, HYPERFRAMES_RENDER="0")
    subprocess.run([sys.executable, "assemble.py"], check=True, env=env)
    log("assemble", started)

    if not FINAL.is_file() or FINAL.stat().st_size < 100000:
        raise SystemExit("final video missing or too small")

    duration = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(FINAL)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    print(f"Voice: {os.getenv('KOKORO_VOICE', 'am_michael')} "
          f"(engine {os.getenv('TTS_ENGINE', 'edge')}), narration stage {voice_seconds:.1f}s")
    print(f"Done: {FINAL} ({float(duration):.2f}s, {FINAL.stat().st_size / 1e6:.1f} MB)")
    print(f"Total render: {time.time() - total_started:.1f}s")


if __name__ == "__main__":
    main()
