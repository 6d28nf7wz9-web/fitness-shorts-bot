"""Turn a generated long-form script into the queue file the pipeline expects.

`long_form_script_generator.py` produces the script for one topic; the rest of the
long-form pipeline (voice, timing, assembly) reads a `queue/L0xx.json` item. This
wraps one into the other so a topic can be chosen on purpose instead of drawn
from the queue.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

HASHTAGS = [
    "fatloss", "hunger", "nutrition", "protein", "fiber",
    "caloriedeficit", "fitnessscience", "gymadvice",
]

DISCLAIMER = (
    "General fitness information, not medical advice. Consult a qualified "
    "professional if you have a health concern."
)


def main() -> None:
    source = Path("output/long/generated.json")
    script = json.loads(source.read_text(encoding="utf-8"))
    raw_sections = script.get("sections") or []
    if not raw_sections:
        raise SystemExit("The generated script has no sections.")

    # The generator calls the b-roll list "b_roll_keywords"; the long-form
    # pipeline (long_transcribe, then the clips) reads "keywords". Normalise
    # here so the shared pipeline keeps its own field names.
    sections = []
    for index, raw in enumerate(raw_sections, start=1):
        keywords = raw.get("keywords") or raw.get("b_roll_keywords") or []
        if not keywords:
            raise SystemExit(f"Section {index} has no b-roll keywords.")
        sections.append({
            "heading": raw.get("heading", ""),
            "keywords": list(keywords),
            "narration": raw.get("narration", ""),
        })

    topic = os.environ.get("LONG_TOPIC", "").strip() or script.get("title", "")
    raw_id = os.environ.get("LONG_QUEUE_ID", "L020").strip()
    qid = raw_id if raw_id.startswith("L") else f"L{int(raw_id):03d}"

    title = script.get("title") or topic
    description = script.get("description") or ""
    if not description:
        description = (
            f"{title}\n\n"
            + " ".join(f"#{tag}" for tag in HASHTAGS)
            + f"\n\n{DISCLAIMER}"
        )

    item = {
        "id": qid,
        "topic": topic,
        "title": title,
        "description": description,
        "hashtags": script.get("hashtags") or HASHTAGS,
        "sections": sections,
        "status": "waiting_for_recording",
    }

    queue = Path("queue")
    queue.mkdir(exist_ok=True)
    path = queue / f"{qid}.json"
    path.write_text(json.dumps(item, ensure_ascii=False, indent=1), encoding="utf-8")

    Path("output").mkdir(exist_ok=True)
    Path("output/long_id.txt").write_text(qid, encoding="utf-8")

    words = len(" ".join(s.get("narration", "") for s in sections).split())
    print(f"Queued {qid}: {title}")
    print(f"{len(sections)} sections, {words} spoken words")


if __name__ == "__main__":
    main()
