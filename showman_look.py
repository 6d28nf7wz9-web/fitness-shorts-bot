"""The showman base look: the approved mascot, drawn locally, for every slot.

The owner approved this character on 2026-12-09 (green hair, purple suit, wide
grin, Kokoro am_onyx slowed) and on 2026-12-10 asked for it to be the base look
instead of the stickman. This module turns the pipeline's own script into the
scene blocks cartoon_pilot.py draws, so the look can change without the script,
the hook, the topic or the citation rules changing at all.

Nothing here calls a model: every frame is drawn with PIL from the script and the
narration voice.py already produced.
"""
from __future__ import annotations

import json
from pathlib import Path

import cartoon_pilot as pilot

HOOK_NAMES = ("slam", "stamp", "question", "split")

# Scene words -> a block from the library, first match wins. A scene that matches
# nothing falls through to SPARE_BLOCKS below.
BLOCK_HINTS = (
    (("caffeine", "coffee", "espresso"), "clock_24h"),
    (("sleep", "insomnia", "bedtime", "bed"), "sleep_bar"),
    (("protein", "grams of protein"), "protein_gauge"),
    (("serving", "scoop", "per gram", "cost"), "scoop"),
    (("breakfast", "morning meal"), "plate_stack"),
    (("fasting", "eating window", "meal timing", "meals"), "meal_split"),
    (("food", "diet", "calories in"), "food_grid"),
    (("muscle", "hypertrophy", "size gains"), "fat_vs_muscle"),
    (("sets", "repetitions", "reps", "failure", "rir"), "rep_ranges"),
    (("cardio", "hiit", "steady state", "aerobic", "running", "walking"), "energy_arrows"),
    (("fat loss", "body fat", "weight loss", "deficit", "calorie"), "deficit_slider"),
    (("blood pressure", "hypertension"), "effect_size"),
    (("stretch", "mobility", "warm up", "warmup"), "warmup_ramp"),
    (("cold", "ice bath", "heat", "sauna"), "traffic_light"),
    (("review", "pooled", "meta-analysis", "meta analysis"), "meta_stack"),
    (("studies", "trials", "participants", "randomised", "randomized"), "participants_grid"),
    (("rest", "recovery days", "days off"), "rest_train_week"),
    (("water", "hydration"), "hydration_drops"),
    (("supplement", "creatine", "whey"), "supplement_shelf"),
)

LAST_SCENE_BLOCK = "showman_verdict"  # the ending prints the verdict in words
MIDDLE_SCENE_BLOCK = "two_arms"      # one side against the other

# Filler for a scene whose subject already took its block: the owner's rule is
# that no drawing repeats inside one video, so a second mention of sleep gets a
# different picture rather than the same bar chart again.
# Only blocks that carry no subject of their own: several library drawings print
# their own labels (two_arms says "25 g / 100 g", effect_size names muscle protein
# synthesis), which would be a lie on an unrelated episode.
SPARE_BLOCKS = (
    "not_shown", "trend_noise", "question_card",
    "headline_vs_paper", "participants_grid", "meta_stack",
)


def _seed(script: dict) -> int:
    """A stable seed per video, so two videos never open on the same pose."""
    text = " ".join(str(script.get(key, "")) for key in ("topic", "title", "series"))
    return sum(ord(ch) for ch in text) % 97


def pick_block(text: str, index: int, total: int, used=()) -> str:
    """A drawing for this scene that the video has not used yet."""
    lowered = text.lower()
    used = set(used)
    used.add(LAST_SCENE_BLOCK)   # the verdict plate belongs to the ending only
    best, best_score = None, 0
    for words, block in BLOCK_HINTS:
        if block in used or block not in pilot.DIAGRAMS:
            continue
        score = sum(1 for word in words if word in lowered)
        if score > best_score:
            best, best_score = block, score
    if best:
        return best
    for block in SPARE_BLOCKS:
        if block in pilot.DIAGRAMS and block not in used:
            return block
    return MIDDLE_SCENE_BLOCK


def _pose_for(index: int, seed: int, previous: int) -> int:
    pose = ((seed + index * 3) % 8) + 1
    if pose == previous:
        pose = (pose % 8) + 1
    return pose


def _verdict_plate(words: str):
    """The ending plate, with the verdict written out.

    The library's myth/fact plate draws blank grey lines where the fact should be,
    which reads as a box that never fills. This prints the words instead.
    """
    from diagram_library import (BG, FONT_B, INK, card, chip, ease, font, label, lerp)

    def draw(d, box, t, dur):
        x0, y0, x1, y1 = box
        cx = (x0 + x1) / 2
        p = ease(t / 0.6)
        card(d, x0 + 60, y0 + 150, x1 - 60, y0 + 430, p, fill=(18, 26, 22), outline=(62, 96, 72))
        chip(d, cx, y0 + 60, "WHAT TO DO INSTEAD", font(FONT_B, 30), fg=(120, 210, 140), p=p)
        body = font(FONT_B, 48)
        width = (x1 - x0) - 260
        lines, buf = [], ""
        for word in str(words or "").split():
            trial = (buf + " " + word).strip()
            if buf and d.textlength(trial, font=body) > width:
                lines.append(buf)
                buf = word
            else:
                buf = trial
        if buf:
            lines.append(buf)
        top = y0 + 268 - (len(lines[:4]) - 1) * 34
        for i, line in enumerate(lines[:4]):
            d.text((cx - d.textlength(line, font=body) / 2, top + i * 66), line,
                   font=body, fill=lerp(BG, INK, ease((t - 0.4) / 0.5)))
        q = ease((t - 1.0) / 0.4)
        if q > 0:
            d.line([cx - 44, y0 + 352, cx - 12, y0 + 386], fill=lerp(BG, (120, 210, 140), q), width=11)
            d.line([cx - 12, y0 + 386, cx + 52, y0 + 312], fill=lerp(BG, (120, 210, 140), q), width=11)

    return draw


def _verdict_words(script: dict) -> str:
    scenes = script.get("scenes") or []
    if not scenes:
        return ""
    last = scenes[-1]
    return str(last.get("visual_subtitle") or last.get("narration") or "").strip()


def cartoon_blocks(script: dict) -> list[dict]:
    """One block per scene: which drawing, which poses, where the citation goes."""
    scenes = script.get("scenes") or []
    total = len(scenes)
    seed = _seed(script)
    claims = script.get("claims") or []
    cited_scene = None
    if claims:
        try:
            cited_scene = max(0, int(claims[0].get("scene", 1)) - 1)
        except (TypeError, ValueError):
            cited_scene = None
    else:
        # Scripts cleared before the claims map existed still name their study in
        # the narration; the citation goes on that scene rather than nowhere.
        study_words = ("study", "studies", "review", "trial", "meta-analysis",
                       "meta analysis", "pooled")
        for index, scene in enumerate(scenes):
            if any(word in str(scene.get("narration", "")).lower() for word in study_words):
                cited_scene = index
                break
        if cited_scene is None:
            cited_scene = max(1, total - 2)
    blocks = []
    used_blocks = []
    previous_pose = 0
    for index, scene in enumerate(scenes):
        text = " ".join(
            str(scene.get(key, ""))
            for key in ("narration", "visual_title", "visual_subtitle", "visual_instruction")
        )
        first = _pose_for(index, seed, previous_pose)
        second = _pose_for(index + 4, seed, first)
        previous_pose = second
        block = {
            # The ending always prints the verdict; a keyword match there would
            # put a diagram where the closing words belong.
            "diagram": LAST_SCENE_BLOCK if index == total - 1 else pick_block(text, index, total, used_blocks),
            "poses": [[0, first], [0.55, second]],
            "flip": bool((seed + index) % 2),
            "citation": cited_scene is not None and index == cited_scene,
        }
        if index == 0:
            block["hook"] = HOOK_NAMES[(seed + index) % len(HOOK_NAMES)]
            block["hook_text"] = str(
                scene.get("visual_title") or scene.get("narration") or ""
            ).strip()[:52]
        used_blocks.append(block["diagram"])
        blocks.append(block)
    return blocks


def with_blocks(script: dict) -> dict:
    prepared = json.loads(json.dumps(script))
    pilot.DIAGRAMS[LAST_SCENE_BLOCK] = _verdict_plate(_verdict_words(script))
    for scene, block in zip(prepared.get("scenes", []), cartoon_blocks(script)):
        scene["cartoon"] = block
    return prepared


def citation_line(script: dict):
    """The paper's own journal and year, instead of the pilot's fixed citation."""
    references = script.get("references") or []
    if not references:
        return ("PUBMED", "")
    paper = references[0]
    journal = str(paper.get("journal") or "").strip()
    year = str(paper.get("year") or "").strip()
    title = str(paper.get("title") or "").strip()
    label = " ".join(part for part in (journal.upper(), year) if part) or "PUBMED"
    return (label[:44], title[:64])


def build(script_path: Path, audio_path: Path, out_path: Path) -> Path:
    """Render the showman look to out_path. Raises on anything it cannot draw."""
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    audio = json.loads(Path(audio_path).read_text(encoding="utf-8"))
    if len(script.get("scenes") or []) != len(audio):
        raise ValueError(
            f"script has {len(script.get('scenes') or [])} scenes, audio has {len(audio)}"
        )
    pilot.CITATION = citation_line(script)
    prepared = with_blocks(script)
    print(
        "SHOWMAN: %d scenes, blocks %s"
        % (
            len(prepared["scenes"]),
            ", ".join(block["diagram"] for block in cartoon_blocks(script)),
        ),
        flush=True,
    )
    return pilot.render(prepared, audio, Path(out_path))
