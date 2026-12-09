"""Pre-upload quality gate for generated Shorts scripts and clip relevance."""
import json
import os
import re
import sys

from relevance import relevance


def words(s):
    return set(re.findall(r"[a-z]{3,}", str(s).lower()))


def script_problems(script: dict) -> list[str]:
    """The script-level rules a video must pass before it can be uploaded.

    Kept in one place so staging runs the same checks as the publish gate: a
    script that cannot publish must never reach the owner for clearance. On
    2026-12-09 a cleared episode failed here at 19:17 and the slot went empty,
    because staging and publishing disagreed about the limits.
    """
    scenes = script.get("scenes", []) or []
    errors = []
    if not 4 <= len(scenes) <= 5:
        errors.append(f"Short must have 4-5 scenes, found {len(scenes)}")
    total = sum(len(str(s.get("narration", "")).split()) for s in scenes)
    if not 45 <= total <= 65:
        errors.append(f"Narration word count {total} outside 45-65")
    if scenes:
        hook = len(str(scenes[0].get("narration", "")).split())
        # The generator allows up to 11 words, and a hook that overturns an
        # assumption needs the extra clause: the gate must not reject what the
        # generator accepts.
        if not 4 <= hook <= 12:
            errors.append(f"Hook has {hook} words; expected 4-12")
    if len(str(script.get("title", ""))) > 60:
        errors.append("Title exceeds 60 characters")
    return errors


def main():
    script_path = "output/script.json"
    clip_path = "output/clips_info.json"
    if not os.path.exists(script_path):
        raise SystemExit("Missing output/script.json")
    with open(script_path, encoding="utf-8") as f:
        script = json.load(f)

    scenes = script.get("scenes", [])
    errors = script_problems(script)
    warnings = []

    if not os.path.exists(clip_path):
        errors.append("Clip metadata is missing; refusing to pass the quality gate before footage verification.")
    else:
        with open(clip_path, encoding="utf-8") as f:
            clips = json.load(f)
        if len(clips) != len(scenes):
            errors.append(f"Clip scenes {len(clips)} != script scenes {len(scenes)}")
        for i, (scene, info) in enumerate(zip(scenes, clips), 1):
            # hook_frame is drawn in the repo, like the stickman visuals, so there
            # is no stock footage to check for relevance.
            if info.get("source") in {"i2v", "anatomy", "card", "stickman", "hook_frame"}:
                if not os.path.isfile(info.get("file", "")):
                    errors.append(f"Scene {i}: {info.get('source')} video file is missing")
                else:
                    print(f"Scene {i}: {info.get('source')} visual; stock relevance check not applicable")
                continue
            narration = str(scene.get("narration", ""))
            parts = info.get("clips", [])
            if not parts:
                errors.append(f"Scene {i}: no clip metadata")
                continue
            weak = []
            for part in parts:
                hit = {"tags": part.get("tags", ""), "pageURL": part.get("page", "")}
                score = relevance(hit, part.get("keyword", ""), narration)
                if score < 2:
                    weak.append(str(part.get("pixabay_id")))
            if weak:
                errors.append(
                    f"Scene {i}: {len(weak)}/{len(parts)} footage cuts lack a specific scene match "
                    f"(IDs {', '.join(weak[:4])}); blocking upload"
                )

    total = sum(len(str(scene.get("narration", "")).split()) for scene in scenes)
    print(f"Quality gate: {len(scenes)} scenes, {total} spoken words")
    for warning in warnings:
        print("WARN:", warning)
    for error in errors:
        print("FAIL:", error)
    if errors:
        sys.exit(1)
    print("PASS: structural quality checks clear")


if __name__ == "__main__":
    main()
