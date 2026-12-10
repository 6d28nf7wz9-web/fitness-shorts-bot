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

ROOT = Path(__file__).resolve().parent.parent
HOOK_NAMES = ("slam", "stamp", "question", "split")

# Scene words -> a block from the library, first match wins. The blocks are the
# ones already drawn for these subjects; a scene that matches nothing gets the
# two-sided comparison plate, which is what a Head to Head episode is about.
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

LAST_SCENE_BLOCK = "myth_fact_split"  # the ending: what people assume against what the data says
MIDDLE_SCENE_BLOCK = "two_arms"      # one side against the other

# Filler for a scene whose subject already took its block: the owner's rule is
# that no drawing repeats inside one video, so a second mention of sleep gets a
# different picture rather than the same bar chart again.
# Only blocks that carry no subject of their own: several library drawings print
# their own labels (two_arms says "25 g / 100 g", effect_size names muscle protein
# synthesis), which would be a lie on an unrelated episode.
SPARE_BLOCKS = (
    "myth_fact_split", "not_shown", "trend_noise", "question_card",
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
    # The verdict plate belongs to the ending; keep it out of the middle.
    if index != total - 1:
        used.add(LAST_SCENE_BLOCK)
    best, best_score = None, 0
    for words, block in BLOCK_HINTS:
        if block in used or block not in pilot.DIAGRAMS:
            continue
        score = sum(1 for word in words if word in lowered)
        if score > best_score:
            best, best_score = block, score
    if best:
        return best
    preferred = [LAST_SCENE_BLOCK] if index == total - 1 else []
    for block in preferred + list(SPARE_BLOCKS):
        if block in pilot.DIAGRAMS and block not in used:
            return block
    return MIDDLE_SCENE_BLOCK


def _pose_for(index: int, seed: int, previous: int) -> int:
    pose = ((seed + index * 3) % 8) + 1
    if pose == previous:
        pose = (pose % 8) + 1
    return pose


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
            "diagram": pick_block(text, index, total, used_blocks),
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
