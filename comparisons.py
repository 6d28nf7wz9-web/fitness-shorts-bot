"""Comparison episodes: A versus B, each side with its own cited evidence.

The owner's direction of 2026-12-10: from the 19:17 slot that day, every episode
is a comparison, because a question with two sides is the hook that holds people.
Two rules do not bend. Each side needs its own cited evidence, and a pair where
one side has none is not an episode: pick a different pair rather than filling the
gap with opinion. comparison_topics.json holds the pairs in rank order, and every
pair on it has a study that compares the two sides directly.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

TOPICS = Path("comparison_topics.json")


def normalise(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def load_topics(path=TOPICS):
    """The pairs, best evidence first."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    entries = data if isinstance(data, list) else data.get("pairs", [])
    pairs = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if not entry.get("a") or not entry.get("b") or not entry.get("pmids"):
            continue
        pairs.append(entry)
    return sorted(pairs, key=lambda entry: int(entry.get("rank", 999)))


def is_used(pair, used):
    """Whether this pair already had its episode."""
    label = normalise(pair.get("topic") or "")
    if not label:
        return False
    for topic in used or []:
        if normalise(topic) == label:
            return True
    # A pair is also spent when both of its sides are already the subject of a
    # recent episode, even under a different label.
    text = " ".join(normalise(topic) for topic in used or [])
    return normalise(pair["a"]) in text and normalise(pair["b"]) in text


def next_comparison(used, path=TOPICS):
    for pair in load_topics(path):
        if not is_used(pair, used):
            return pair
    return None


def angle_for(pair):
    """The line the writer is given, and the research query with it."""
    return "%s versus %s: which one actually wins?" % (pair["a"], pair["b"])
