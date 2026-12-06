"""Structured recurring Shorts series and upload-aware episode sequencing."""
import json
import os

SERIES = {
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
    "Gym Myth Court": [
        "Does training to failure build more muscle every time?",
        "Is soreness proof that a workout worked?",
        "Can fasted cardio burn more body fat overall?",
        "Does eating late automatically cause fat gain?",
        "Are high reps and low reps both useful for growth?",
        "Is sweating more a sign of a better workout?",
    ],
    "Natural vs Enhanced": [
        "What does natural muscle growth really depend on?",
        "Why do enhanced physiques change the comparison?",
        "Can supplements replace progressive overload?",
        "What realistic progress looks like without shortcuts",
        "Why genetics change the pace of muscle growth",
        "How to judge fitness claims without comparing physiques",
    ],
}

# Once every planned episode has been published, keep the series format but
# ask the writer for a genuinely new subtopic instead of wrapping to episode 1.
RENEWAL_ANGLES = {
    "Steroid Reality Check": (
        "a new evidence-based question about steroid health risks, fertility, "
        "recovery, or medical supervision"
    ),
    "Hormone Lab": (
        "a new evidence-based hormone question about metabolism, sleep, "
        "recovery, fertility, or clinical testing"
    ),
    "Gym Myth Court": (
        "a new evidence-based training or nutrition myth with a practical verdict"
    ),
    "Natural vs Enhanced": (
        "a new evidence-based question about natural progress, training, "
        "recovery, genetics, or supplement claims"
    ),
}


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
PAUSED_SERIES = {"Hormone Lab"}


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


def next_episode():
    """Pick the series for the next Short from the weighted cycle, then its next topic.

    Only recorded uploads advance the cycle, so previews never shift it.
    """
    uploads = _uploads()
    used = sum(1 for item in uploads if item.get("status", "uploaded") == "uploaded")
    cycle = series_cycle()
    name = cycle[used % len(cycle)]
    completed = {series: sum(1 for item in uploads if item.get("series") == series)
                 for series in SERIES}
    episode_number = completed[name] + 1
    if completed[name] < len(SERIES[name]):
        topic = SERIES[name][completed[name]]
    else:
        topic = (
            f"Fresh angle: {RENEWAL_ANGLES[name]}. "
            "Avoid all previously covered episode topics."
        )
    return name, episode_number, topic
