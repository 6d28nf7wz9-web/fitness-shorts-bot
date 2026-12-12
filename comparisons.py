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


# Words that say nothing about which subjects a pair covers, so two episodes
# about the same subject still match when one label spells them out differently.
SUBJECT_STOPWORDS = {
    "vs", "versus", "against", "and", "or", "the", "for", "with", "from", "into",
    "training", "muscle", "day", "days", "time", "timing", "one", "two", "your",
}


def _subject_words(text):
    words = re.findall(r"[a-z0-9]+", str(text or "").lower())
    return {w for w in words if len(w) > 2 and w not in SUBJECT_STOPWORDS}


def is_used(pair, used):
    """Whether this pair already had its episode.

    An exact label match is not enough: the morning-against-evening episode
    published on 2026-12-11 under the label "Morning vs Evening Training
    Timing", and the pair called "Morning vs Evening Training" was handed
    straight back to the writer that same morning. A pair counts as spent when
    every subject word in its own label is already in a used topic's label.
    """
    label = normalise(pair.get("topic") or "")
    if not label:
        return False
    pair_words = _subject_words(pair.get("topic"))
    for topic in used or []:
        if normalise(topic) == label:
            return True
        if pair_words and pair_words <= _subject_words(topic):
            return True
    # A pair is also spent when both of its sides are already the subject of a
    # recent episode, even under a different label. Compare subject words, not
    # substrings: the cold-versus-hot episode published on 2026-12-11 was
    # recorded as "Cold Versus Hot Water Immersion", so neither "cold water
    # immersion" nor "hot water immersion" appears in it as a substring and the
    # same pair came straight back on 2026-12-12.
    sides = [_subject_words(pair.get("a")), _subject_words(pair.get("b"))]
    if all(sides):
        for topic in used or []:
            words = _subject_words(topic)
            if all(side <= words for side in sides):
                return True
    text = " ".join(normalise(topic) for topic in used or [])
    return normalise(pair["a"]) in text and normalise(pair["b"]) in text


def recent_family(used, pairs):
    """The family of the most recent comparison already used."""
    labels = [normalise(topic) for topic in used or []]
    for label in reversed(labels):
        for pair in pairs:
            if normalise(pair.get("topic")) == label:
                return pair.get("family")
    return None


def next_comparison(used, recent_subjects=None, path=TOPICS):
    """The best pair not yet used, spaced away from the last one's subject.

    Three comparisons a day on one channel can look repetitive even when the
    topics differ, so a pair from the same family as the most recent episode is
    passed over when another family is available.

    A pair whose subject aired inside the owner's seven-day window is not a
    candidate either. On 2026-12-11 the rotation handed the writer intermittent
    fasting versus calorie restriction while fasting had aired that week, and the
    generator's own subject rule then refused every script for it: three
    attempts, three refusals, and the run died with the pair still at the front
    of the queue (2026-12-11 staging run).
    """
    from topics import subject_tokens

    pairs = load_topics(path)
    recent = set(recent_subjects or ())
    candidates = [
        pair for pair in pairs
        if not is_used(pair, used)
        and not (recent & subject_tokens("%s %s" % (pair.get("topic", ""), pair.get("a", ""))))
    ]
    if not candidates:
        return None
    last_family = recent_family(used, pairs)
    for pair in candidates:
        if pair.get("family") != last_family:
            return pair
    return candidates[0]


def angle_for(pair):
    """The line the writer is given, and the research query with it."""
    return "%s versus %s: which one actually wins?" % (pair["a"], pair["b"])
