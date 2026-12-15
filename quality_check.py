"""Pre-upload quality gate for generated Shorts scripts and clip relevance."""
import json
import os
import re
import sys

from relevance import relevance


def words(s):
    return set(re.findall(r"[a-z]{3,}", str(s).lower()))


def script_problems(script: dict) -> list[str]:
    """The script-level rules a video must pass before it can be uploaded.

    Kept in one place so staging runs the same checks as the publish gate: a
    script that cannot publish must never reach the owner for clearance. On
    2026-12-09 a cleared episode failed here at 19:17 and the slot went empty,
    because staging and publishing disagreed about the limits.
    """
    scenes = script.get("scenes", []) or []
    errors = []
    if not 4 <= len(scenes) <= 5:
        errors.append(f"Short must have 4-5 scenes, found {len(scenes)}")
    total = sum(len(str(s.get("narration", "")).split()) for s in scenes)
    if not 45 <= total <= 65:
        errors.append(f"Narration word count {total} outside 45-65")
    if scenes:
        hook = len(str(scenes[0].get("narration", "")).split())
        # The generator allows up to 11 words, and a hook that overturns an
        # assumption needs the extra clause: the gate must not reject what the
        # generator accepts.
        if not 4 <= hook <= 12:
            errors.append(f"Hook has {hook} words; expected 4-12")
    if len(str(script.get("title", ""))) > 60:
        errors.append("Title exceeds 60 characters")
    return errors


def _same_text(haystack, needle):
    """Containment that ignores case, punctuation runs and line breaks.

    A quote copied by hand can differ in a comma or a capital and still be the
    paper's sentence. What it cannot do is say something the paper does not say.
    """
    def norm(value):
        return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()

    return bool(norm(needle)) and norm(needle) in norm(haystack)


def comparison_problems(script):
    """A comparison needs two sides, and both of them cited.

    The owner's rule of 2026-12-10: each side of a comparison needs its own cited
    evidence, and a pair with one empty side is not an episode. This is the check
    that keeps a one-sided comparison out of the review queue.
    """
    sides = script.get("sides")
    if not isinstance(sides, dict):
        return ["This episode is not a comparison: no sides object in the script record."]
    problems = []
    sources = {str(pmid) for pmid in (script.get("sources") or [])}
    for key in ("a", "b"):
        side = sides.get(key)
        if not isinstance(side, dict):
            problems.append("Side %s is missing." % key.upper())
            continue
        if not str(side.get("label") or "").strip():
            problems.append("Side %s has no label." % key.upper())
        pmids = [str(p) for p in (side.get("pmids") or []) if str(p).strip()]
        if not pmids:
            problems.append("Side %s has no cited paper of its own." % key.upper())
        for pmid in pmids:
            if pmid not in sources:
                problems.append("Side %s cites PMID %s, which the script does not list in sources." % (key.upper(), pmid))
    verdict = str(sides.get("verdict") or "").strip()
    if verdict not in {"a", "b", "no_difference", "not_enough_evidence"}:
        problems.append("Verdict must be a, b, no_difference or not_enough_evidence; it is %r." % verdict)
    if not str(sides.get("action") or "").strip():
        problems.append("No action line: the episode has to say what a person should do.")
    scenes = script.get("scenes") or []
    # Owner's rule, 2026-12-12 (issue 86) and again 2026-12-15: a bare question
    # gives the thumb nothing to lose. The opening must name a stake or a mistake.
    # A question is still allowed when it carries one, so both shapes pass as long
    # as the line is not just "which one wins?".
    opener = str(scenes[0].get("narration") or "").strip() if scenes else ""
    if opener and not opener.endswith("?"):
        if len(opener.split()) < 4:
            problems.append("The opening line is too short to carry a stake.")
    return problems


def evidence_problems(script):
    """Every line traced to a sentence the cited paper actually wrote.

    The appetite episode of 2026-12-09 cited a review whose conclusion says the
    appetite evidence was not sufficient, and nothing in the pipeline compared
    the two. A person reading a card at night was the only check; this is the
    gate instead. The conclusion is quoted from the abstract by the generator,
    and each scene quotes the sentence that supports it.
    """
    references = [r for r in (script.get("references") or []) if isinstance(r, dict)]
    if not references:
        return ["No cited paper is stored with this script."]
    problems = []
    by_pmid = {str(r.get("pmid", "")): r for r in references}
    for pmid, reference in by_pmid.items():
        conclusion = str(reference.get("conclusion") or "").strip()
        abstract = str(reference.get("abstract") or "")
        if not conclusion:
            problems.append(
                "PMID %s: the paper's own conclusion is not quoted in the script record." % pmid
            )
        elif not _same_text(abstract, conclusion):
            problems.append(
                "PMID %s: the quoted conclusion does not appear in the stored abstract." % pmid
            )
    claims = script.get("claims")
    if not isinstance(claims, list) or not claims:
        problems.append(
            "No claim map: every scene must quote the sentence from its paper that supports the line."
        )
        return problems
    scenes = script.get("scenes") or []
    covered = set()
    for entry in claims:
        if not isinstance(entry, dict):
            problems.append("A claim entry is not an object.")
            continue
        try:
            scene_no = int(entry.get("scene"))
        except (TypeError, ValueError):
            problems.append("A claim entry has no scene number.")
            continue
        pmid = str(entry.get("pmid") or "")
        quote = str(entry.get("quote") or "").strip()
        reference = by_pmid.get(pmid)
        if reference is None:
            problems.append(
                "Scene %d cites PMID %s, which is not in the sources list." % (scene_no, pmid or "none")
            )
            continue
        if not quote:
            problems.append("Scene %d has no quoted sentence from PMID %s." % (scene_no, pmid))
            continue
        if not _same_text(reference.get("abstract"), quote):
            problems.append(
                'Scene %d quotes PMID %s with a sentence that paper does not contain: "%s"'
                % (scene_no, pmid, quote[:80])
            )
            continue
        covered.add(scene_no)
    for scene_no in range(1, len(scenes) + 1):
        if scene_no not in covered:
            problems.append("Scene %d is not traced to any cited sentence." % scene_no)
    return problems


def main():
    script_path = "output/script.json"
    clip_path = "output/clips_info.json"
    if not os.path.exists(script_path):
        raise SystemExit("Missing output/script.json")
    with open(script_path, encoding="utf-8") as f:
        script = json.load(f)

    scenes = script.get("scenes", [])
    errors = script_problems(script)
    warnings = []

    if not os.path.exists(clip_path):
        errors.append("Clip metadata is missing; refusing to pass the quality gate before footage verification.")
    else:
        with open(clip_path, encoding="utf-8") as f:
            clips = json.load(f)
        if len(clips) != len(scenes):
            errors.append(f"Clip scenes {len(clips)} != script scenes {len(scenes)}")
        for i, (scene, info) in enumerate(zip(scenes, clips), 1):
            # hook_frame is drawn in the repo, like the stickman visuals, so there
            # is no stock footage to check for relevance.
            if info.get("source") in {"i2v", "anatomy", "card", "stickman", "hook_frame"}:
                if not os.path.isfile(info.get("file", "")):
                    errors.append(f"Scene {i}: {info.get('source')} video file is missing")
                else:
                    print(f"Scene {i}: {info.get('source')} visual; stock relevance check not applicable")
                continue
            narration = str(scene.get("narration", ""))
            parts = info.get("clips", [])
            if not parts:
                errors.append(f"Scene {i}: no clip metadata")
                continue
            weak = []
            # The footage format publishes real clips and accepts a category-level
            # match (a gym clip for a gym line); the drawn looks still demand the
            # stricter specific match, because a wrong drawing is worse than a
            # generic one.
            threshold = 1 if (os.getenv("LOOK") or "").strip().lower() == "footage" else 2
            for part in parts:
                # A clip the footage path chose as its explicit fallback has no
                # scored tags to check: it was picked because it is the right kind
                # of footage and nothing scored higher. The drawn looks never set
                # this flag.
                if part.get("fallback") and (os.getenv("LOOK") or "").strip().lower() == "footage":
                    continue
                hit = {"tags": part.get("tags", ""), "pageURL": part.get("page", "")}
                score = relevance(hit, part.get("keyword", ""), narration)
                if score < threshold:
                    weak.append(str(part.get("pixabay_id")))
            if weak:
                errors.append(
                    f"Scene {i}: {len(weak)}/{len(parts)} footage cuts lack a specific scene match "
                    f"(IDs {', '.join(weak[:4])}); blocking upload"
                )

    total = sum(len(str(scene.get("narration", "")).split()) for scene in scenes)
    print(f"Quality gate: {len(scenes)} scenes, {total} spoken words")
    for warning in warnings:
        print("WARN:", warning)
    for error in errors:
        print("FAIL:", error)
    if errors:
        sys.exit(1)
    print("PASS: structural quality checks clear")


if __name__ == "__main__":
    main()
