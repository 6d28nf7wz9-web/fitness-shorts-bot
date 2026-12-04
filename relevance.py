"""Scene-aware relevance scoring for fitness and nutrition stock footage."""

import re

TRAINING = {
    "gym", "workout", "exercise", "fitness", "training", "weight",
    "weights", "weightlifting", "lifting", "dumbbell", "barbell",
    "kettlebell", "squat", "deadlift", "pushup", "pullup", "plank",
    "cardio", "treadmill", "running", "runner", "jogging", "cycling",
    "swimming", "yoga", "stretching", "muscle", "bodybuilding",
    "bodybuilder", "athlete", "sport", "crossfit", "boxing", "abs",
    "biceps", "trainer", "calisthenics", "powerlifting", "strength",
    "warmup", "pilates", "aerobic", "lat", "pulldown", "bench",
    "press", "rowing", "row", "lunge", "lunges", "glute", "shoulder",
    "chest", "triceps", "curl", "curls"
}

FOOD = {
    "food", "meal", "healthy", "nutrition", "diet", "protein",
    "chicken", "egg", "salad", "vegetable", "fruit", "rice",
    "oats", "oatmeal", "breakfast", "lunch", "dinner", "cooking",
    "cook", "kitchen", "fish", "salmon", "meat", "beef", "steak",
    "nuts", "avocado", "smoothie", "yogurt", "grilled", "recipe",
    "eating", "ingredients", "organic", "vegan", "tuna", "beans",
    "lentils", "potato", "banana", "apple", "berries", "broccoli",
    "tomato", "juice", "snack", "vegetables", "fruits", "spinach",
    "carrot", "cheese", "milk", "mealprep"
}

WEAK = {
    "walking", "walk", "hiking", "sleep", "sleeping", "bed",
    "resting", "recovery", "water", "bottle", "scale",
    "measuring", "steps", "stairs"
}

HEALTH_CONTEXT = {
    "fitness", "health", "healthy", "sport", "exercise", "workout",
    "training", "wellness", "lifestyle", "active", "athlete",
    "gym", "diet", "nutrition", "food", "meal"
}

FILLER = {
    "person", "people", "man", "woman", "men", "women",
    "looking", "close", "slow", "motion", "view", "outdoors",
    "outdoor", "with", "and", "the", "front", "back", "side",
    "top", "young", "happy", "friends", "group", "someone",
    "his", "her", "for", "from", "into", "over", "one",
    "doing", "using", "showing", "video", "footage", "clip",
    "professional", "indoors"
}

GENERIC = {
    "gym", "workout", "fitness", "training", "exercise",
    "healthy", "health", "food", "meal", "nutrition", "diet",
    "sport", "person", "people", "weight", "weights", "body",
    # Demographic, posture, and motion descriptors are not proof that a
    # clip depicts the actual subject (e.g. a bird tagged "male" or "sitting").
    "athlete", "male", "female", "sitting", "standing",
    "thoughtfully", "stressed", "preparing", "holding",
    "locker", "room", "running", "swimming"
}

# Incidental scene-setting words can appear in unrelated stock metadata
# (e.g. "night view" on a castle returned for "kitchen counter night").
# They must not independently establish a scene match.
LOW_SIGNAL = {
    "night", "nighttime", "day", "daytime", "evening", "morning",
    "late", "early", "counter", "countertop", "closeup", "calendar",
    "label", "container", "view", "lighting", "light", "dark", "bright",
    "indoors", "outdoors", "background", "room", "setting"
}

# Some single-word topics are genuinely distinctive enough to stand alone.
HIGH_CONFIDENCE_SINGLE = {
    "steroid", "testosterone", "fertility", "sperm", "hormone",
    "anabolic", "creatine", "insulin", "cortisol", "estrogen",
    "progesterone", "diabetes", "glucose", "thyroid", "ovulation",
    "menopause", "spermatogenesis", "hypogonadism", "myostatin",
    "mitochondria", "glycogen", "leucine"
}

TRAINING_FALLBACKS = [
    "gym workout", "weight training", "fitness training"
]

FOOD_FALLBACKS = [
    "healthy food", "cooking healthy meal", "meal prep"
]


def norm(word):
    word = word.lower()
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def words_of(text):
    return {norm(w) for w in re.findall(r"[a-z]+", str(text).lower())}


_TRAIN = {norm(w) for w in TRAINING}
_FOOD = {norm(w) for w in FOOD}
_STRONG = _TRAIN | _FOOD
_WEAK = {norm(w) for w in WEAK}
_CONTEXT = {norm(w) for w in HEALTH_CONTEXT}
_FILLER = {norm(w) for w in FILLER}
_GENERIC = {norm(w) for w in GENERIC}
_LOW_SIGNAL = {norm(w) for w in LOW_SIGNAL}
_HIGH_CONFIDENCE_SINGLE = {norm(w) for w in HIGH_CONFIDENCE_SINGLE}


def hit_words(hit):
    slug = str(hit.get("pageURL", "")).rstrip("/").split("/")[-1]
    return words_of(f"{hit.get('tags', '')} {slug}")


def keyword_words(keyword):
    return words_of(keyword) - _FILLER


def scene_terms(keyword, context=""):
    terms = (words_of(keyword) | words_of(context)) - _FILLER
    specific = terms - _GENERIC

    # If no distinctive term exists, retain the original terms
    # rather than making matching impossible.
    return specific if specific else terms


def keyword_is_relevant(text, context=""):
    """Validate authored stock queries using the scene meaning as supporting context."""
    w = keyword_words(text)
    context_words = words_of(context)

    if w & _STRONG:
        return True

    # Keep a specific scientific search when the narration or visual
    # instruction is explicitly about that same subject. These terms are
    # deliberately high-confidence (e.g. testosterone, insulin, cortisol),
    # unlike generic words such as "medical" or "diagram".
    if (w & _HIGH_CONFIDENCE_SINGLE) & context_words:
        return True

    if w & _WEAK and ((w & _CONTEXT) or (context_words & _CONTEXT)):
        return True

    # Allow specific scene queries when narration/visuals establish fitness context.
    if (w & _WEAK) and (context_words & (_STRONG | _CONTEXT)):
        return True

    phrases = [
        "muscle gain", "muscle growth", "fat loss", "weight loss",
        "calorie deficit", "strength training", "weight training",
        "resistance training", "meal prep", "high protein",
        "protein rich", "healthy eating", "body composition",
        "personal trainer"
    ]

    return any(p in str(text).lower() for p in phrases)


def relevance(hit, keyword, context=""):
    """0=off-topic, 1=category match, 2=specific keyword match."""

    if gate_rejects(hit, keyword, context):
        return 0

    hw = hit_words(hit)
    query_words = keyword_words(keyword)
    ambiguous = {"bench", "press", "row", "lat", "water", "bottle", "weight"}
    query_specific = query_words - _GENERIC - _WEAK - ambiguous - _LOW_SIGNAL

    # Require multiple distinct target terms so incidental homonyms/settings
    # (e.g. "apple" on a bear clip or "night" on a castle) cannot pass as exact.
    direct_matches = hw & query_specific
    if len(direct_matches) >= 2 or direct_matches & _HIGH_CONFIDENCE_SINGLE:
        return 2

    # Use narration as supporting evidence, not as a replacement for the search query.
    context_specific = scene_terms(keyword, context) - _GENERIC - _WEAK - ambiguous - _LOW_SIGNAL
    if len(hw & context_specific) >= 2:
        return 2

    target_category = category(keyword)
    if target_category not in ("food", "training"):
        target_category = category(context)

    # A category fallback is considered sufficiently grounded only when the
    # stock metadata contains at least two distinct words from the intended
    # fitness/food category. This lets relevant generic footage keep rendering
    # when exact medical-topic footage is unavailable, without accepting a
    # single ambiguous tag (for example, "swimming" on an unrelated animal).
    if target_category == "food":
        category_matches = hw & _FOOD
    elif target_category == "training":
        category_matches = hw & _TRAIN
    else:
        category_matches = set()

    if len(category_matches) >= 2:
        return 2
    if category_matches:
        return 1

    return 0

# --- Fix 1: hard relevance gate for barbell / exercise scenes -------------
# Scenery, aerial and ocean footage must never illustrate a lifting sentence,
# even when its tags also contain a generic word such as "sport" or "fitness".
SCENERY_BLOCKLIST = {
    "landscape", "mountain", "mountains", "ocean", "sea", "wave", "waves",
    "surf", "surfing", "surfer", "beach", "shore", "coast", "drone",
    "aerial", "sunset", "sunrise", "city", "cityscape", "traffic", "nature",
    "road", "highway", "skyline", "forest", "lake", "island", "travel",
}

# Exercise noun -> concrete search query (visible object + action).
EXERCISE_QUERIES = {
    "romanian deadlift": "barbell romanian deadlift gym",
    "deadlift": "barbell deadlift gym",
    "squat": "barbell squat gym",
    "bench": "barbell bench press gym",
    "overhead press": "barbell overhead press gym",
    "pullup": "pull up bar gym",
    "pushup": "push up exercise floor",
    "lunge": "dumbbell lunge gym",
    "barbell row": "barbell row gym",
    "hip hinge": "barbell deadlift gym",
    "barbell": "barbell lifting gym",
}

# A clip for a lifting scene must show at least one of these in its metadata.
LIFT_PROOF = {
    "barbell", "deadlift", "weightlifting", "powerlifting", "dumbbell",
    "kettlebell", "squat", "bench", "gym", "bodybuilding", "crossfit",
    "workout", "lifting", "weights", "weight", "barbells", "fitness",
    "exercise", "training", "strength",
}
# Finance / market / crypto / tech / screen / office footage is never a fitness
# illustration unless the scene itself names it (e.g. a scene about a fitness app).
OFFTOPIC_BLOCKLIST = {
    "bitcoin", "btc", "crypto", "cryptocurrency", "blockchain", "ethereum",
    "stock", "stocks", "market", "trading", "trader", "broker", "forex",
    "finance", "financial", "investment", "investing", "investor", "bank",
    "banking", "money", "currency", "dollar", "economy", "business",
    "businessman", "businesswoman", "corporate", "office", "meeting",
    "laptop", "computer", "keyboard", "desktop", "monitor", "screen",
    "smartphone", "cellphone", "phone", "mobile", "app", "application",
    "software", "coding", "programming", "code", "website", "internet",
    "analytics", "analysis", "dashboard", "spreadsheet", "startup",
    "technology", "tech", "digital", "cyber", "network", "server",
}
_SCENERY = {norm(w) for w in SCENERY_BLOCKLIST} | {norm(w) for w in OFFTOPIC_BLOCKLIST}
_LIFT_PROOF = {norm(w) for w in LIFT_PROOF}
_LIFT_SCENE = {norm(w) for w in (
    "deadlift", "barbell", "squat", "bench", "powerlifting", "weightlifting",
    "lunge", "pullup", "pushup", "hinge", "dumbbell", "kettlebell")}


def is_lifting_scene(keyword, context=""):
    return bool(words_of(f"{keyword} {context}") & _LIFT_SCENE)


def concrete_queries(keyword, context=""):
    """Concrete visible-noun queries for the exercise a scene names."""
    text = f"{keyword} {context}".lower()
    found = []
    for noun, query in EXERCISE_QUERIES.items():
        if re.search(r"\b" + re.escape(noun) + r"s?\b", text) and query not in found:
            found.append(query)
    return found


def _stem(word):
    for suf in ("ing", "ed"):
        if len(word) > 5 and word.endswith(suf):
            return word[: -len(suf)]
    return word


def subject_terms(keyword):
    """The scene's own subject words: its authored keyword minus generic filler.

    "athlete sleeping in bed" -> {sleep, bed}. Words like gym, workout, athlete
    and fitness describe the channel, not the scene, so they never count.
    """
    terms = words_of(keyword) - _FILLER - _GENERIC - _LOW_SIGNAL
    return {_stem(w) for w in terms if len(w) > 2}


def gate_rejects(hit, keyword, context=""):
    """True when a clip must not be used for this scene.

    1. Scenery/aerial/ocean and finance/tech/screen/office footage is rejected unless the scene itself is
       about that scenery.
    2. Lifting scenes also need a gym/lifting tag on the clip.
    3. Any scene with its own subject needs the clip metadata to mention at
       least one subject word, so a generic gym or boxing clip cannot stand in
       for "sleep" or "nighttime drink".
    """
    hw = hit_words(hit)
    scene_words = words_of(f"{keyword} {context}")
    if (hw & _SCENERY) - scene_words:
        return True
    if is_lifting_scene(keyword, context):
        if not (hw & _LIFT_PROOF):
            return True
    subject = subject_terms(keyword)
    matched = subject & {_stem(w) for w in hw}
    if subject and not matched:
        return True
    # A scene with 2+ subject words needs 2 of them on the clip, so one
    # homonym ("chart", "growth", "spike") cannot carry an unrelated clip.
    if len(subject) >= 2 and len(matched) < 2 and not is_lifting_scene(keyword, context):
        return True
    return False


def category(text):
    w = words_of(text)
    food_score = len(w & _FOOD)
    training_score = len(w & _TRAIN)

    if food_score > training_score:
        return "food"
    if training_score > food_score:
        return "training"
    return None


def fallbacks_for(text):
    target = category(text)
    if target == "food":
        return FOOD_FALLBACKS
    if target == "training":
        return TRAINING_FALLBACKS
    return TRAINING_FALLBACKS + FOOD_FALLBACKS


def popularity(hit):
    try:
        return (
            int(hit.get("downloads") or 0)
            + 3 * int(hit.get("likes") or 0)
        )
    except (TypeError, ValueError):
        return 0


# Footage is opt-in: only a scene about a concrete, physical thing may use a clip.
# Abstract subjects always get the stickman. Unsure means stickman.
_LITERAL = {_stem(norm(w)) for w in (
    "deadlift", "barbell", "squat", "bench", "dumbbell", "kettlebell", "pushup", "pullup",
    "lunge", "treadmill", "running", "jogging", "cycling", "swimming", "rowing", "plank",
    "chicken", "rice", "egg", "eggs", "salmon", "steak", "oatmeal", "banana", "avocado",
    "broccoli", "shake", "smoothie", "cooking", "kitchen", "gym", "stretching", "yoga",
    "water", "bottle", "supplement", "pill", "pills", "creatine", "powder", "scale")}
_ABSTRACT = {_stem(norm(w)) for w in (
    "sleep", "sleeping", "sedation", "rest", "recovery", "hormone", "hormones", "architecture",
    "cycle", "cycles", "adaptation", "metabolism", "inflammation", "stress", "cortisol",
    "testosterone", "growth", "science", "brain", "mind", "habit", "consistency", "energy",
    "fatigue", "focus", "mood", "health", "benefit", "benefits", "effect", "effects",
    "night", "bedtime", "versus", "myth", "truth", "research", "study", "overtraining")}


def is_literal_scene(keywords, context=""):
    if isinstance(keywords, (list, tuple)):
        keywords = " ".join(keywords).replace("|", " ")
    keywords = str(keywords).replace("|", " ")
    subject = subject_terms(keywords)
    if not subject:
        return False
    if subject & _ABSTRACT:
        return False
    # The line being spoken must be concrete too, not just the search keywords.
    if {_stem(w) for w in words_of(context)} & _ABSTRACT:
        return False
    return bool(subject & _LITERAL) or is_lifting_scene(keywords, context)
