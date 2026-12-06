"""Generate retention-focused FitFuel Shorts using channel performance memory."""

import json
import os
import re
import time
from collections import defaultdict

from google import genai
from google.genai import types

try:
    from topics import all_used, too_similar
except ImportError:
    def all_used():
        out = []

        for name in ("used_topics.json", "used_long_topics.json"):
            try:
                with open(name, encoding="utf-8") as f:
                    data = json.load(f)

                if isinstance(data, list):
                    out.extend(str(x) for x in data)

            except (OSError, json.JSONDecodeError):
                pass

        return out

    def too_similar(topic, used):
        words = set(re.findall(r"[a-z0-9]+", topic.lower()))

        for old in used:
            old_words = set(
                re.findall(r"[a-z0-9]+", str(old).lower())
            )

            if topic.strip().lower() == str(old).strip().lower():
                return True

            if (
                len(words) >= 3
                and len(words & old_words) / len(words) >= 0.8
            ):
                return True

        return False


try:
    from relevance import keyword_is_relevant, fallbacks_for

except ImportError:
    def keyword_is_relevant(text):
        return True

    def fallbacks_for(text):
        return [
            "gym workout",
            "weight training",
            "healthy food",
            "cooking healthy meal",
            "meal prep",
        ]


def get_model_candidates():
    """Build a de-duplicated primary + fallback model list.

    Override the fallback order with GEMINI_FALLBACK_MODELS,
    a comma-separated list of model IDs available to your API key.
    """
    primary = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.8-flash"
    ).strip()

    configured = os.getenv(
        "GEMINI_FALLBACK_MODELS",
        ""
    ).strip()

    if configured:
        fallbacks = [
            item.strip()
            for item in configured.split(",")
            if item.strip()
        ]
    else:
        fallbacks = [
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash-lite",
        ]

    candidates = []

    for model in [primary, *fallbacks]:
        if model and model not in candidates:
            candidates.append(model)

    return candidates


MEMORY_FILE = "performance_memory.json"

# Bound generation latency so a transient API stall cannot consume an entire runner.
def _positive_int_env(name, default):
    try:
        value = int(os.getenv(name, str(default)))
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


GEMINI_REQUEST_TIMEOUT_MS = _positive_int_env("GEMINI_REQUEST_TIMEOUT_MS", 45000)
GEMINI_MAX_MODELS = _positive_int_env("GEMINI_MAX_MODELS", 3)
GEMINI_MAX_GENERATION_ATTEMPTS = _positive_int_env("GEMINI_MAX_GENERATION_ATTEMPTS", 3)

from series_engine import next_episode, SERIES as SERIES_PLAN
from topic_intelligence import recommend_topics, hook_learning

SERIES = list(SERIES_PLAN)

BANNED = [
    "fat burner",
    "fat-burner",
    "detox",
    "guaranteed results",
    "guaranteed cure",
    "guaranteed recovery",
    "guaranteed fat loss",
    "guaranteed muscle growth",
    "spot reduc",
    "miracle",
    "overnight",
    "in 7 days",
    "in a week",
]

DISCLAIMER = (
    "General fitness information, not medical advice. "
    "Consult a qualified professional if you have a health concern."
)


STARTER_MEMORY = {
    "version": 1,
    "source": "Initial channel analytics shared by owner; topic-level summary",
    "baseline": {
        "total_views": 7248,
        "watch_hours": 13.86,
        "subscribers": 60,
        "impressions": 7454,
        "ctr_percent": 2.07,
        "viewed_vs_swiped_percent": 38.2,
        "average_percentage_viewed": 31,
    },
    "topic_signals": [
        {
            "topic": "NEAT and daily movement",
            "category": "fat_loss_habits",
            "signal": "strong_views_and_subscribers",
            "confidence": "medium",
        },
        {
            "topic": "hunger, hormones and satiety",
            "category": "nutrition_and_hunger",
            "signal": "strong_views",
            "confidence": "medium",
        },
        {
            "topic": "muscle building methods and muscle growth",
            "category": "muscle_building",
            "signal": "strong_views_and_subscribers",
            "confidence": "medium",
        },
        {
            "topic": "eating late at night and fat gain",
            "category": "fat_loss_myths",
            "signal": "strong_views_and_subscribers",
            "confidence": "medium",
        },
        {
            "topic": "water and hydration for training",
            "category": "training_recovery",
            "signal": "strong_views_and_good_ctr",
            "confidence": "medium",
        },
        {
            "topic": "loaded stretch and exercise technique",
            "category": "exercise_technique",
            "signal": "good_ctr_and_subscribers",
            "confidence": "low",
        },
    ],
    "avoid_overusing": [
        "generic gym motivation",
        "generic workout footage",
        "repeated muscle growth myths",
    ],
    "learning_note": (
        "Update this file with per-video analytics "
        "as more reliable data becomes available."
    ),
}


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    except (OSError, json.JSONDecodeError):
        return default


def save_json(path, data):
    folder = os.path.dirname(path)

    if folder:
        os.makedirs(folder, exist_ok=True)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_used():
    data = load_json("used_topics.json", [])

    return data if isinstance(data, list) else []


def mark_used(topic):
    """Called by upload.py after a successful upload."""

    used = load_used()

    if topic and topic not in used:
        used.append(topic)

    save_json("used_topics.json", used)


def load_trends():
    data = load_json("output/trends.json", [])

    if not isinstance(data, list):
        return []

    return [
        trend
        for trend in data
        if isinstance(trend, dict) and trend.get("topic")
    ]


def load_performance_memory():
    memory = load_json(MEMORY_FILE, None)

    if not isinstance(memory, dict):
        memory = json.loads(json.dumps(STARTER_MEMORY))
        save_json(MEMORY_FILE, memory)

    for key, value in STARTER_MEMORY.items():
        if key not in memory:
            memory[key] = value

    return memory


def choose_content_type(used, memory):
    """Rotate formats while gently prioritizing proven topic categories."""

    counts = defaultdict(int)

    used_text = " ".join(
        str(topic).lower() for topic in used[-30:]
    )

    for item in memory.get("topic_signals", []):
        category = item.get("category")

        if category:
            counts[category] += 1

    preferred = [
        "a practical muscle-building technique with one clear action",
        "a fat-loss habit or myth explained with a concrete example",
        "a nutrition idea that helps control hunger or improve protein intake",
        "an exercise technique correction viewers can try immediately",
        "a recovery or training-performance habit with a clear payoff",
        "a realistic food comparison or high-protein meal idea",
    ]

    index = len(used) % len(preferred)
    selected = preferred[index]

    if "muscle" in used_text and "fat loss" not in used_text:
        selected = preferred[(index + 1) % len(preferred)]

    return selected


def choose_series(used):
    """Select the next planned episode based only on successful uploads."""
    return next_episode()


def performance_context(memory):
    baseline = memory.get("baseline", {})
    signals = memory.get("topic_signals", [])
    lines = []

    for item in signals[:10]:
        lines.append(
            f"- Topic: {item.get('topic', 'unknown')}; "
            f"category: {item.get('category', 'general')}; "
            f"observed signal: {item.get('signal', 'unrated')}; "
            f"confidence: {item.get('confidence', 'low')}"
        )

    baseline_text = (
        f"Channel baseline: "
        f"{baseline.get('viewed_vs_swiped_percent', 'unknown')}% "
        f"viewed vs swiped; "
        f"{baseline.get('average_percentage_viewed', 'unknown')}% "
        f"average percentage viewed. "
        "Treat these as channel-level baselines, not targets guaranteed for every Short."
    )

    series_insights = memory.get("series_insights", [])
    reliable_series = [
        item for item in series_insights
        if isinstance(item, dict) and int(item.get("videos", 0) or 0) >= 2
    ]
    if reliable_series:
        lines.append("Recurring-series performance (minimum 2 measured videos; descriptive, not causal):")
        for item in reliable_series[:4]:
            lines.append(
                f"- {item.get('series')}: {item.get('videos')} videos; "
                f"{item.get('avg_view_percentage')}% average viewed; "
                f"{item.get('avg_engaged_views_per_video')} average engaged views; "
                f"{item.get('subscribers_gained')} subscribers gained."
            )

    topic_insights = memory.get("topic_insights", [])
    reliable_topics = [
        item for item in topic_insights
        if isinstance(item, dict) and int(item.get("videos", 0) or 0) >= 2
    ]
    if reliable_topics:
        ranked_topics = sorted(
            reliable_topics,
            key=lambda item: (
                item.get("avg_view_percentage", 0),
                item.get("avg_engaged_views_per_video", 0),
            ),
            reverse=True,
        )
        lines.append(
            "Topic-level patterns (only topics with at least 2 measured videos; "
            "descriptive, small-sample evidence—not causal):"
        )
        for item in ranked_topics[:5]:
            lines.append(
                f"- {item.get('topic')}: {item.get('videos')} videos; "
                f"{item.get('avg_view_percentage')}% average viewed; "
                f"{item.get('avg_engaged_views_per_video')} average engaged views per video."
            )

    # First-week metrics make new Shorts comparable at the same age.
    first_week = memory.get("first_week_analytics", {}).get("videos", {})
    if isinstance(first_week, dict) and first_week:
        uploads = memory.get("video_performance", [])
        metadata = {
            item.get("video_id"): item
            for item in uploads
            if isinstance(item, dict) and item.get("video_id")
        }
        completed = [
            (video_id, stats) for video_id, stats in first_week.items()
            if stats.get("first_7_days_complete")
        ]
        completed.sort(
            key=lambda pair: (
                pair[1].get("average_view_percentage_first_7_days", 0),
                pair[1].get("engaged_views_first_7_days", 0),
            ),
            reverse=True,
        )
        if completed:
            lines.append(
                "Comparable first-seven-day results (only complete windows; "
                "compare hook/topic patterns, not causation):"
            )
            for video_id, stats in completed[:5]:
                item = metadata.get(video_id, {})
                lines.append(
                    f"- {item.get('topic') or item.get('title') or video_id}: "
                    f"{stats.get('views_first_7_days', 0)} views and "
                    f"{stats.get('engaged_views_first_7_days', 0)} engaged views "
                    f"in the first 7 days; "
                    f"{stats.get('average_view_percentage_first_7_days', 0)}% average viewed. "
                    f"Hook: {item.get('hook', 'not recorded')}"
                )

    first_week_topics = memory.get("first_week_topic_insights", [])
    comparable_topics = [
        item for item in first_week_topics
        if isinstance(item, dict) and int(item.get("videos", 0) or 0) >= 2
    ]
    if comparable_topics:
        comparable_topics.sort(
            key=lambda item: (
                item.get("avg_view_percentage_first_7_days", 0),
                item.get("avg_engaged_views_first_7_days", 0),
            ),
            reverse=True,
        )
        lines.append("Topic patterns from complete first-seven-day windows (minimum 2 videos):")
        for item in comparable_topics[:5]:
            lines.append(
                f"- {item.get('topic')}: {item.get('videos')} videos; "
                f"{item.get('avg_view_percentage_first_7_days')}% average viewed; "
                f"{item.get('avg_engaged_views_first_7_days')} average engaged views."
            )

    # Rank mature uploads with a balanced score instead of letting one
    # unusually high retention percentage (often from very few views) dominate.
    videos = memory.get("analytics", {}).get("videos", {})
    if isinstance(videos, dict) and videos:
        from datetime import date
        import math

        uploads = memory.get("video_performance", [])
        metadata = {
            str(item.get("video_id")): item
            for item in uploads
            if isinstance(item, dict) and item.get("video_id")
        }
        report_end = memory.get("analytics", {}).get("period_end")
        try:
            report_day = date.fromisoformat(str(report_end))
        except ValueError:
            report_day = None

        eligible = []
        for video_id, stats in videos.items():
            item = metadata.get(str(video_id), {})
            try:
                upload_day = date.fromisoformat(str(item.get("uploaded_at", ""))[:10])
            except ValueError:
                continue
            if report_day is None or (report_day - upload_day).days < 7:
                continue
            views = max(0, int(stats.get("views", 0) or 0))
            engaged = max(0, int(stats.get("engaged_views", 0) or 0))
            if views <= 0:
                continue
            eligible.append((str(video_id), stats, item, views, engaged))

        if eligible:
            max_views = max(row[3] for row in eligible)
            ranked = []
            for video_id, stats, item, views, engaged in eligible:
                retention = min(max(float(stats.get("average_view_percentage", 0) or 0), 0), 150) / 150
                engagement_rate = min(engaged / views, 1.0)
                reach = math.log1p(views) / math.log1p(max_views) if max_views else 0
                subscriber_rate = min(
                    max(0, int(stats.get("subscribers_gained", 0) or 0)) / views * 100,
                    1.0,
                )
                score = (
                    0.35 * retention
                    + 0.30 * engagement_rate
                    + 0.25 * reach
                    + 0.10 * subscriber_rate
                )
                ranked.append((score, video_id, stats, item))

            ranked.sort(key=lambda row: row[0], reverse=True)
            lines.append(
                "Mature video examples (at least 7 days old at report end), "
                "ranked by a balanced signal: retention 35%, engaged-view rate 30%, "
                "reach 25%, subscriber conversion 10%. Directional, not causal:"
            )
            for score, video_id, stats, item in ranked[:5]:
                lines.append(
                    f"- {item.get('topic') or item.get('title') or video_id}: "
                    f"{stats.get('views', 0)} views, "
                    f"{stats.get('engaged_views', 0)} engaged views, "
                    f"{stats.get('average_view_percentage', 0)}% average viewed, "
                    f"{stats.get('average_view_duration_seconds', 0)}s average duration, "
                    f"{stats.get('subscribers_gained', 0)} subscribers gained; "
                    f"learning score {score:.3f}. "
                    f"Opening hook: {item.get('hook', 'not recorded')}"
                )
            lines.append(
                "Study the strongest hooks for specificity and payoff; never copy wording. "
                "Do not treat this score as a YouTube ranking factor."
            )
        else:
            lines.append(
                "No mature video examples available yet: wait for uploads to reach "
                "7 days and retain their upload dates before ranking performance."
            )

    # Use only mature, adequately sampled videos to guide the next topic and hook.
    recommendations = recommend_topics(memory, used=all_used(), trends=load_trends(), limit=5)
    if recommendations:
        lines.append(
            "Analytics-driven topic shortlist (directional; use a fresh angle, "
            "and keep the assigned series relevant):"
        )
        for item in recommendations:
            lines.append(
                f"- {item['topic']} [{item['category']}; score {item['score']}; "
                f"{item['evidence_videos']} mature videos; {item['evidence']}]"
            )

    hook_examples = hook_learning(memory, limit=4)
    if hook_examples:
        lines.append(
            "Measured opening-hook examples (learn the mechanism, never copy wording):"
        )
        for item in hook_examples:
            lines.append(
                f"- Pattern: {item['pattern']}; topic: {item['topic']}; "
                f"{item['views']} views; {item['retention']}% average viewed; "
                f"example: {item['hook']}"
            )
    else:
        lines.append(
            "No adequately sampled mature hooks yet; prioritize clear, specific "
            "viewer problems and test distinct hook mechanisms."
        )

    if lines:
        return baseline_text + chr(10) + "Performance evidence (soft guidance only):" + chr(10) + chr(10).join(lines)
    return baseline_text

def build_prompt(content_type, used, trends, memory, research, series=None):
    series = series or SERIES[len(used) % len(SERIES)]
    recent = (
        ", ".join(str(topic) for topic in used[-25:])
        if used
        else "none yet"
    )

    trend_block = ""

    if trends:
        lines = "\n".join(
            f"- {trend.get('topic')} "
            f"(safe angle: {trend.get('safe_angle', '')})"
            for trend in trends[:5]
        )

        trend_block = (
            "\nPotential timely topics "
            "(use only if relevant and evidence-based):\n"
            f"{lines}\n"
        )

    research_block = chr(10).join(
        f"- PMID {p['pmid']} | {p.get('title', '')} | {p.get('journal', '')} ({p.get('year', '')}) | DOI: {p.get('doi') or 'none'} | Abstract: {str(p.get('abstract', '')).strip()[:420]}"
        for p in research[:4]
    ) or "No PubMed records retrieved. Use conservative established guidance only and return sources=[]; never fabricate citations."

    return f'''
You are the short-form video scriptwriter for FitFuel,
a practical fitness channel about building muscle and losing fat.

Your job is to make viewers STOP scrolling,
understand one useful idea instantly,
and stay until the payoff.

TODAY'S SERIES: {series}
Approved series names: {', '.join(SERIES)}. Use the assigned series exactly.
TODAY'S ANGLE: {content_type}

CHANNEL PERFORMANCE LEARNING:

{performance_context(memory)}

Use performance clues to choose a promising angle,
but do not repeat a successful topic word-for-word.
Balance proven themes with fresh useful ideas.
Optimize for viewer satisfaction and clarity, not clickbait.

{trend_block}

Recently used topics (avoid repeating or closely copying):
{recent}

SCIENTIFIC SOURCES FROM PUBMED (verified records):
{research_block}
Use only these papers as evidence. Claims must not exceed their abstracts. Never invent statistics, PMIDs, DOIs, authors, or journals. Include 1-4 supplied PMIDs supporting the main claims in sources; if none, use [].

Return ONLY valid JSON with exactly these keys:

{{
  "series": "one exact FitFuel series name from the approved list",
  "topic": "unique 3-6 word label",
  "title": "clear, curiosity-driven title, maximum 60 characters",
  "description": "one or two concise sentences",
  "hashtags": ["4 to 6 relevant hashtags without #"],\n  "sources": ["PubMed PMID from supplied list"],
  "scenes": [
    {{"narration": "one complete spoken sentence", "visual_title": "short slide headline", "visual_subtitle": "3-6 word takeaway", "visual_type": "one supported science visual type", "visual_instruction": "specific anatomical or physiological scene with objects, movement, and labels", "anatomy_focus": "optional anatomy focus from the vocabulary below, or null", "keyword": "filmable search 1 | filmable search 2 | filmable search 3"}}
  ]
}}

RETENTION STRUCTURE - follow this order:

1) HOOK (first 1-2 seconds) - name the wrong assumption, then overturn it:
5-11 spoken words.
The hook is not new information, it is a correction. State what the viewer already
believes, in their words, and knock it down in the same breath. The shape to copy
is "your finger on a hot pan, and the pain is not from the heat itself": they
think the heat hurts them, and it does not, and they need a beat to resolve it.
Every candidate hook must name a specific wrong assumption like that one. A true
fact that only adds information ("your brain never powers down") is not a hook
and scores badly.
It must come from ordinary life, the human body, or physics, with no fitness
context at all, and must not name the video's own subject.
The hook MUST NOT mention exercise, training, the gym, muscles, reps, sets,
food, diet, calories, protein or fat loss.
Choose ONE mechanism and rotate it across uploads: a surprising body fact, a
small everyday physics question, or a contrast the viewer has noticed.
Do not reuse the same opening structure in consecutive Shorts.
Use the strongest measured hooks as inspiration for specificity, never copy wording.
No greeting, channel name, setup, or generic openings.

2) PIVOT (scene 2) - the SAME mechanism, now inside the trained body:
One spoken sentence. The cause in the hook must be the cause in the training
point: if the fact is that X does Y, the pivot is Y happening in a muscle under
load. Reuse the hook's own words for the mechanism so the viewer hears "oh, so
that is why", not "and now something else".
Wrong: a fact about brain activity, a pivot about muscle repair, then a topic
about concussion. That is three subjects and the chain does not hold.
Right: a fact about how heat leaves skin fast, a pivot about the same heat loss
in a muscle that has no insulation.
Do not announce the turn with "speaking of fitness" or "that brings me to".

3) PAYOFF PROMISE:
Tell viewers exactly what they will learn or fix.
Do not say "watch until the end".

4) VALUE:
Explain one main idea with a concrete example
and a simple action.
Keep each scene focused on one thought.

5) PAYOFF / LOOP:
Deliver the promised answer.
End with a short phrase that naturally echoes the opening idea.

STRICT SCRIPT RULES:

- Create 4 to 5 scenes. Every scene is exactly ONE spoken sentence and its own visual slide.\n- Each sentence must trigger a distinct slide/visual state; never leave one static diagram for multiple sentences.\n- Add visual_title (2-5 words), visual_subtitle (3-6 words), visual_type, and visual_instruction to every scene.
- visual_type must be one of: digestion_fiber, muscle_anatomy, exercise_biomechanics, protein_synthesis, energy_metabolism, hydration, recovery_sleep, food_nutrition, process.
- visual_instruction must describe the actual subject anatomy/process, what moves, where it moves, and the key visual labels; do not describe a generic title card.
- Optional anatomy_focus vocabulary: lungs, breathing, oxygen, airway, trachea, bronchi, heart, circulation, blood_flow, biceps, arm_muscle, quadriceps, knee_extension, muscle_fiber, sarcomere, contraction, spine, posture, muscle_map, muscles, anatomy. Use one exact value or null; omit it when uncertain.
- Match the illustration to the exact spoken sentence. If explaining dietary fiber, show food fiber travelling through the digestive tract and its relevant effect; if explaining an exercise, show the body position, joints, and muscles involved; if explaining a muscle, show that muscle anatomically; if explaining metabolism, show the actual energy pathway.
- Total narration: aim for 52-58 spoken words (hard limit 45-72),
  designed for roughly 20-28 seconds at a natural speaking pace.
- Count spoken words before returning JSON; stay comfortably inside the limit.
- Hook scene: 5-11 words, and about an everyday fact, not a fitness one.
- Each later scene: usually 8-17 words.
- One video = one idea. Do not cram multiple tips into one Short.
- Use "you" and everyday language.
- Be specific, energetic, and conversational.
- Deliver a real answer.
- No exaggerated claims, fake urgency, unsupported statistics,
  or empty motivational lines.
- Use numbers only when reliable and useful.
- Never invent studies or statistics.
- No long intro, greeting, recap, generic like-and-subscribe,
  or spoken disclaimer. The final scene MUST include a natural topic-specific
  question mark and the exact word "follow" with a brief FitFuel invitation.
- Final scene heading: a short imperative takeaway of 2-4 words naming the one
  action ("Skip the nightcap", "Add the second set"). Never a compound of two
  ideas joined by "and", and never a label made from the narration's keywords.
- Before returning, verify: 4-5 scenes, 45-72 total narration words,
  first scene 5-11 words with no fitness or food words in it, that first scene
  correcting an assumption rather than restating the topic, scene 2 pivots
  that fact onto training, final scene has "?" and "follow", and sources are
  selected only from the supplied PMID list.
- Title must accurately match the video, include the main topic naturally, and stay within 60 characters.
- Front-load the clearest topic phrase; create curiosity through a specific viewer problem or useful payoff, never misleading clickbait.
- Make each title distinct from recent uploads; avoid generic titles such as "Build Muscle Faster" without a specific angle.
- Description: first sentence states the concrete viewer benefit; second sentence adds useful context or a natural FitFuel follow invitation. Keep it concise and relevant, with no keyword stuffing.
- Hashtags: 4-6 relevant tags.
- Cover evidence-based fitness advice and controversial topics (including anabolic steroids, TRT, hormones, and PEDs) in a balanced, educational, non-promotional way.
- Explain risks and uncertainty clearly; never provide steroid/SARM cycles, doses, sourcing, stacking, or instructions to evade medical supervision.
- Distinguish prescribed TRT for diagnosed conditions from nonmedical anabolic-steroid use; do not equate them.
- Never promote fat burners, detoxes, miracle products, extreme diets, or spot reduction.
- Never promise a result or timeframe.

VISUAL SEARCH RULES:

- Every scene needs 2-3 DIFFERENT, realistic,
  filmable stock-footage searches separated by |.
- At least one search per scene MUST contain an explicit fitness/food anchor
  such as athlete, workout, gym, muscle, exercise, protein, chicken, oats,
  cooking, meal prep, or eating; never use abstract-only search terms.
- Every search must visibly show the exact action,
  food, or equipment being discussed.
- Include concrete terms such as dumbbell, squat, barbell,
  chicken breast, eggs, rice, salad, or meal prep when relevant.
- No abstract concepts, text graphics, offices, cities,
  nature, money, crowds, or named people/brands.
- Match the footage to that scene's spoken point,
  not generic gym footage in every scene.

Return JSON only. No markdown and no extra keys.
'''


def parse_json(response_text):
    text = response_text.strip()

    text = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        text,
        flags=re.MULTILINE,
    ).strip()

    data = json.loads(text)

    if not isinstance(data, dict):
        raise ValueError("Gemini response must be a JSON object")

    return data


def repair_keywords(data):
    for scene in data.get("scenes", []):
        original = str(scene.get("keyword", ""))

        valid = []

        context = " ".join(str(scene.get(key, "")) for key in (
            "narration", "visual_title", "visual_subtitle", "visual_instruction"
        ))
        for keyword in (
            item.strip()
            for item in original.split("|")
        ):
            if (
                keyword
                and keyword_is_relevant(keyword, context)
                and keyword.lower() not in [value.lower() for value in valid]
            ):
                valid.append(keyword)

        # Search terms must be authored for this exact scene. Do not
        # infer generic category fallbacks from narration.
        # Never inject generic training/food footage terms when the scene
        # has no usable authored search target. Leaving this empty makes the
        # existing script validator reject the draft and request a repair.
        scene["keyword"] = " | ".join(valid[:3])

    return data


def validate_packaging(title, topic, description):
    """Reject weak or disconnected upload metadata before rendering/upload."""
    title = str(title or "").strip()
    topic_words = {
        word for word in re.findall(r"[a-z0-9]+", str(topic or "").lower())
        if word not in {"the", "and", "for", "with", "your", "why", "how", "what", "does", "can"}
    }
    title_words = set(re.findall(r"[a-z0-9]+", title.lower()))
    description = str(description or "").strip()

    if not title:
        return "title is empty"
    if len(title) > 60:
        return "title exceeds 60 characters"
    if "#" in title:
        return "title must not contain hashtags"
    if topic_words and not (topic_words & title_words):
        return "title must naturally include a main topic keyword"
    if len(description) < 25:
        return "description is too short to explain the viewer benefit"
    return None


# The hook opens on ordinary life, so it must not give the fitness subject away.
HOOK_FITNESS_WORDS = (
    "workout", "workouts", "training", "train", "trained", "exercise", "exercises",
    "gym", "muscle", "muscles", "protein", "rep", "reps", "sets", "diet", "diets",
    "calorie", "calories", "cardio", "lifting", "lift", "squat", "squats",
    "pushup", "pushups", "push-up", "push-ups", "dumbbell", "dumbbells",
    "barbell", "treadmill", "stretching", "fat loss", "bodybuilder",
)

# Scene 2 has to land the everyday fact on the body under training.
PIVOT_BODY_WORDS = (
    "muscle", "muscles", "body", "tissue", "cells", "fibers", "fibres", "training",
    "train", "workout", "exercise", "recovery", "strength", "energy", "fatigue",
)
PIVOT_LINK_WORDS = (
    "same", "this", "that", "here", "which", "because", "so", "exactly",
    "similar", "happens", "means",
)


# A feeling or a maybe is not a fact: "your sleep feels lighter" is an observation,
# not the "wait, how?" claim the hook has to be.
HOOK_SOFT_WORDS = (
    "feels", "feel", "seems", "seem", "may", "might", "probably", "sometimes",
    "often", "usually", "kind of", "sort of", "a bit", "tends to",
)

# The hook has to correct something the viewer already assumes. The reel that set
# the pattern: your finger on a hot pan, and the pain is not from the heat itself.
HOOK_REVERSAL_PATTERNS = (
    r"\bnot\b", r"\bisn'?t\b", r"\baren'?t\b", r"\bdoesn'?t\b", r"\bdon'?t\b",
    r"\bnever\b", r"\bnothing\b", r"\bno\b", r"\bnone\b", r"\bwrong\b",
    r"\bmyth\b", r"\bopposite\b", r"\binstead\b", r"\bexcept\b",
)

HOOK_STOPWORDS = frozenset(
    """a an and are as at be been before because but by can could did do does for
    from get gets got had has have how i if in into is it its just like make makes
    more most my of on one only or other our out over same she so some than that
    the their them then there these they this those to too up very was we were
    what when where which while who why will with would you your yours""".split()
)


def _content_words(text):
    return [
        w for w in re.findall(r"[a-z']+", str(text).lower())
        if w not in HOOK_STOPWORDS and len(w) > 3
    ]


def _subject_words(later_scenes):
    """Words the rest of the script keeps coming back to: the video's own subject."""
    seen = {}
    for scene in later_scenes:
        for word in set(_content_words(scene.get("narration", ""))):
            seen[word] = seen.get(word, 0) + 1
    return {word for word, count in seen.items() if count >= 2}


def hook_quality_problem(hook, later_scenes=()):
    """Reject a hook that restates the topic instead of surprising the viewer."""
    text = str(hook).strip().lower()
    for phrase in HOOK_SOFT_WORDS:
        if re.search(rf"\b{re.escape(phrase)}\b", text):
            return (
                f"hook states a feeling or a maybe ({phrase!r}); it must state a "
                "fact that corrects what the viewer already assumes"
            )
    has_number = bool(re.search(r"\d", text)) or any(
        re.search(rf"\b{word}\b", text)
        for word in ("twice", "double", "half", "percent")
    )
    if not has_number and not any(re.search(p, text) for p in HOOK_REVERSAL_PATTERNS):
        return (
            "hook restates the obvious; it needs a reversal like 'the pain is not "
            "from the heat' or a number the viewer did not know"
        )
    subject = _subject_words(later_scenes)
    for word in _content_words(text):
        if word in subject:
            return (
                f"hook is about the video's own subject ({word!r}); open on "
                "something outside it and pivot in scene 2"
            )
    return None


def everyday_hook_problem(scenes):
    """Structural gate: an everyday fact first, then a pivot onto training."""
    if not scenes:
        return "no scenes"
    hook = str(scenes[0].get("narration", "")).strip().lower()
    if not hook:
        return "hook is empty"
    for word in HOOK_FITNESS_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", hook):
            return (
                f"hook opens on the fitness subject ({word!r}); "
                "open on an everyday fact instead"
            )
    if len(scenes) < 2:
        return "no pivot scene"
    pivot = str(scenes[1].get("narration", "")).strip().lower()
    if not any(re.search(rf"\b{re.escape(w)}\b", pivot) for w in PIVOT_BODY_WORDS):
        return "scene 2 must pivot the everyday fact onto the body under training"
    linked = any(re.search(rf"\b{re.escape(w)}\b", pivot) for w in PIVOT_LINK_WORDS)
    if not linked and not _mechanism_overlap(hook, pivot):
        return "scene 2 must connect the everyday fact to the training idea"
    # Quality is a ranking, not a gate: see hook_quality_score.
    return None


# A correction, not just a negation: "your brain never powers down" is not one.
HOOK_CORRECTION_PATTERNS = (
    r"\bisn'?t\b", r"\baren'?t\b", r"\bdoesn'?t\b", r"\bdon'?t\b", r"\bnot\b",
    r"\bwrong\b", r"\bmyth\b", r"\bopposite\b", r"\binstead\b", r"\bexcept\b",
    r"\byou (think|assume|were told)\b", r"\bactually\b",
    # A counter-intuitive comparison is the same move: "a parked engine cools
    # faster than one idling" overturns what the viewer assumes.
    r"\bfaster than\b", r"\bslower than\b", r"\bsooner than\b", r"\bless than\b",
)


def _mechanism_overlap(hook, pivot):
    """How much of the hook's mechanism the pivot carries: 0 to 1."""
    hook_words = set(_content_words(hook))
    pivot_words = set(_content_words(pivot))
    if not hook_words or not pivot_words:
        return 0.0
    return len(hook_words & pivot_words) / len(hook_words)


def hook_quality_score(scenes):
    """How strong a script's hook is, 0-100. Used to rank, never to gate."""
    if not scenes:
        return 0
    hook = str(scenes[0].get("narration", "")).strip().lower()
    pivot = str(scenes[1].get("narration", "")).strip().lower() if len(scenes) > 1 else ""
    words = hook.split()
    score = 30
    # The one thing that makes a hook a hook: it overturns what the viewer assumes.
    if any(re.search(pattern, hook) for pattern in HOOK_CORRECTION_PATTERNS):
        score += 30
    if re.search(r"\d", hook) or any(
        re.search(rf"\b{w}\b", hook) for w in ("twice", "double", "half", "percent")
    ):
        score += 8
    if any(re.search(rf"\b{re.escape(p)}\b", hook) for p in HOOK_SOFT_WORDS):
        score -= 25
    if any(word in _subject_words(scenes[1:]) for word in _content_words(hook)):
        score -= 20
    if 6 <= len(words) <= 10:
        score += 6
    elif len(words) > 11:
        score -= 10
    # The pivot has to carry the same mechanism, or the chain breaks.
    score += int(round(25 * _mechanism_overlap(hook, pivot)))
    if len(scenes) > 2:
        title = str(scenes[-1].get("visual_title", "")).strip()
        if 0 < len(title.split()) <= 4 and " and " not in title.lower():
            score += 5
    return max(0, min(100, score))


def validate(data):
    required = (
        "series",
        "sources",
        "topic",
        "title",
        "description",
        "hashtags",
        "scenes",
    )

    for key in required:
        if key not in data:
            return f"missing key: {key}"

    if data.get("series") not in SERIES:
        return "series must be one of the four approved FitFuel series"

    if (
        not isinstance(data["scenes"], list)
        or not 4 <= len(data["scenes"]) <= 5
    ):
        return "needs 4 or 5 scenes"

    if (
        not isinstance(data["hashtags"], list)
        or not 4 <= len(data["hashtags"]) <= 6
    ):
        return "needs 4 to 6 hashtags"

    word_counts = []

    for scene in data["scenes"]:
        if not isinstance(scene, dict):
            return "invalid scene format"

        narration = str(
            scene.get("narration", "")
        ).strip()

        if not narration:
            return "empty narration"

        word_counts.append(len(narration.split()))

        keywords = [
            keyword.strip()
            for keyword in str(
                scene.get("keyword", "")
            ).split("|")
            if keyword.strip()
        ]

        if not keywords:
            return "empty keyword"

        scene_context = " ".join(str(scene.get(key, "")) for key in (
            "narration", "visual_title", "visual_subtitle", "visual_instruction"
        ))
        if not any(
            keyword_is_relevant(keyword, scene_context)
            for keyword in keywords
        ):
            return (
                "keyword not about training or food: "
                f"{scene.get('keyword')}"
            )

    if not isinstance(data.get("sources"), list):
        return "sources must be a list of PubMed PMIDs"
    known_pmids = {str(p.get("pmid")) for p in load_json("output/research_sources.json", []) if isinstance(p, dict)}
    cited = [str(p).strip() for p in data.get("sources", [])]
    if any(p not in known_pmids for p in cited):
        return "sources contains PMID not retrieved from PubMed"
    if len(cited) > 5:
        return "maximum 5 references"

    total_words = sum(word_counts)

    final_line = str(data["scenes"][-1].get("narration", "")).lower()
    if "?" not in final_line or not any(word in final_line for word in ("follow", "next episode", "next part")):
        return "final scene needs a comment question and a short follow invitation"

    if not 45 <= total_words <= 72:
        return (
            f"narration is {total_words} words "
            "(target 45-72)"
        )

    if not 5 <= word_counts[0] <= 11:
        return (
            f"hook is {word_counts[0]} words "
            "(target 5-11)"
        )

    hook_problem_text = everyday_hook_problem(data["scenes"])
    if hook_problem_text:
        return hook_problem_text

    hook = str(data["scenes"][0].get("narration", "")).strip().lower()
    weak_openers = (
        "hey guys", "hello everyone", "welcome back",
        "in this video", "today we are", "today i'm going",
        "did you know", "let's talk about",
    )
    if any(hook.startswith(opening) for opening in weak_openers):
        return "hook starts with a generic greeting/setup; lead with the viewer problem or payoff"
    if hook.endswith("?") and len(hook.split()) < 5:
        return "hook question is too short to establish a specific curiosity"

    packaging_problem = validate_packaging(data["title"], data["topic"], data["description"])
    if packaging_problem:
        return packaging_problem

    if len(str(data["topic"]).split()) < 2:
        return "topic label is too vague"

    everything = json.dumps(
        data,
        ensure_ascii=False
    ).lower()

    for bad in BANNED:
        if bad in everything:
            return f"contains banned phrase: {bad}"

    if too_similar(
        str(data["topic"]),
        all_used(),
        threshold=0.68,
    ):
        return "topic too close to one already used"

    return None


def _is_quota_exhausted(exc):
    """Detect hard account/project quota exhaustion (not a brief RPM throttle)."""
    message = str(exc).lower()
    markers = (
        "exceeded your current quota",
        "quota exceeded",
        "billing details",
        "generate_requests_per_model",
        "free_tier_requests",
    )
    return any(marker in message for marker in markers)


def _is_temporary_gemini_error(exc):
    """Return True for rate limits and temporary Gemini service failures."""
    message = str(exc).lower()
    status = (
        getattr(exc, "code", None)
        or getattr(exc, "status_code", None)
    )

    temporary_markers = (
        "503",
        "unavailable",
        "high demand",
        "429",
        "resource_exhausted",
        "rate limit",
        "500",
        "502",
        "504",
        "internal error",
        "deadline exceeded",
        "temporarily",
    )

    return (
        status in (429, 500, 502, 503, 504)
        or any(marker in message for marker in temporary_markers)
    )


def _generate_with_retry(client, model, prompt, retries=0):
    """Retry transient provider overload once, then let the caller fall back."""

    for retry in range(retries + 1):
        try:
            return client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.85,
                    response_mime_type="application/json",
                ),
            )

        except Exception as exc:
            if (
                _is_quota_exhausted(exc)
                or not _is_temporary_gemini_error(exc)
                or retry >= retries
            ):
                raise

            delay = min(3 * (2 ** retry), 6)

            print(
                f"Temporary Gemini error for {model} "
                f"(retry {retry + 1}/{retries}): "
                f"{str(exc)[:160]}"
            )

            print(
                f"Retrying this model once in {delay} seconds..."
            )

            time.sleep(delay)


def create_gemini_client(api_key):
    """Create a client with one bounded HTTP attempt per model request."""
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def generate_script():
    """Generate a validated script with automatic Gemini -> Groq -> OpenRouter failover."""
    from ai_providers import build_external_providers

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_client = create_gemini_client(gemini_key) if gemini_key else None
    gemini_models = get_model_candidates()[:GEMINI_MAX_MODELS] if gemini_client else []
    external_providers = build_external_providers()

    providers = []
    if gemini_client:
        providers.append(("Gemini", None))
    providers.extend((provider.name, provider) for provider in external_providers)

    if not providers:
        raise RuntimeError(
            "No AI provider is configured. Set GEMINI_API_KEY, GROQ_API_KEY, "
            "or OPENROUTER_API_KEY in GitHub Actions Secrets."
        )

    used = load_used()
    trends = load_trends()
    memory = load_performance_memory()

    series, episode_number, episode_topic = choose_series(used)
    content_type = episode_topic
    print(f"Video series: {series} | Episode {episode_number}", flush=True)
    print(f"Episode topic: {episode_topic}", flush=True)
    print("Using channel performance memory:", MEMORY_FILE, flush=True)

    from research_sources import research_for_topic
    print("Starting PubMed research...", flush=True)
    research_started = time.monotonic()
    research = research_for_topic(content_type)
    print(
        f"PubMed research finished in {time.monotonic() - research_started:.1f}s",
        flush=True,
    )

    prompt = build_prompt(
        content_type,
        all_used(),
        trends,
        memory,
        research,
        series,
    )

    print(
        "AI provider order:",
        " -> ".join(name for name, _ in providers),
        flush=True,
    )

    last_problem = "Unknown error"
    max_attempts = GEMINI_MAX_GENERATION_ATTEMPTS
    # Several structurally valid hooks, then the best of them. A day is never lost
    # because no candidate cleared a quality bar.
    candidates = []
    HOOK_CANDIDATES = 2
    # A second candidate is only worth waiting for briefly: past this, the first
    # valid script is the day's video.
    HOOK_CANDIDATE_BUDGET = 120.0
    first_candidate_at = None

    for attempt in range(1, max_attempts + 1):
        print(f"\nGeneration attempt {attempt}/{max_attempts}", flush=True)

        for provider_name, provider in providers:
            if (
                candidates
                and first_candidate_at is not None
                and time.monotonic() - first_candidate_at > HOOK_CANDIDATE_BUDGET
            ):
                print(
                    "Second-candidate budget spent; using the best script so far",
                    flush=True,
                )
                break
            request_started = time.monotonic()
            try:
                if provider_name == "Gemini":
                    response_text = None
                    model_errors = []
                    for model in gemini_models:
                        try:
                            print(
                                f"Requesting Gemini model {model} "
                                f"(timeout {GEMINI_REQUEST_TIMEOUT_MS / 1000:.0f}s)...",
                                flush=True,
                            )
                            response = _generate_with_retry(
                                gemini_client, model, prompt, retries=1
                            )
                            response_text = response.text
                            if not response_text:
                                raise RuntimeError("Empty Gemini response")
                            selected_model = model
                            break
                        except Exception as exc:
                            model_errors.append(f"{model}: {str(exc)[:180]}")
                            print(
                                f"Gemini model {model} failed; moving to next model: "
                                f"{str(exc)[:180]}",
                                flush=True,
                            )
                    if not response_text:
                        raise RuntimeError("; ".join(model_errors) or "No Gemini model responded")
                else:
                    print(f"Requesting {provider_name} ({provider.model})...", flush=True)
                    response = provider.generate(prompt)
                    response_text = response.text
                    selected_model = response.model

                elapsed = time.monotonic() - request_started
                print(
                    f"{provider_name}/{selected_model} responded in {elapsed:.1f}s",
                    flush=True,
                )

                data = repair_keywords(parse_json(response_text))
                problem = validate(data)
                if problem:
                    last_problem = problem
                    print(
                        f"{provider_name}: Invalid script: {problem}; trying next provider",
                        flush=True,
                    )
                    prompt += (
                        "\n\nThe previous output failed validation: "
                        f"{problem}. Generate a completely NEW script, obey every "
                        "constraint, and return JSON only."
                    )
                    continue

                total_words = sum(
                    len(scene["narration"].split()) for scene in data["scenes"]
                )
                data["episode_number"] = episode_number
                data["episode_topic"] = episode_topic
                data["ai_provider"] = provider_name
                data["ai_model"] = selected_model
                hook_score = hook_quality_score(data["scenes"])
                print(
                    f"Successfully generated and validated script using "
                    f"{provider_name}/{selected_model}; narration={total_words} words; "
                    f"hook score={hook_score}",
                    flush=True,
                )
                candidates.append((hook_score, data))
                if first_candidate_at is None:
                    first_candidate_at = time.monotonic()
                if len(candidates) >= HOOK_CANDIDATES:
                    break

            except Exception as exc:
                last_problem = str(exc)
                print(
                    f"{provider_name} failed after "
                    f"{time.monotonic() - request_started:.1f}s; "
                    f"moving to next provider: {last_problem[:240]}",
                    flush=True,
                )

        if len(candidates) >= HOOK_CANDIDATES:
            break

        if attempt < max_attempts:
            # Free-tier quota recovers in minutes, not seconds: wait longer each round.
            delay = min(10 * (3 ** (attempt - 1)), 90)
            print(
                f"All providers exhausted this attempt; retrying in {delay}s "
                f"(attempt {attempt + 1}/{max_attempts})",
                flush=True,
            )
            time.sleep(delay)

    if candidates:
        best_score, best = max(candidates, key=lambda item: item[0])
        print(
            f"Chose the best of {len(candidates)} candidates (hook score {best_score})",
            flush=True,
        )
        return best

    raise RuntimeError(
        f"No provider produced a valid FitFuel script after {max_attempts} attempts. "
        f"Last error: {last_problem[:500]}"
    )


def finalize(data):
    tags = []
    for hashtag in data["hashtags"]:
        tag = "#" + str(hashtag).strip().lstrip("#").replace(" ", "")
        if tag not in tags:
            tags.append(tag)
    if "#Shorts" not in tags:
        tags.append("#Shorts")

    from research_sources import references_block
    all_papers = load_json("output/research_sources.json", [])
    cited_pmids = {str(x) for x in data.get("sources", [])}
    cited_papers = [p for p in all_papers if str(p.get("pmid")) in cited_pmids]
    data["references"] = cited_papers
    ref_text = references_block(cited_papers)
    data["description"] = (
        f"Series: {data.get('series', 'FitFuel')}\n"
        f"{data['description'].strip()}\n\n"
        f"{' '.join(tags)}\n\n"
        f"{DISCLAIMER}\n\n"
        f"{ref_text}\n\n"
        "Educational illustrations; not medical advice."
    )
    data["title"] = data["title"].strip()[:60]
    return data


if __name__ == "__main__":
    script = finalize(generate_script())

    os.makedirs("output", exist_ok=True)

    with open(
        "output/script.json",
        "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            script,
            f,
            ensure_ascii=False,
            indent=2,
        )

    print("\nTITLE:", script["title"])
    print("TOPIC:", script["topic"])

    for i, scene in enumerate(
        script["scenes"],
        1
    ):
        print(
            f"\nScene {i} [{scene['keyword']}]\n"
            f"{scene['narration']}"
        )

    print("\nSaved to output/script.json")