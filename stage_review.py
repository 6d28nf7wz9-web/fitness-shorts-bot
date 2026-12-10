"""Stage one episode for review: its script text, the drawings it will use, and
the scenes where the library has nothing that fits the line.

Nothing here renders or publishes. It writes three files under output/review/
(card json, a readable markdown, and a sheet of the drawings) and records the
script in review/pending/ so it can be cleared by hash.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "merged_look"))

import blocks  # noqa: E402
import quality_check  # noqa: E402
import drawings  # noqa: E402
import review_gate  # noqa: E402

PAPER, INK, RED, MUTED = (252, 251, 249), (22, 24, 28), (214, 32, 39), (108, 112, 122)
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
OUT = ROOT / "output" / "review"
SLOTS = "07:17, 13:17, 19:17 Cairo"


def font(path: str, size: int):
    return ImageFont.truetype(path, size)


def wrap(draw, text: str, width: float, f) -> list[str]:
    lines, buf = [], ""
    for word in blocks.clean_text(text).split():
        trial = (buf + " " + word).strip()
        if not buf or draw.textlength(trial, font=f) <= width:
            buf = trial
        else:
            lines.append(buf)
            buf = word
    if buf:
        lines.append(buf)
    return lines


def flag_reasons(scene: dict, drawing: dict) -> list[str]:
    # A drawing the script names itself was chosen on purpose, by whoever rewrote
    # the episode to fit it, so the word match does not apply to it.
    if scene.get("drawing") or (scene.get("cartoon") or {}).get("drawing"):
        return []
    tokens = drawings._tokens(drawings.scene_text(scene))
    tags = set(drawing.get("tags") or ())
    reasons = []
    if drawing["id"] in drawings.NEUTRAL:
        reasons.append("no drawing in the library matches this line")
    elif not (tokens & tags):
        reasons.append("closest drawing shares none of this line's words")
    gate = set(drawing.get("gate") or ())
    if gate and not (gate & tokens):
        reasons.append("this block carries a claim the line does not make")
    return reasons


def build_sheet(card: dict, tiles: list[tuple[str, Image.Image]], path: Path) -> None:
    width = 1040
    tw, th = 500, 344
    cols = 2
    rows = (len(tiles) + cols - 1) // cols
    header = 168
    sheet = Image.new("RGB", (width, header + rows * (th + 132) + 20), (236, 235, 231))
    d = ImageDraw.Draw(sheet)
    d.text((24, 22), card["title"][:52], font=font(FONT_B, 34), fill=INK)
    d.text((24, 68), "%s  |  %s" % (card.get("series", ""), card.get("topic", "")), font=font(FONT_R, 22), fill=MUTED)
    d.text((24, 100), "script %s   %d scenes   %d flagged   slots %s"
           % (card["hash"], len(card["scenes"]), card["flagged"], SLOTS), font=font(FONT_R, 20), fill=MUTED)
    d.text((24, 124), "cleared for publishing only after a person reads it", font=font(FONT_R, 18), fill=MUTED)
    d.line([24, 148, width - 24, 148], fill=MUTED, width=2)
    for i, (label, image) in enumerate(tiles):
        x = 14 + (i % cols) * (tw + 12)
        y = header + (i // cols) * (th + 132)
        sheet.paste(image.resize((tw - 8, th - 8), Image.LANCZOS), (x, y))
        d.text((x + 2, y + th - 2), label, font=font(FONT_B, 20), fill=INK)
        for j, line in enumerate(card["scenes"][i - 1]["lines"] if i else []):
            d.text((x + 2, y + th + 28 + j * 26), line, font=font(FONT_R, 18), fill=MUTED)
    sheet.save(path)


def main() -> int:
    script = json.loads((ROOT / "output" / "script.json").read_text(encoding="utf-8"))
    # The same rules the publish gate applies, run here first: a script that
    # cannot publish must not be offered for clearance.
    problems = quality_check.script_problems(script)
    if problems:
        print("STAGE FAIL: this script cannot pass the publish gate:")
        for problem in problems:
            print("  %s" % problem)
        return 1
    comparison = quality_check.comparison_problems(script)
    if comparison:
        print("STAGE FAIL: a comparison needs two cited sides:")
        for problem in comparison:
            print("  %s" % problem)
        return 1
    evidence = quality_check.evidence_problems(script)
    if evidence:
        print("STAGE FAIL: every line must be traced to its paper's own sentence:")
        for problem in evidence:
            print("  %s" % problem)
        return 1
    scenes = script.get("scenes") or []
    seed = str(script.get("topic") or script.get("title") or "")
    picks = drawings.mixed_plan(scenes, seed=seed, root=ROOT / "merged_look")
    library = {d["id"]: d for d in drawings.load()}
    myth = blocks.is_myth_card(script)
    device = blocks.pick_hook(seed, myth=myth)
    claim = blocks.claim_for(script)

    card = {
        "hash": review_gate.script_hash(script),
        "title": script.get("title", ""),
        "series": script.get("series", ""),
        "topic": script.get("topic", ""),
        "slots": SLOTS,
        "hook": {"device": device, "claim": claim},
        "scenes": [],
        "flagged": 0,
    }
    tiles: list[tuple[str, Image.Image]] = [("hook: %s" % device, blocks.hook_image(device, claim, myth=myth))]

    for i, (scene, pick) in enumerate(zip(scenes, picks), start=1):
        drawing = library.get(pick["id"], {"id": pick["id"], "tags": [], "text": pick.get("text", "")})
        reasons = flag_reasons(scene, drawing)
        entry = {
            "scene": i,
            "narration": scene.get("narration", ""),
            "visual_title": scene.get("visual_title", ""),
            "visual_subtitle": scene.get("visual_subtitle", ""),
            "drawing": pick["id"],
            "drawing_text": pick.get("text", ""),
            "flags": reasons,
            "lines": [],
        }
        card["scenes"].append(entry)
        if reasons:
            card["flagged"] += 1
        tiles.append(("%d. %s%s" % (i, pick["id"], "  [FLAG]" if reasons else ""),
                      Image.open(pick["path"]).convert("RGB")))

    # Wrap the narration for the sheet, two lines per scene under its drawing.
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for entry in card["scenes"]:
        entry["lines"] = wrap(probe, entry["narration"], 480, font(FONT_R, 18))[:2]

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ("%s.json" % card["hash"])).write_text(json.dumps(card, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    md = ["# Review: %s" % card["title"], "",
          "- series: %s" % card["series"], "- topic: %s" % card["topic"],
          "- script hash: `%s`" % card["hash"],
          "- slots this can take: %s" % SLOTS,
          "- hook: %s, claim \"%s\"" % (device, claim), ""]
    for entry in card["scenes"]:
        md.append("## Scene %d" % entry["scene"])
        if entry["visual_title"]:
            md.append("*%s, %s*" % (entry["visual_title"], entry["visual_subtitle"]))
        md.append("")
        md.append("Line: %s" % entry["narration"])
        md.append("")
        md.append("Drawing: `%s` (%s)" % (entry["drawing"], entry["drawing_text"] or "no note"))
        for reason in entry["flags"]:
            md.append("FLAG: %s" % reason)
        md.append("")
    # What the cited paper says it found. A claim is cleared against its source,
    # so the source's own conclusion belongs on the card next to the line.
    sides = script.get("sides")
    if isinstance(sides, dict):
        md.append("## Comparison")
        for key in ("a", "b"):
            side = sides.get(key) or {}
            md.append("- %s: %s, cites %s" % (key.upper(), side.get("label", ""), ", ".join(str(p) for p in (side.get("pmids") or [])) or "nothing"))
        md.append("- verdict: %s" % sides.get("verdict", ""))
        md.append("- action: %s" % sides.get("action", ""))
        md.append("")
    sources = script.get("references") or []
    if sources:
        md.append("## Sources")
        for source in sources:
            abstract = str(source.get("abstract") or "")
            # The generator quotes the conclusion into the record; use that quote
            # rather than re-slicing the abstract, which can start mid-sentence.
            conclusion = str(source.get("conclusion") or "").strip()
            if not conclusion:
                marker = max(abstract.upper().rfind("CONCLUSIONS:"), abstract.upper().rfind("CONCLUSION:"))
                conclusion = abstract[marker:].strip() if marker != -1 else abstract[-420:].strip()
            md.append("")
            md.append("PMID %s, %s (%s)" % (source.get("pmid", ""), source.get("title", ""), source.get("year", "")))
            md.append("")
            md.append("Concluded: %s" % conclusion)
        md.append("")
    (OUT / ("%s.md" % card["hash"])).write_text("\n".join(md) + "\n", encoding="utf-8")
    build_sheet(card, tiles, OUT / ("%s.png" % card["hash"]))

    review_gate.stage(script, card)

    print("REVIEW: script %s \"%s\" %d scenes, %d flagged"
          % (card["hash"], card["title"], len(scenes), card["flagged"]))
    print("REVIEW: hook %s \"%s\"" % (device, claim))
    for entry in card["scenes"]:
        print("REVIEW SCENE %d: %s %s" % (entry["scene"], entry["drawing"],
                                          "FLAG " + "; ".join(entry["flags"]) if entry["flags"] else "ok"))
    print("REVIEW: files output/review/%s.json .md .png, pending review/pending/%s.json"
          % (card["hash"], card["hash"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
