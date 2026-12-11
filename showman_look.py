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

# "split" is out: its THE DATA side draws blank grey lines, which is the box that
# never fills that the owner rejected on the ending plate.
HOOK_NAMES = ("slam", "stamp", "question")

# Scene words -> a block from the library, first match wins. A scene that matches
# nothing falls through to SPARE_BLOCKS below.
BLOCK_HINTS = (
    # Only drawings whose own labels are generic. Blocks that print a specific
    # claim of their own (rep ranges 1-5/6-12/15+, the 25 g against 100 g bars, a
    # "someone else's traffic light" chip) were landing on scenes about something
    # else and contradicting the line, so they are out of the pool entirely.
    (("caffeine", "coffee", "espresso"), "clock_24h"),
    (("sleep", "insomnia", "bedtime", "bed"), "sleep_bar"),
    (("breakfast", "morning meal"), "plate_stack"),
    (("fasting", "eating window", "meal timing", "meals"), "meal_split"),
    (("food", "diet", "calories in"), "food_grid"),
    # fat_vs_muscle is out: an orange line stack and a grid of circles with only
    # the words MUSCLE and FAT on them, which tells a viewer nothing (owner,
    # 2026-12-11). The labelled cross-section carries the same idea and says
    # something.
    (("muscle", "hypertrophy", "size gains"), "muscle"),
    (("cardio", "hiit", "steady state", "aerobic", "running", "walking"), "energy_arrows"),
    (("stretch", "mobility", "warm up", "warmup"), "warmup_ramp"),
    (("review", "pooled", "meta-analysis", "meta analysis"), "meta_stack"),
    # participants_grid is out of the hints too: its chip prints "36 YOUNG MEN",
    # a number about one study, which is wrong on any other episode.
    # headline_vs_paper is out of the pool entirely: it draws two boxes of blank
    # placeholder lines, so a viewer sees an empty graphic (owner, 2026-12-11).

    (("rest", "recovery days", "days off"), "rest_train_week"),
    (("water", "hydration"), "hydration_drops"),
)

LAST_SCENE_BLOCK = "showman_verdict"  # the ending prints the verdict in words
NEUTRAL_BLOCK = "showman_neutral"
# Three shapes of the neutral drawing, so a video that needs it twice does not
# show the same picture twice.
NEUTRAL_VARIANTS = ("showman_neutral", "showman_neutral_b", "showman_neutral_c")
MIDDLE_SCENE_BLOCK = "two_arms"      # one side against the other

# Filler for a scene whose subject already took its block: the owner's rule is
# that no drawing repeats inside one video, so a second mention of sleep gets a
# different picture rather than the same bar chart again.
# Only blocks that carry no subject of their own: several library drawings print
# their own labels (two_arms says "25 g / 100 g", effect_size names muscle protein
# synthesis), which would be a lie on an unrelated episode.
# Blocks that make no claim of their own, used when a scene matches nothing.
# "not_shown", "trend_noise" and "participants_grid" are out: their chips say
# NOT MEASURED HERE, TREND NOT ONE DAY and 36 YOUNG MEN, which are claims about
# a study, and one of them landed on a line it contradicted.
# question_card is out as well: its third chip sits where the mascot's head is
# drawn and the words were hidden behind him.
SPARE_BLOCKS = ("meta_stack",)


def _seed(script: dict) -> int:
    """A stable seed per video, so two videos never open on the same pose."""
    text = " ".join(str(script.get(key, "")) for key in ("topic", "title", "series"))
    return sum(ord(ch) for ch in text) % 97


def pick_block(text: str, index: int, total: int, used=()) -> str:
    """A drawing for this scene that the video has not used yet."""
    lowered = text.lower()
    used = set(used)
    used.add(LAST_SCENE_BLOCK)   # the verdict plate belongs to the ending only
    used |= {name for name in NEUTRAL_VARIANTS if name in used}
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
    for variant in NEUTRAL_VARIANTS:
        if variant not in used:
            return variant
    return NEUTRAL_BLOCK


# Two of the eight approved poses hold something. A bottle belongs on a line
# about drinking, a dinner plate on a line about eating; anywhere else the prop
# lands against a line it has nothing to do with, which reads as machine-made.
PROP_POSES = {
    4: ("coffee", "caffeine", "espresso", "water", "drink", "drinking", "bottle",
        "hydration", "tea", "alcohol", "beer", "wine", "shake", "smoothie", "thirsty"),
    5: ("food", "eat", "eats", "eating", "meal", "breakfast", "lunch", "dinner",
        "plate", "protein", "calorie", "calories", "diet", "chicken", "rice", "snack",
        "appetite", "hungry", "fullness", "carbs"),
}


def _allowed_poses(text: str) -> list[int]:
    """The poses this line can be drawn in: no prop the line is not about."""
    lowered = (text or "").lower()
    allowed = [pose for pose in range(1, 9) if pose not in PROP_POSES]
    for pose, words in PROP_POSES.items():
        if any(word in lowered for word in words):
            allowed.append(pose)
    return sorted(allowed)


PRESENTING_POSE = 7   # both palms out: the pose that shows you something
THUMBS_UP_POSE = 8    # the answer beat, on the scene just before the verdict


def _pose_for(index: int, seed: int, previous: int, allowed=None, used=(), force=None,
              banned=()) -> int:
    """A pose this scene can use: never a repeat of the scene before it.

    Poses are dealt out of a seeded rotation and a pose the video has not used
    yet comes first. The previous scene's poses are skipped outright, because two
    scenes in a row carrying the same drawing is what reads as machine-made. A
    scene that shows the study is drawn presenting, since that is the beat.
    """
    allowed = sorted(allowed or range(1, 9))
    if len(allowed) == 1:
        return allowed[0]
    if force in allowed and force not in banned:
        return force
    pool = [pose for pose in allowed if pose not in banned] or allowed
    rotation = pool[(seed + index) % len(pool):] + pool[:(seed + index) % len(pool)]
    for pose in rotation:
        if pose != previous and pose not in used:
            return pose
    for pose in rotation:
        if pose != previous:
            return pose
    return rotation[0]


def _neutral_plate(variant: int = 0):
    """A drawing that says nothing: bars, a rising line or a run of dots.

    The fallback for a scene no hint matches. Every library block carries a chip
    or a number of its own, and a fallback that makes a claim is worse than a
    quiet picture, so none of these three has a single word on it. The three are
    different shapes on purpose: a video that needs the fallback twice must not
    show the same picture twice.
    """
    from diagram_library import BG, ORANGE, ease, lerp

    def draw(d, box, t, dur):
        x0, y0, x1, y1 = box
        base = y0 + 470
        shape = variant % 3

        if shape == 0:
            for index, height in enumerate((150, 250, 330)):
                p = ease((t - 0.12 * index) / 0.6)
                left = x0 + 250 + index * 190
                d.rounded_rectangle(
                    [left, base - height * p, left + 130, base],
                    radius=14,
                    fill=lerp(BG, ORANGE if index == 2 else (120, 126, 140), p),
                )
            for index in range(12):
                p = ease((t - 0.05 * index) / 0.5)
                d.ellipse(
                    [x0 + 210 + (index % 6) * 110, y0 + 96 + (index // 6) * 70,
                     x0 + 236 + (index % 6) * 110, y0 + 122 + (index // 6) * 70],
                    fill=lerp(BG, (150, 156, 168), p),
                )
            d.line([x0 + 180, base + 26, x1 - 180, base + 26],
                   fill=lerp(BG, (96, 102, 116), ease(t / 0.5)), width=5)

        elif shape == 1:
            # A grid of dots: no axis, no trend, nothing to read as a claim.
            for index in range(24):
                q = ease((t - 0.05 * index) / 0.45)
                if q <= 0:
                    continue
                px = x0 + 240 + (index % 6) * 120
                py = y0 + 150 + (index // 6) * 90
                hot = (index % 6) == 4
                d.ellipse([px - 19, py - 19, px + 19, py + 19],
                          fill=lerp(BG, ORANGE if hot else (140, 146, 160), q))

        else:
            # A loose cluster of dots: sizes and places vary, nothing rises.
            places = ((300, 300, 26), (420, 240, 18), (540, 330, 22), (660, 260, 16),
                      (760, 360, 24), (350, 410, 16), (470, 430, 20), (610, 420, 18),
                      (720, 200, 14), (250, 220, 14), (800, 300, 16), (560, 190, 12))
            for index, (dx, dy, r) in enumerate(places):
                q = ease((t - 0.06 * index) / 0.45)
                if q <= 0:
                    continue
                px, py = x0 + dx, y0 + dy
                d.ellipse([px - r, py - r, px + r, py + r],
                          fill=lerp(BG, ORANGE if index == 2 else (140, 146, 160), q))

    return draw


def _source_card(reference: dict):
    """The paper the episode rests on, printed large enough to read on a phone.

    The library's meta stack draws six rows of blank grey strokes, which is the
    box that never fills the owner rejected on the ending plate. This prints the
    reference the script already carries instead of pretending to summarise six
    studies nobody named.
    """
    from diagram_library import BG, FONT_B, FONT_R, card, chip, ease, font, lerp

    def draw(d, box, t, dur):
        x0, y0, x1, y1 = box
        cx = (x0 + x1) / 2
        width = (x1 - x0) - 200
        p = ease(t / 0.6)
        card(d, x0 + 50, y0 + 96, x1 - 50, y0 + 470, p, fill=(19, 22, 28),
             outline=(78, 84, 98), radius=24)
        chip(d, cx, y0 + 40, "THE STUDY", font(FONT_B, 30), p=ease(t / 0.5))

        journal = str(reference.get("journal") or "").strip()
        year = str(reference.get("year") or "").strip()
        title = str(reference.get("title") or "").strip()
        pmid = str(reference.get("pmid") or "").strip()
        label = " ".join(part for part in (journal.upper(), year) if part)

        f_label = font(FONT_B, 30)
        for index, line in enumerate(pilot.fit_lines(d, label, f_label, width, 2)):
            d.text((cx - d.textlength(line, font=f_label) / 2, y0 + 122 + index * 34),
                   line, font=f_label, fill=lerp(BG, (150, 210, 160), ease((t - 0.2) / 0.4)))

        f_title = font(FONT_R, 30)
        for index, line in enumerate(pilot.fit_lines(d, title, f_title, width, 3)):
            d.text((cx - d.textlength(line, font=f_title) / 2, y0 + 214 + index * 40),
                   line, font=f_title, fill=lerp(BG, (232, 234, 240), ease((t - 0.35) / 0.45)))

        if pmid:
            f_pmid = font(FONT_R, 24)
            words = "PMID " + pmid
            d.text((cx - d.textlength(words, font=f_pmid) / 2, y0 + 420), words,
                   font=f_pmid, fill=lerp(BG, (128, 134, 148), ease((t - 0.5) / 0.45)))

    return draw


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
            # The words fade in with the card, not after it. They used to start
            # 0.4s late, so the scene opened on a labelled dark rectangle with
            # nothing in it (owner, 2026-12-11).
            d.text((cx - d.textlength(line, font=body) / 2, top + i * 66), line,
                   font=body, fill=lerp(BG, INK, p))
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


def cartoon_blocks(script: dict, durations=None) -> list[dict]:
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
    used_poses = set()
    previous_pose = 0
    previous_pair = ()
    for index, scene in enumerate(scenes):
        text = " ".join(
            str(scene.get(key, ""))
            for key in ("narration", "visual_title", "visual_subtitle", "visual_instruction")
        )
        allowed = _allowed_poses(text)
        block_name = LAST_SCENE_BLOCK if index == total - 1 else pick_block(text, index, total, used_blocks)
        shows_the_study = block_name == "meta_stack"
        # A scene may not draw the same two poses as the scene before it: that is
        # the repetition that reads as machine-made, and skipping only the single
        # pose it ended on still let the pair come back one scene later.
        answer_beat = index == total - 2
        banned = set(previous_pair)
        if not answer_beat:
            # The thumbs up belongs to the answer beat only. Letting any other
            # scene take it is how scenes 2 and 4 ended up the same drawing.
            banned.add(THUMBS_UP_POSE)
        if not shows_the_study:
            # Same for the presenting gesture: it belongs on the scene that shows
            # the study, so no other scene takes it and pushes it off that beat.
            banned.add(PRESENTING_POSE)
        first = _pose_for(index, seed, previous_pose, allowed, used_poses,
                          force=PRESENTING_POSE if shows_the_study else None, banned=banned)
        second = _pose_for(index + 4, seed, first, allowed, used_poses,
                           force=THUMBS_UP_POSE if answer_beat else None,
                           banned=banned | {first})
        used_poses.add(first)
        used_poses.add(second)
        previous_pose = second
        previous_pair = (first, second)
        block = {
            # The ending always prints the verdict; a keyword match there would
            # put a diagram where the closing words belong.
            "diagram": block_name,
            # The second pose lands a little past halfway through the scene. It
            # used to be 0.55 seconds in, so the first pose was gone before anyone
            # could see it and every scene looked like the same drawing.
            "poses": [[0, first], [round(0.55 * float(durations[index]), 2) if durations else 0.55, second]],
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


def with_blocks(script: dict, durations=None) -> dict:
    prepared = json.loads(json.dumps(script))
    pilot.DIAGRAMS[LAST_SCENE_BLOCK] = _verdict_plate(_verdict_words(script))
    for variant, name in enumerate(NEUTRAL_VARIANTS):
        pilot.DIAGRAMS[name] = _neutral_plate(variant)
    references = script.get("references") or []
    if references:
        pilot.DIAGRAMS["meta_stack"] = _source_card(references[0])
    else:
        # Nothing to print means the library's blank-line stack would come back.
        pilot.DIAGRAMS.pop("meta_stack", None)
    for scene, block in zip(prepared.get("scenes", []), cartoon_blocks(script, durations)):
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
    # The title goes through whole and draw_citation wraps it. Cutting it at a
    # character count left a line that stopped mid-word ("Muscle H"), which reads
    # as a frame that broke rather than a paper being cited.
    return (label[:44], title)


def build(script_path: Path, audio_path: Path, out_path: Path) -> Path:
    """Render the showman look to out_path. Raises on anything it cannot draw."""
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    audio = json.loads(Path(audio_path).read_text(encoding="utf-8"))
    if len(script.get("scenes") or []) != len(audio):
        raise ValueError(
            f"script has {len(script.get('scenes') or [])} scenes, audio has {len(audio)}"
        )
    pilot.CITATION = citation_line(script)
    prepared = with_blocks(script, [float(item["seconds"]) for item in audio])
    print(
        "SHOWMAN: %d scenes, blocks %s"
        % (
            len(prepared["scenes"]),
            ", ".join(block["diagram"] for block in cartoon_blocks(script)),
        ),
        flush=True,
    )
    return pilot.render(prepared, audio, Path(out_path))
