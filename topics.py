import difflib
import json
import re

THRESHOLD = 0.5

STOP = {
    "the", "and", "for", "your", "you", "with", "that", "this", "from", "how",
    "why", "what", "does", "are", "not", "can", "get", "use", "best", "tip",
    "tips", "daily", "myth", "fact", "facts", "vs", "about", "into", "more",
    "less", "than", "real", "simple", "key", "way", "ways", "need", "every",
    "truth",
}


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return []
    return [str(x) for x in data] if isinstance(data, list) else []


def all_used():
    """Every topic used so far, Shorts and long videos together."""
    return _load("used_topics.json") + _load("used_long_topics.json")


def _words(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP or len(w) < 3:
            continue
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        out.add(w)
    return out


def similarity(a, b):
    ratio = difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()
    wa, wb = _words(a), _words(b)
    overlap = len(wa & wb) / len(wa | wb) if wa and wb else 0.0
    return max(ratio, overlap)


def too_similar(topic, used, threshold=THRESHOLD):
    return any(similarity(topic, u) >= threshold for u in used)

# Owner's rule, 2026-12-09: no subject repeats within seven days. A subject is a
# theme, not a wording, so "Tired Day Coffee Trap" and "Caffeine Timing vs
# Recovery" are the same subject.
SUBJECT_GROUPS = {
    "caffeine": ("caffeine", "coffee", "espresso", "pre-workout", "preworkout", "energy drink"),
    "sleep": ("sleep", "insomnia", "bedtime", "melatonin", "nap"),
    "alcohol": ("alcohol", "beer", "wine", "drinking", "hangover"),
    "steroids": ("steroid", "anabolic", "trt", "testosterone", "sarm", "ped"),
    "protein": ("protein", "whey", "casein", "amino acid"),
    "creatine": ("creatine",),
    "fat_loss": ("fat loss", "weight loss", "calorie", "deficit", "cutting", "diet"),
    "carbs": ("carb", "sugar", "glycogen", "fiber", "fibre"),
    "training": ("hypertrophy", "rep range", "reps", "sets", "training volume", "failure", "rir", "progressive overload"),
    "recovery": ("recovery", "soreness", "rest day", "deload"),
    "supplements": ("supplement", "ashwagandha", "beta-alanine", "bcaa", "multivitamin"),
    "hydration": ("hydration", "electrolyte", "sodium", "water intake"),
    "fasting": ("fasting", "intermittent", "meal timing", "breakfast"),
}


def subject_tokens(text):
    """The subjects a topic or title touches, as canonical group names."""
    low = str(text or "").lower()
    return {name for name, words in SUBJECT_GROUPS.items() if any(w in low for w in words)}
