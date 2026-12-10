"""Structured recurring Shorts series and upload-aware episode sequencing."""
import json
import os
import re

SERIES = {
    # Comparisons are the channel's format from 2026-12-10: two sides, both cited.
    "Head to Head": [
        "Which one actually wins: the comparison the evidence can settle",
        "Two ways to do the same thing, one set of studies",
        "The choice that sounds like it matters and often does not",
        "What the trials say when two methods are put against each other",
        "One side has the evidence, the other has the marketing",
        "Pick a side only after you have seen both numbers",
    ],
    "Steroid Reality Check": [
        "Do steroids build muscle faster—and at what cost?",
        "What happens to natural testosterone during a steroid cycle?",
        "Why can steroid use affect fertility and testicular function?",
        "Can testosterone production recover after stopping steroids?",
        "TRT and bodybuilding steroids are not the same thing",
        "Why steroid-related muscle gains can be difficult to keep",
    ],
    "Hormone Lab": [
        "What testosterone actually does for muscle",
        "Can low testosterone explain every gym plateau?",
        "How estrogen matters in the male body",
        "Cortisol: stress hormone or misunderstood villain?",
        "What sleep loss can do to hormone regulation",
        "Why hormone symptoms need medical testing—not guesses",
    ],
    "Diet Basics": [
        "Protein first: how much you need a day and why it comes before everything else",
        "Calories decide weight: the one number behind fat loss and gain",
        "Spread protein across every meal instead of eating it all at dinner",
        "Fibre and vegetables: the cheap way to stay full",
        "Water: how much you actually need",
        "Liquid calories: the drinks that quietly add hundreds",
        "Meal prep: decide your food once instead of every hungry moment",
        "Sugar and ultra-processed food: what to limit without panic",
        "Eating out and weekends: the 80/20 rule that survives real life",
        "How to read a nutrition label in ten seconds",
        "Portion size: why healthy food still adds up",
        "Slow eating: why the speed of a meal changes how much you eat",
        "Carbohydrates: what they do for training and when they matter",
        "Dietary fat: the amount you need and the kind to favour",
        "Weekly check-in: how to tell if your eating plan is working",
    ],
}


# Once every planned episode has been published, keep the series format but
# ask the writer for a genuinely new subtopic instead of wrapping to episode 1.
RENEWAL_ANGLES = {
    "Head to Head": (
        "a new comparison between two ways of doing the same thing, with a "
        "cited paper on each side and a verdict the evidence supports"
    ),
    "Steroid Reality Check": (
        "a new evidence-based question about steroid health risks, fertility, "
        "recovery, or medical supervision"
    ),
    "Hormone Lab": (
        "a new evidence-based hormone question about metabolism, sleep, "
        "recovery, fertility, or clinical testing"
    ),
    "Diet Basics": "a new evidence-based everyday eating tip, no fad diets",
}

# Opening line per Diet Basics episode, in the approved hook shape: a plain fact
# from ordinary life (never the topic), two things that differ in state, then the
# fitness point as the second scene. Offered to the writer as the starting idea.
DIET_HOOKS = [
    ("A full tank gets you across town.", "a full tank|an empty tank"),
    ("A bank account only counts what comes in and out.", "money in and out|a balanced account"),
    ("One big delivery leaves the shelves empty all day.", "stocked shelves|empty shelves"),
    ("A sponge soaks up what a flat cloth leaves.", "a dry sponge|a soaked sponge"),
    ("A wilted plant needs water, a watered one stands.", "a wilted plant|a watered plant"),
    ("A bath keeps rising while the drain stays shut.", "an open drain|a shut drain"),
    ("A packed bag by the door beats a rushed morning.", "a packed bag|an empty bag"),
    ("A clean engine runs where a clogged one coughs.", "a clean engine|a clogged engine"),
    ("A phone on charger overnight starts full.", "a charged phone|a dead phone"),
    ("A sealed box tells you what is inside.", "a labelled box|a blank box"),
    ("A glass that is too small spills when poured.", "a full glass|an overflowing glass"),
    ("A slow tap fills the cup, a fast one floods it.", "a slow tap|a flooding tap"),
    ("A fire needs fuel, but too much smothers it.", "a bright fire|a smothered fire"),
    ("A gear without oil grinds, with oil it turns.", "an oiled gear|a dry gear"),
    ("A car needs a service before it stalls.", "a serviced car|a stalled car"),
]



def _uploads():
    try:
        with open("output/uploaded_videos.json", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


MIN_SAMPLE = 5
CYCLE_SLOTS = 10

# Series the channel is steering away from: measured weakest on views, so it takes
# no slot in the cycle until a measured video earns one back. It stays a valid
# series name, so an approved script can still name it.
PAUSED_SERIES = {"Hormone Lab", "Diet Basics"}  # Diet Basics waits for the owner's start date

# Owner's instruction, 2026-12-10: comparisons are the format from today, and the
# series line on every video reads "Head to Head". These names are gone from the
# rotation and refused by the script gate, because a retired name in the template
# kept reaching published descriptions.
RETIRED_SERIES = {"Gym Myth Court", "Natural vs Enhanced"}


def _series_weights():
    """Relative share of upcoming Shorts per series, from measured performance.

    Uses views times average percentage viewed: views are what the channel needs
    (YPP counts Shorts views), retention is what gets a Short distributed. A
    series with fewer than MIN_SAMPLE measured videos keeps a neutral weight
    instead of being judged on one or two videos.
    """
    weights = {}
    try:
        with open("performance_memory.json", encoding="utf-8") as f:
            memory = json.load(f)
    except (OSError, json.JSONDecodeError):
        memory = {}
    for item in memory.get("series_insights", []):
        name = item.get("series")
        if name not in SERIES:
            continue
        try:
            videos = int(item.get("videos") or 0)
            views = float(item.get("avg_views_per_video") or 0)
            viewed = float(item.get("avg_view_percentage") or 0)
        except (TypeError, ValueError):
            continue
        if videos < MIN_SAMPLE or views <= 0:
            continue
        weights[name] = views * max(viewed, 1.0) / 100.0
    if not weights:
        return {name: 1.0 for name in SERIES}
    neutral = sorted(weights.values())[len(weights) // 2]
    for name in SERIES:
        weights.setdefault(name, neutral)
    for name in PAUSED_SERIES:
        weights[name] = 0.0
    return weights


def series_cycle(weights=None):
    """A fixed-length schedule that gives better-performing series more slots.

    The slots are interleaved so the same series never lands twice in a row
    while another series still has a slot left.
    """
    weights = weights or _series_weights()
    names = [name for name in SERIES if weights.get(name, 0) > 0] or list(SERIES)
    total = sum(weights.get(name, 0) for name in names) or 1.0
    exact = {name: weights.get(name, 0) / total * CYCLE_SLOTS for name in names}
    slots = {name: int(exact[name]) for name in names}
    leftover = CYCLE_SLOTS - sum(slots.values())
    for name in sorted(names, key=lambda n: exact[n] - slots[n], reverse=True)[:leftover]:
        slots[name] += 1
    cycle, remaining = [], dict(slots)
    while sum(remaining.values()):
        open_slots = [n for n in names if remaining[n] > 0]
        candidates = [n for n in open_slots if not cycle or n != cycle[-1]] or open_slots
        name = max(candidates, key=lambda n: (remaining[n], weights[n]))
        cycle.append(name)
        remaining[name] -= 1
    return cycle


# Owner's instruction, 2026-12-09: Diet Basics starts Thursday 2026-12-10 at the
# 07:17 Cairo slot (05:17 UTC) and takes every slot except the 13:17 cinematic
# one until all 15 episodes are out; then the normal rotation resumes.
DIET_SERIES = "Diet Basics"
DIET_START_UTC = "2026-12-10T05:00:00+00:00"
# Owner's instruction, 2026-12-10: Diet Basics is paused and comparisons take
# every slot, so the diet window no longer claims one. Its episodes stay in the
# catalog for when he starts it.
DIET_ENABLED = False
DIET_CINEMATIC_HOUR = 11  # UTC, same slot choose_look.py keeps for the cinematic test


def _diet_episode(uploads, now=None):
    """(series, episode, topic) when this slot belongs to Diet Basics, else None."""
    from datetime import datetime, timezone
    if not DIET_ENABLED:
        return None
    now = now or datetime.now(timezone.utc)
    if now < datetime.fromisoformat(DIET_START_UTC):
        return None
    done = sum(1 for item in uploads if item.get("series") == DIET_SERIES)
    if done >= len(SERIES[DIET_SERIES]):
        return None
    try:
        from publish_due import latest_slot
        slot = latest_slot(now)
    except Exception:
        slot = None
    if slot is not None and slot.hour == DIET_CINEMATIC_HOUR:
        return None
    line, contrast = DIET_HOOKS[done]
    first, second = contrast.split("|")
    topic = (SERIES[DIET_SERIES][done]
             + ". Suggested opening (adjust the wording, keep the shape): "
             + '"%s" with hook_contrast "%s" and "%s"' % (line, first, second))
    return DIET_SERIES, done + 1, topic


OVERRIDE_PATH = "topic_override.json"


def _override():
    """A one-off episode asked for ahead of the rotation, from topic_override.json.

    The owner's team asks for a specific test episode now and then; the rotation
    is deterministic, so there has to be a way to put one episode in front of it
    without editing the series lists. The file is deleted once the episode is
    recorded, so it cannot repeat.
    """
    try:
        with open(OVERRIDE_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    series = str(data.get("series") or "").strip()
    topic = str(data.get("topic") or "").strip()
    if not series or not topic or series in RETIRED_SERIES:
        return None
    completed = sum(1 for item in _uploads() if item.get("series") == series)
    return series, completed + 1, topic


def requested_override():
    """The requested test episode as {series, topic, why}, or None.

    The rotation is deterministic, so a requested episode has to be able to put
    one subject in front of it. This is the one place that reads the request.
    """
    try:
        with open(OVERRIDE_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    series = str(data.get("series") or "").strip()
    topic = str(data.get("topic") or "").strip()
    if not series or not topic or series in RETIRED_SERIES or series not in SERIES:
        return None
    return {"series": series, "topic": topic, "why": str(data.get("why") or "").strip()}


SUBJECT_STOPWORDS = {
    "about", "above", "after", "again", "against", "being", "between", "carries",
    "cited", "could", "does", "each", "episode", "every", "first", "from", "have",
    "into", "line", "must", "names", "number", "other", "paper", "question", "scene",
    "scenes", "side", "than", "that", "their", "them", "then", "there", "these",
    "they", "this", "title", "twenty", "verdict", "what", "when", "where", "which",
    "while", "with", "your", "example", "shape", "cost", "viewer", "viewers", "group",
    "own", "puts", "carry", "carrying", "comparison", "evidence", "supports", "loss",
    "verb", "seconds", "four", "one", "two", "three",
}


def subject_terms(requested_topic, limit=6):
    """The distinctive words of a requested subject, in the order they appear."""
    words = re.findall(r"[a-z]{4,}", str(requested_topic or "").lower())
    terms = []
    for word in words:
        if word in SUBJECT_STOPWORDS or word in terms:
            continue
        terms.append(word)
        if len(terms) >= limit:
            break
    return terms


def subject_conflict(script, requested_topic, needed=2):
    """Why a written script does not answer the requested subject, or "".

    A requested episode fixes the subject. On 2026-12-10 two staging runs wrote a
    morning against evening episode while the request asked for alcohol against
    dry weeks, because the request only reached the series label and the writer
    was given the comparison rotation's angle instead.

    The first distinctive word of a request names its subject, so a script that
    never uses it is answering something else. Two matching words are required
    where the request offers them, because one shared word ("muscle" in a
    morning against evening episode) is not the same subject.
    """
    terms = subject_terms(requested_topic)
    if not terms:
        return ""
    if not isinstance(script, dict):
        return "no script was written for the requested subject"
    written = " ".join(
        [str(script.get("title") or ""), str(script.get("topic") or "")]
        + [str(scene.get("narration") or "") for scene in script.get("scenes") or []
           if isinstance(scene, dict)]
    ).lower()
    hits = [term for term in terms if term in written]
    want = min(needed, len(terms))
    if terms[0] in hits and len(hits) >= want:
        return ""
    return (
        "the requested subject is %r and the script answers a different one "
        "(it mentions %s of the words that name the requested subject: %s)"
        % (str(requested_topic)[:90], len(hits), ", ".join(terms))
    )


def next_episode():
    """Pick the series for the next Short from the weighted cycle, then its next topic.

    Only recorded uploads advance the cycle, so previews never shift it.
    """
    uploads = _uploads()
    override = _override()
    if override:
        return override
    diet = _diet_episode(uploads)
    if diet:
        return diet
    used = sum(1 for item in uploads if item.get("status", "uploaded") == "uploaded")
    cycle = series_cycle()
    name = cycle[used % len(cycle)]
    completed = {series: sum(1 for item in uploads if item.get("series") == series)
                 for series in SERIES}
    episode_number = completed[name] + 1
    if completed[name] < len(SERIES[name]):
        topic = SERIES[name][completed[name]]
        if name == "Diet Basics":
            line, contrast = DIET_HOOKS[completed[name]]
            first, second = contrast.split("|")
            topic += (". Suggested opening (adjust the wording, keep the shape): "
                      '"%s" with hook_contrast "%s" and "%s"' % (line, first, second))
    else:
        topic = (
            f"Fresh angle: {RENEWAL_ANGLES[name]}. "
            "Avoid all previously covered episode topics."
        )
    return name, episode_number, topic
