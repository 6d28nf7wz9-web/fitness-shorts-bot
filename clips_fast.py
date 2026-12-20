import json
import os
import subprocess
import time

from card import make_card_clip
from relevance import is_literal_scene
import stock_sources
import re
from fitfuel_stickman import render_clip as stickman_clip
from hook_frame import render_hook_clip as hook_clip
from fitfuel_stickman.render import _scenes as _stickman_scenes
from wan_stock_assist import try_animate_stock

from clips import (
    CLIPS_DIR,
    RAW_DIR,
    choose_clip,
    download,
    pick_file,
    process,
    search,
)

PART_SECONDS = float(os.getenv("PART_SECONDS", "2.6"))
MAX_PARTS = 4
MIN_PARTS = 1


def _ordered_keywords(scene):
    """Return scene search keywords in their original priority order."""
    raw = str(scene.get("keyword", "")).strip()

    keywords = [
        item.strip()
        for item in raw.split("|")
        if item.strip()
    ]

    if not keywords:
        raise RuntimeError(
            "Scene is missing authored stock keywords. Refusing to use generic "
            "'gym workout'/'healthy food' footage because it can be unrelated "
            "to the narration. Regenerate or repair output/script.json."
        )

    return keywords


def _concat_parts(part_files, output_file, scene_index):
    """Concatenate video segments into one scene video."""
    if not part_files:
        raise RuntimeError(
            f"Scene {scene_index} has no video parts to concatenate."
        )

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    list_file = os.path.join(
        CLIPS_DIR,
        f"concat_scene_{scene_index}.txt"
    )

    try:
        with open(list_file, "w", encoding="utf-8") as f:
            for path in part_files:
                absolute_path = os.path.abspath(path)
                escaped_path = absolute_path.replace("'", "'\\''")
                f.write(f"file '{escaped_path}'\n")

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", list_file,
                "-c", "copy",
                output_file,
            ],
            check=True,
        )

    finally:
        if os.path.exists(list_file):
            os.remove(list_file)


HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fitfuel_stickman", "history.json")
HISTORY_KEEP = 4


def _history():
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return [list(v) for v in data.get("videos", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def _save_history(used):
    if not used:
        return  # the offline regression fixture and all-footage videos must not push real entries out
    videos = [v for v in _history() if v] + [list(dict.fromkeys(used))]
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump({"videos": videos[-HISTORY_KEEP:]}, f)


def _pick_stickman(text, used, recent=()):
    """Best keyword match among stickman scenes. Scenes used by the last two videos are
    avoided unless nothing else is left; repeats within one video come last."""
    low = text.lower()
    scenes = {k: v for k, v in _stickman_scenes().items() if not v.get("alt") and v.get("keywords")}

    def score(sid):
        return sum(1 for k in scenes[sid]["keywords"] if re.search(r"\b" + re.escape(k), low))

    # Tie-break by a hash of text so two videos with the same topic still differ in art.
    ranked = sorted(
        scenes,
        key=lambda sid: (sid not in used, sid not in recent, score(sid), hash((sid, low)) % 997),
        reverse=True,
    )
    fresh = [sid for sid in ranked if sid not in used]
    if fresh:
        return fresh[0]
    return min(ranked, key=lambda sid: used.index(sid))


def main():
    with open("output/script.json", encoding="utf-8") as f:
        script = json.load(f)

    with open("output/audio_info.json", encoding="utf-8") as f:
        audio = json.load(f)

    scenes = script.get("scenes", [])

    if not scenes:
        raise RuntimeError(
            "No scenes found in output/script.json"
        )

    if not isinstance(audio, list):
        raise RuntimeError(
            "output/audio_info.json must contain a list"
        )

    if len(audio) != len(scenes):
        raise RuntimeError(
            f"Audio entries ({len(audio)}) do not match "
            f"script scenes ({len(scenes)}). "
            "Run voice.py again."
        )

    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(CLIPS_DIR, exist_ok=True)
    os.makedirs("output", exist_ok=True)

    used_ids = set()
    used_sticks = []
    recent = {sid for video in _history()[-2:] for sid in video}
    info = []
    try:
        with open("output/anatomy_info.json", encoding="utf-8") as f:
            anatomy_info = {int(x["scene"]): x for x in json.load(f)}
    except (OSError, ValueError, TypeError, KeyError):
        anatomy_info = {}

    for scene_index, scene in enumerate(scenes, 1):
        seconds = float(
            audio[scene_index - 1].get("seconds", 0)
        )

        if seconds <= 0:
            raise RuntimeError(
                f"Scene {scene_index} has invalid audio duration: "
                f"{seconds}"
            )

        narration = str(
            scene.get("narration", "")
        ).strip()

        keywords = _ordered_keywords(scene)
        output_file = os.path.join(
            CLIPS_DIR,
            f"scene_{scene_index}.mp4"
        )
        if scene_index in anatomy_info and os.path.isfile(anatomy_info[scene_index].get("file", "")):
            info.append(anatomy_info[scene_index])
            print(f"  scene {scene_index}: using pre-rendered anatomy loop")
            continue

        print(
            f"\nScene {scene_index} "
            f"({seconds:.2f}s)"
        )
        print(f"  narration: {narration}")

        parts = max(
            MIN_PARTS,
            min(
                MAX_PARTS,
                round(seconds / PART_SECONDS)
            )
        )

        each = seconds / parts
        print(f"  stock fallback: {parts} cuts")
        print(
            f"  search priority: {', '.join(keywords)}"
        )

        part_files = []
        scene_clips = []
        card_reason = None

        # The approved hook rule: the opening contrast is drawn side by side from
        # this video's own two phrases, never filmed. If the frame cannot be
        # built, the scene falls through to the normal visual rather than fail.
        contrast = [
            str(item).strip()
            for item in (scene.get("hook_contrast") or [])
            if str(item).strip()
        ]

        # The drawn hook card belongs to the drawn looks. In the footage format
        # (owner's instruction, 2026-12-15) the opening has to be real footage of
        # people training, so the card is skipped and scene 1 goes to stock.
        if scene_index == 1 and len(contrast) == 2 and (os.getenv("LOOK") or "").strip().lower() != "footage":
            try:
                hook_clip(contrast[0], contrast[1], seconds, output_file)
                print(
                    f"  hook frame: '{contrast[0]}' beside '{contrast[1]}' "
                    f"for scene {scene_index}"
                )
                info.append({
                    "scene": scene_index,
                    "source": "hook_frame",
                    "stickman_scene": "hook",
                    "narration": narration,
                    "keywords": keywords,
                    "file": output_file,
                    "seconds": seconds,
                    "card_reason": "hook contrast",
                    "clips": [],
                    "pixabay_ids": [],
                })
                continue
            except Exception as exc:  # noqa: BLE001
                print(
                    f"  hook frame failed ({str(exc)[:120]}); "
                    f"using the normal visual for scene {scene_index}"
                )

        try:
            # In the footage format a scene always tries stock first: the hook
            # line is a question by design, so the literal-subject test would send
            # the opening to a drawn card every time. The footage relevance gate in
            # quality_check still refuses a clip that does not match the line.
            if (os.getenv("LOOK") or "").strip().lower() != "footage" and not is_literal_scene(keywords, narration):
                raise RuntimeError("abstract or unclear subject: stickman by default")
            stock_sources.begin_scene()

            for part_index in range(parts):
                keyword = "|".join(keywords)

                fallback_used = False
                try:
                    query, hit, url, portrait = choose_clip(
                        keyword,
                        each,
                        used_ids,
                        context=narration,
                    )
                except RuntimeError:
                    # The first search of a run can come back empty when the stock
                    # APIs throttle the opening queries, which is what sent the hook
                    # of the first footage episode to a drawn card while the later
                    # scenes found footage seconds later. One short retry, footage
                    # format only, before falling back.
                    if (os.getenv("LOOK") or "").strip().lower() != "footage":
                        raise
                    print("  stock search empty; retrying once after 4s")
                    time.sleep(4)
                    try:
                        query, hit, url, portrait = choose_clip(
                            keyword,
                            each,
                            used_ids,
                            context=narration,
                        )
                    except RuntimeError:
                        # Still nothing that scores against this line. In the
                        # footage format a real clip of the right subject beats a
                        # drawing of it, so take the top hit for the scene's own
                        # first keyword without the relevance score.
                        print("  no scored match; using the top hit for the first keyword")
                        query = keywords[0] if keywords else "gym workout"
                        hit = url = portrait = None
                        for candidate in search(query):
                            # Never fall back onto a clip this Short already uses.
                            if candidate.get("id") in used_ids:
                                continue
                            file_info = pick_file(candidate)
                            if not file_info:
                                continue
                            hit = candidate
                            url, width, height = file_info
                            portrait = height > width
                            break
                        if hit is None:
                            raise
                        fallback_used = True
                        print(f"  fallback footage: {query}")

                clip_id = hit.get("id")

                raw_file = os.path.join(
                    RAW_DIR,
                    f"s{scene_index}_{part_index}.mp4"
                )

                part_file = os.path.join(
                    CLIPS_DIR,
                    f"s{scene_index}_{part_index}.mp4"
                )

                try:
                    download(url, raw_file)

                    if str(clip_id or "").startswith("coverr:"):
                        from stock_sources import track_coverr_download
                        track_coverr_download(str(clip_id).split(":", 1)[1])

                    # Wan may enhance one selected stock segment, using a frame
                    # from that exact Coverr/Pixabay result as its visual reference.
                    # If disabled or unsuccessful, the original stock segment is used.
                    wan_file = try_animate_stock(raw_file, scene, each, part_file)
                    if wan_file:
                        try:
                            process(wan_file, part_file, each, portrait)
                        finally:
                            if os.path.exists(wan_file):
                                os.remove(wan_file)
                        clip_source = "stock+wan"
                    else:
                        process(raw_file, part_file, each, portrait)
                        clip_source = "stock"

                    if clip_id is not None:
                        used_ids.add(clip_id)

                finally:
                    if os.path.exists(raw_file):
                        os.remove(raw_file)

                part_files.append(part_file)

                scene_clips.append({
                    "source": clip_source,
                    "fallback": fallback_used,
                    "query": query,
                    "keyword": keyword,
                    "pixabay_id": clip_id,
                    "page": hit.get("pageURL"),
                    "author": hit.get("user"),
                    "tags": hit.get("tags"),
                    "orientation": (
                        "vertical"
                        if portrait
                        else "wide_blur_fit"
                    ),
                    "seconds": round(each, 2),
                })

                kind = (
                    "vertical"
                    if portrait
                    else "wide (blur-fit)"
                )

                print(
                    f"  cut {part_index + 1}: "
                    f"'{query}' -> {kind}, id {clip_id}"
                )

                print(
                    f"    tags: "
                    f"{str(hit.get('tags', ''))[:120]}"
                )
        except RuntimeError as exc:
            card_reason = str(exc).splitlines()[0][:200]

        if card_reason:
            # No stock clip clearly supports this line: the stickman is the default visual.
            # Branded card only if the stickman render itself fails.
            for stale in part_files:
                if os.path.exists(stale):
                    os.remove(stale)
            sid = _pick_stickman(f"{narration} {' '.join(keywords)}", used_sticks, recent)
            try:
                stickman_clip(sid, "", seconds, output_file, top_clear=0.36 if scene_index == 1 else 0.0)
                used_sticks.append(sid)
                source_kind, detail = "stickman", sid
                print(f"  no clearly matching footage ({card_reason}); stickman scene {sid} for scene {scene_index}")
            except Exception as exc:  # noqa: BLE001
                make_card_clip(output_file, seconds, variant=scene_index)
                source_kind, detail = "card", f"stickman failed: {str(exc)[:120]}"
                print(f"  stickman render failed ({exc}); branded card for scene {scene_index}")
            info.append({
                "scene": scene_index,
                "source": source_kind,
                "stickman_scene": detail,
                "narration": narration,
                "keywords": keywords,
                "file": output_file,
                "seconds": seconds,
                "card_reason": card_reason,
                "clips": [],
                "pixabay_ids": [],
            })
            continue

        _concat_parts(
            part_files,
            output_file,
            scene_index,
        )

        info.append({
            "scene": scene_index,
            "source": "stock",
            "narration": narration,
            "keywords": keywords,
            "file": output_file,
            "seconds": seconds,
            "clips": scene_clips,
            "pixabay_ids": [
                clip["pixabay_id"]
                for clip in scene_clips
            ],
        })

    with open(
        "output/clips_info.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            info,
            f,
            ensure_ascii=False,
            indent=2,
        )

    if os.getenv("SKIP_UPLOAD") == "1":
        print("Preview run: stickman history not updated")
    else:
        _save_history(used_sticks)
    print(f"Stickman scenes this video: {used_sticks}; avoided from last two videos: {sorted(recent)}")
    print("\nSaved to output/clips_info.json")


if __name__ == "__main__":
    main()
