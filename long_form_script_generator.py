"""Generate structured, faceless long-form fitness video scripts.

The generator is deliberately independent of the Shorts and publishing pipelines.
It accepts an LLM adapter so generation can be tested without network access.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Protocol


DEFAULT_WORD_COUNT = 1600
DEFAULT_SECTION_COUNT = 6
MIN_WORD_COUNT = 1400
MAX_WORD_COUNT = 1800
MIN_SECTION_COUNT = 5
MAX_SECTION_COUNT = 7

# Text models this account can still call, in the order we try them. A retired
# model returns 404 (gemini-2.5-flash did), a busy one returns 503 UNAVAILABLE,
# and a spent free-tier quota returns 429, so the generator walks the list
# instead of failing the whole build on one model. The daily Shorts build leans
# on 3.8 and 3.7 first, so a long-form draft tries the other two first and only
# spends the Shorts quota when nothing else answers.
DEFAULT_MODELS = (
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
)
TRANSIENT_MARKERS = (
    "503", "unavailable", "high demand", "429", "resource_exhausted",
    "rate limit", "500", "502", "504", "internal error", "deadline exceeded",
    "temporarily",
)


def long_form_model_candidates() -> list[str]:
    """Primary model first (LONG_FORM_MODEL), then the rest of the list."""
    primary = os.getenv("LONG_FORM_MODEL", "").strip()
    configured = os.getenv("LONG_FORM_MODELS", "").strip()
    fallbacks = (
        [item.strip() for item in configured.split(",") if item.strip()]
        if configured else list(DEFAULT_MODELS)
    )
    candidates: list[str] = []
    for model in ([primary] if primary else []) + fallbacks:
        if model and model not in candidates:
            candidates.append(model)
    return candidates


def _is_temporary(exc: Exception) -> bool:
    """Rate limits and provider overload are worth one retry; a 404 is not."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    message = str(exc).lower()
    return (
        status in (429, 500, 502, 503, 504)
        or any(marker in message for marker in TRANSIENT_MARKERS)
    )


class TextGenerator(Protocol):
    def generate(self, prompt: str) -> Any:
        """Return an LLM response containing a JSON document."""


class GeminiTextGenerator:
    """Small Gemini adapter; imported only when the CLI actually needs it."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        from google import genai

        key = api_key or os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Set GEMINI_API_KEY to generate a long-form script.")
        self.client = genai.Client(api_key=key)
        self.models = ([model] if model else []) + [
            candidate for candidate in long_form_model_candidates()
            if candidate != model
        ]
        self.model = self.models[0]

    def generate(self, prompt: str) -> str:
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=0.75,
            response_mime_type="application/json",
        )
        errors: list[str] = []

        for model in self.models:
            for attempt in range(2):
                try:
                    print(
                        f"Requesting {model} (attempt {attempt + 1}/{2})...",
                        flush=True,
                    )
                    response = self.client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=config,
                    )
                    text = getattr(response, "text", None)
                    if not isinstance(text, str) or not text.strip():
                        raise RuntimeError(
                            "The language model returned an empty response."
                        )
                    print(f"{model} responded with {len(text)} characters.", flush=True)
                    self.model = model
                    return text.strip()
                except Exception as exc:  # noqa: BLE001 - reported below
                    errors.append(f"{model}: {str(exc)[:180]}")
                    if attempt == 0 and _is_temporary(exc):
                        print(
                            f"Temporary error from {model}: {str(exc)[:160]}. "
                            "Retrying this model in 4s...",
                            flush=True,
                        )
                        time.sleep(4)
                        continue
                    print(
                        f"{model} failed; moving to the next model: {str(exc)[:160]}",
                        flush=True,
                    )
                    break

        raise RuntimeError(
            "No Gemini model produced the script: " + "; ".join(errors)
        )


def build_prompt(topic: str, word_count: int, section_count: int) -> str:
    return f"""Write an original English voiceover script for a faceless YouTube fitness video.

TOPIC: {topic}
TARGET NARRATION WORD COUNT: {word_count}
NUMBER OF BODY SECTIONS: exactly {section_count}

Return one valid JSON object only, with exactly this structure:
{{
  "topic": "{topic}",
  "hook": {{
    "narration": "A compelling opening spoken in about 15 seconds",
    "b_roll_keywords": ["specific visual search", "another visual search"]
  }},
  "sections": [
    {{
      "heading": "Clear section heading",
      "narration": "Full voiceover narration for this section.",
      "b_roll_keywords": ["specific visual search", "another visual search"]
    }}
  ],
  "outro": {{
    "narration": "A concise conclusion that asks viewers to subscribe.",
    "disclaimer": "A short, plain-language educational disclaimer."
  }}
}}

Editorial requirements:
- Write {word_count} words of spoken English narration in total, counting hook,
  all section narration, and outro narration. Do not count headings, keywords,
  or the disclaimer toward the target.
- The hook must take about 15 seconds to read (roughly 30–40 words). It must
  state the topic's central question and clearly promise what viewers will learn.
- Use exactly {section_count} sections. Each needs a useful heading, substantial
  original narration, and 3–6 concise b-roll search keywords.
- B-roll keywords must describe concrete, filmable visuals relevant to the
  sentence-level content: exercises, gym details, food preparation, everyday
  activity, or simple explanatory graphics. Avoid generic terms.
- The outro must recap the key takeaway, explicitly invite viewers to subscribe,
  and include a separate short disclaimer line in the "disclaimer" field.
- Use a natural, engaging voiceover style for a faceless educational channel.
  Explain ideas clearly, vary sentence length, and avoid filler or repetition.
- Use original wording. Do not imitate a creator, quote copyrighted scripts, or
  recycle generic template paragraphs.
- Do not make medical claims, diagnose conditions, promise cures, or claim an
  exercise or food prevents or treats disease. Do not promise guaranteed results.
- Do not pretend to be a doctor, clinician, coach, scientist, or other expert.
  Do not invent credentials, personal case studies, studies, statistics, or
  citations. Qualify uncertainty and explain that outcomes vary.
- Keep the content educational and practical. Avoid alarmist or sensational
  health claims. No fabricated first-person experience.
"""


def _response_text(response: Any) -> str:
    if isinstance(response, str):
        return response
    text = getattr(response, "text", None)
    if isinstance(text, str):
        return text
    if isinstance(response, dict):
        return json.dumps(response, ensure_ascii=False)
    raise ValueError("LLM response must be JSON text or a JSON object.")


def _parse_response(response: Any) -> dict[str, Any]:
    raw = _response_text(response).strip()
    raw = re.sub(r"^\s*```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```\s*$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Generated script must be a JSON object.")
    return data


def narration_word_count(script: dict[str, Any]) -> int:
    hook = script.get("hook", {})
    outro = script.get("outro", {})
    sections = script.get("sections", [])
    spoken = [hook.get("narration", ""), outro.get("narration", "")]
    spoken.extend(section.get("narration", "") for section in sections)
    return sum(len(re.findall(r"\b[\w’'-]+\b", str(part))) for part in spoken)


# Measured from the first rendered draft: 1370 spoken words ran 473 seconds,
# so the voice carries about 173 words a minute. The floor below is the
# eight-minute goal expressed in words, which is what actually matters; the
# ceiling leaves room for the ten-minute top of the range.
WORDS_PER_MINUTE = 173
MIN_MINUTES = 8.0
MIN_SPOKEN_WORDS = round(WORDS_PER_MINUTE * MIN_MINUTES)


def word_bounds(target_words: int) -> tuple[int, int]:
    """The narration range a script must land in for a target length.

    The floor is the eight-minute goal, not a fraction of the request: asked for
    1650 words, the model answered 1328 and then 1505, both perfectly good
    scripts that only looked short against a stricter number.
    """
    lower = max(round(target_words * 0.85), MIN_SPOKEN_WORDS)
    upper = min(MAX_WORD_COUNT, round(target_words * 1.10))
    return lower, upper


def validate_script(
    script: dict[str, Any],
    expected_sections: int = DEFAULT_SECTION_COUNT,
    target_words: int = DEFAULT_WORD_COUNT,
) -> None:
    if not isinstance(script, dict):
        raise ValueError("Script must be a JSON object.")
    if not isinstance(script.get("topic"), str) or not script["topic"].strip():
        raise ValueError("topic must be non-empty text.")

    hook = script.get("hook")
    if not isinstance(hook, dict) or not isinstance(hook.get("narration"), str):
        raise ValueError("hook.narration is required.")
    hook_words = len(hook["narration"].split())
    if not 25 <= hook_words <= 45:
        raise ValueError(f"Hook must be about 15 seconds (25–45 words); got {hook_words}.")
    if not isinstance(hook.get("b_roll_keywords"), list) or not hook["b_roll_keywords"]:
        raise ValueError("hook.b_roll_keywords must be a non-empty list.")

    sections = script.get("sections")
    if not isinstance(sections, list) or len(sections) != expected_sections:
        raise ValueError(f"Expected exactly {expected_sections} sections.")
    for index, section in enumerate(sections, start=1):
        if not isinstance(section, dict):
            raise ValueError(f"Section {index} must be an object.")
        if not isinstance(section.get("heading"), str) or not section["heading"].strip():
            raise ValueError(f"Section {index} needs a heading.")
        if not isinstance(section.get("narration"), str) or len(section["narration"].split()) < 80:
            raise ValueError(f"Section {index} needs substantial narration (at least 80 words).")
        keywords = section.get("b_roll_keywords")
        if not isinstance(keywords, list) or not 3 <= len(keywords) <= 6:
            raise ValueError(f"Section {index} needs 3–6 b_roll_keywords.")
        if not all(isinstance(item, str) and item.strip() for item in keywords):
            raise ValueError(f"Section {index} contains an empty b-roll keyword.")

    outro = script.get("outro")
    if not isinstance(outro, dict) or not isinstance(outro.get("narration"), str):
        raise ValueError("outro.narration is required.")
    if not re.search(r"\bsubscribe\b", outro["narration"], re.IGNORECASE):
        raise ValueError("The outro must explicitly ask viewers to subscribe.")
    disclaimer = outro.get("disclaimer")
    if not isinstance(disclaimer, str) or not disclaimer.strip() or len(disclaimer.split()) > 35:
        raise ValueError("outro.disclaimer must be a short line of 1–35 words.")

    total = narration_word_count(script)
    lower, upper = word_bounds(target_words)
    if not lower <= total <= upper:
        raise ValueError(
            f"Narration contains {total} words; expected {lower}–{upper} "
            f"for a {target_words}-word target."
        )

    viewer_text = " ".join(
        [hook["narration"], outro["narration"]]
        + [section["narration"] for section in sections]
    ).lower()
    unsafe_patterns = (
        r"\bcure[sd]?\b",
        r"\bguaranteed\s+(?:results|cure|recovery)\b",
        r"\b(?:diagnose|diagnoses|diagnosing)\b",
        r"\bI am (?:a|an) (?:doctor|physician|clinician|medical expert)\b",
        r"\bmy patients\b",
    )
    for pattern in unsafe_patterns:
        if re.search(pattern, viewer_text):
            raise ValueError(f"Viewer-facing narration contains a prohibited claim: {pattern}")


def build_repair_prompt(
    original_prompt: str,
    previous_answer: str,
    problem: str,
    word_count: int,
) -> str:
    """Ask for the same script again with one named defect fixed.

    Language models miss a word target by a few dozen words often enough that
    failing the whole build over it wastes the generation. One bounded repair
    pass is cheaper than a rerun and keeps every other requirement in place.
    """
    lower, upper = word_bounds(word_count)
    return f"""{original_prompt}

YOUR PREVIOUS ANSWER DID NOT PASS VALIDATION: {problem}

Here is your previous answer, verbatim:
{previous_answer}

Return the complete corrected JSON object only, with the same structure and the
same requirements as above. Fix the problem named above. Keep everything that
already worked. The spoken narration (hook, every section, and the outro) must
total between {lower} and {upper} words for a {word_count}-word target.
"""


def generate_script(
    topic: str,
    llm: TextGenerator,
    word_count: int = DEFAULT_WORD_COUNT,
    section_count: int = DEFAULT_SECTION_COUNT,
) -> dict[str, Any]:
    topic = topic.strip()
    if not topic:
        raise ValueError("Topic cannot be empty.")
    if not MIN_WORD_COUNT <= word_count <= MAX_WORD_COUNT:
        raise ValueError(f"word_count must be between {MIN_WORD_COUNT} and {MAX_WORD_COUNT}.")
    if not MIN_SECTION_COUNT <= section_count <= MAX_SECTION_COUNT:
        raise ValueError(f"section_count must be between {MIN_SECTION_COUNT} and {MAX_SECTION_COUNT}.")

    prompt = build_prompt(topic, word_count, section_count)
    raw = llm.generate(prompt)
    script = _parse_response(raw)
    # Keep the user's exact input topic authoritative rather than trusting model drift.
    script["topic"] = topic
    try:
        validate_script(script, expected_sections=section_count, target_words=word_count)
        return script
    except ValueError as first_error:
        problem = str(first_error)

    print(f"Script failed validation, asking for one repair: {problem}", flush=True)
    repaired_raw = llm.generate(
        build_repair_prompt(prompt, _response_text(raw).strip(), problem, word_count)
    )
    repaired = _parse_response(repaired_raw)
    repaired["topic"] = topic
    try:
        validate_script(repaired, expected_sections=section_count, target_words=word_count)
    except ValueError as second_error:
        raise ValueError(
            f"{second_error} (after one repair pass; first error: {problem})"
        ) from second_error
    return repaired


def main(argv: list[str] | None = None, llm: TextGenerator | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a structured, faceless long-form fitness video script."
    )
    parser.add_argument("--topic", required=True, help="Video topic or central question.")
    parser.add_argument("--output", default="output/long_form_script.json", help="JSON output path.")
    parser.add_argument("--word-count", type=int, default=DEFAULT_WORD_COUNT)
    parser.add_argument("--sections", type=int, default=DEFAULT_SECTION_COUNT)
    args = parser.parse_args(argv)

    try:
        generator = llm or GeminiTextGenerator()
        script = generate_script(
            args.topic,
            generator,
            word_count=args.word_count,
            section_count=args.sections,
        )
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(script, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(
            f"Wrote {narration_word_count(script)} narration words "
            f"across {len(script['sections'])} sections to {destination}"
        )
        return 0
    except (ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
