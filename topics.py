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

    # One group per comparison pair. The groups above are broad themes and two
    # thirds of the pairs matched none of them, so a pair could air and come
    # back the next day: cold against hot water was published on 2026-12-11 and
    # handed to the writer again on 2026-12-12 because "cold water" was not a
    # subject in this table at all. These groups are the pair's own distinguishing
    # words, not the theme, so they stay narrow enough not to skip unrelated
    # pairs: "cardio" alone would tie HIIT to the weights-and-cardio ordering.
    "morning_vs_evening": ("morning training", "evening training", "time of day"),
    "free_weights_vs_machines": ("free weight", "barbell", "dumbbell", "machine"),
    "cold_vs_hot_water": (
        "cold water", "hot water", "ice bath", "cold bath", "hot bath",
        "cold plunge", "water immersion", "sauna",
    ),
    "hiit_vs_steady_cardio": (
        "hiit", "high-intensity interval", "interval training", "steady cardio",
        "steady-state cardio", "moderate cardio",
    ),
    "weights_vs_cardio_order": (
        "weights before cardio", "cardio before weights", "cardio and weights",
        "weights and cardio",
    ),
    "heavy_vs_light_bfr": (
        "blood-flow restriction", "blood flow restriction", "occlusion training", "bfr",
    ),
    "low_fat_vs_low_carb": ("low-fat", "low fat", "low-carb", "low carb"),
    "whey_vs_plant_protein": ("whey", "plant protein", "pea protein", "soy protein"),
    "protein_spread": (
        "protein spread", "protein distribution", "protein per meal", "protein timing",
    ),
    "rep_speed": ("fast rep", "slow rep", "rep tempo", "lifting tempo"),
    "training_to_failure": ("to failure", "stopping short", "reps in reserve"),
    "supersets_vs_straight_sets": ("superset", "straight set"),
    "set_count": ("one set", "single set", "three sets", "set volume"),
    "heavy_vs_light_loads": ("heavy load", "light load", "heavy weight", "light weight"),
    "sleep_extension": ("sleep extension", "sleeping more", "six hours", "sleep duration"),
    "stretching_vs_foam_rolling": ("stretching", "foam roll", "mobility work"),
    "fasted_vs_fed": ("fasted", "fed training", "fed state"),
}


def subject_tokens(text):
    """The subjects a topic or title touches, as canonical group names."""
    low = str(text or "").lower()
    return {name for name, words in SUBJECT_GROUPS.items() if any(w in low for w in words)}
