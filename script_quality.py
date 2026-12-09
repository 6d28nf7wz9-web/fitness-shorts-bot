"""What a spoken narration line may not be.

Owner's rule, 2026-12-09: every Short's script is read before it publishes. Three
things kept coming back in the staged episodes, so they are rejected at
generation time instead of being caught by hand:

* a visual description read out loud ("A clogged drain beside a clean sink");
* a promise with no content ("I'll show you how protein truly impacts hunger");
* a call to action ("Follow for more").

House style also has no typographic dashes, and a video needs at least one figure
in it or it is not saying anything checkable.
"""
from __future__ import annotations

import re

DESCRIPTION_MARKERS = (
    "beside", "next to", "on the left", "on the right", "in the background",
    "in the foreground", "close up", "close-up", "image of", "photo of",
    "we see", "you see", "shows a", "showing a", "shows the", "showing the",
    "label ", "labelled", "labeled", "stickman", "diagram", "graphic",
    "cut to", "screen shows", "on screen",
)

PROMISE_OPENERS = (
    "i'll show", "i will show", "i'm going to show", "i am going to show",
    "let's look", "let us look", "we'll see", "we will see", "you'll learn",
    "you will learn", "here's what", "i'll explain", "i will explain",
    "let's find out", "let's break", "i'll break",
)

CTA_MARKERS = (
    "follow for", "follow me", "follow us", "subscribe", "like and subscribe",
    "comment below", "link in bio", "stay tuned", "hit the bell", "share this",
    "follow fitfuel", "smash that",
)

DASHES = ("\u2014", "\u2013", "\u2010", "\u2011", "\u2012", "\u2015")

# Owner's rule, 2026-12-09: never give a dose, a protocol or a "try X for a
# month" instruction. That is prescriptive advice, not a claim.
DOSE_UNIT = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|ug|g|gram|grams|iu|ml|milligram|milligrams|tablespoon|teaspoon)\b"
)
DOSE_WORDS = re.compile(
    r"\b(?:dosage|dose|protocol|cycle of|stack with)\b"
)
DOSE_ROUTINE = re.compile(
    r"\b(?:take|try|use|supplement with)\b[^.]{0,40}\b(?:each day|every day|daily|per day|for a month|"
    r"for \d+ weeks|for \w+ weeks|for \d+ days)\b"
)
DOSE_DURATION = re.compile(
    r"\bfor (?:a|one|two|three|four|six|eight|\d+)\s?(?:month|months|week|weeks)\b"
)


def dose_problems(text: str) -> list[str]:
    """A dose, a protocol or a routine instruction. Empty means it reads as a claim."""
    value = str(text or "")
    low = value.lower()
    if DOSE_UNIT.search(low):
        return ["gives a dose with a unit; state the finding, not a dose"]
    if DOSE_WORDS.search(low):
        return ["gives a dose, protocol or cycle instruction; state the finding, not a protocol"]
    if DOSE_ROUTINE.search(low) or DOSE_DURATION.search(low):
        return ["tells the viewer to do something for a set time; state the finding, not a routine"]
    return []


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or "")) if part.strip()]


def problems_for_line(line: str, index: int) -> list[str]:
    text = str(line or "")
    low = text.lower()
    found = []

    if any(dash in text for dash in DASHES):
        found.append("scene %d uses a typographic dash; use a comma or a full stop" % index)

    for marker in CTA_MARKERS:
        if marker in low:
            found.append("scene %d is a call to action (\"%s\"); end on the claim" % (index, marker))
            break

    for opener in PROMISE_OPENERS:
        if low.startswith(opener):
            found.append("scene %d promises instead of claiming (\"%s\")" % (index, opener))
            break

    for marker in DESCRIPTION_MARKERS:
        if marker in low:
            found.append("scene %d describes a picture, not something said (\"%s\")" % (index, marker.strip()))
            break

    found.extend(dose_problems(text))

    words = low.split()
    if len(words) <= 12 and words[:1] in (["a"], ["an"]) and not any(
        word.endswith("s") and len(word) > 3 for word in words
    ):
        found.append("scene %d reads as a caption rather than a spoken line" % index)

    return found


def source_problems(sources) -> list[str]:
    """A script with no cited paper has nothing behind its claims.

    Owner's rule, 2026-12-09: a claim must be supported by the cited source for
    the population the source studied. With no source cited there is nothing to
    check a claim against, so the episode cannot be cleared. Rejecting it at
    generation time is cheaper than catching it at review, and a missed slot
    costs less than an unsourced claim on a channel building trust.
    """
    cited = [str(part).strip() for part in (sources or []) if str(part).strip()]
    if not cited:
        return ["no source cited; every claim needs the paper it came from"]
    return []


def narration_problems(scenes) -> list[str]:
    """Every problem in the narration, in scene order. Empty means it can be read."""
    problems: list[str] = []
    joined = []
    for index, scene in enumerate(scenes or [], start=1):
        line = str((scene or {}).get("narration", "")).strip()
        joined.append(line)
        problems.extend(problems_for_line(line, index))
    number = re.compile(
        r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
        r"fifteen|twenty|thirty|forty|fifty|sixty|hundred|thousand|half|double|triple|"
        r"percent|per cent)\b", re.I)
    if joined and not any(number.search(line) for line in joined):
        problems.append("no scene carries a number; the video has nothing checkable in it")
    return problems
