"""Landscape composition: the scientific paper sheet, long-form shape.

Same look as the portrait Short, laid out for 1920x1080: a wide paper sheet on
the right with an abstract column, a day-marker figure and a schematic anatomy
figure, the narrator standing on the left, captions along the bottom.

    python compose_presenter_landscape.py --sections sections.json --out-dir out
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--sections", required=True, help="JSON: [{heading, narration, seconds}]")
parser.add_argument("--title", default="")
parser.add_argument("--out-dir", required=True)
parser.add_argument("--here", default=str(Path(__file__).resolve().parent))
args = parser.parse_args()

ROOT = Path(args.here)
OUT = Path(args.out_dir)
(OUT / "assets").mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "gsap.min.js", OUT / "assets" / "gsap.min.js")

sections = json.load(open(args.sections))
starts, acc = [], 0.0
for item in sections:
    starts.append(round(acc, 2))
    acc += float(item["seconds"])
total = round(acc, 2)

PAPER, INK, RED, MUTED, RULE = "#FCFBF7", "#16181C", "#D62027", "#6E6E76", "#C9C5BC"
SERIF = '"DejaVu Serif", "Liberation Serif", Georgia, serif'
SANS = '"DejaVu Sans", "Liberation Sans", Arial, sans-serif'

CYCLE = ["open", "count", "point_high", "point", "open", "count", "point_high"]
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20,
           "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}


def gesture_for(text: str, index: int, last: int) -> str:
    if index == last:
        return "thumbs"
    low = text.lower()
    if re.search(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", low) and index % 2 == 1:
        return "count"
    return CYCLE[index % len(CYCLE)]


REGIONS = {"chest": (158, 104, 42), "shoulder": (172, 74, 26), "triceps": (191, 124, 26),
           "core": (140, 152, 34), "head": (140, 30, 26)}


def region_for(text: str) -> str:
    low = text.lower()
    for key, words in (("head", ("nerve", "brain", "signal", "system", "hormone")),
                       ("triceps", ("tricep", "arm", "elbow")),
                       ("shoulder", ("shoulder", "deltoid")),
                       ("core", ("core", "abs", "habit", "diet")),
                       ("chest", ("chest", "pec", "push", "muscle"))):
        if any(word in low for word in words):
            return key
    return "chest"


plan = []
for index, item in enumerate(sections):
    plan.append({"start": starts[index], "end": round(starts[index] + float(item["seconds"]), 2),
                 "gesture": gesture_for(item["narration"], index, len(sections) - 1),
                 "region": region_for(item["narration"])})
(OUT / "assets" / "presenter_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

title = args.title or "Muscle and fat: what the evidence actually shows"
title_size = 54 if len(title) <= 58 else 46

# caption chunks: one sentence-ish block per line, timed by character share
caps = []
for index, item in enumerate(sections):
    text = " ".join(item["narration"].split())
    pieces = [p.strip() for p in re.split(r"(?<=[.?!])\s+", text) if p.strip()]
    chunks, current = [], ""
    for piece in pieces:
        if len(current) + len(piece) > 92 and current:
            chunks.append(current)
            current = piece
        else:
            current = f"{current} {piece}".strip()
    if current:
        chunks.append(current)
    total_chars = sum(len(c) for c in chunks) or 1
    cursor = starts[index]
    for chunk in chunks:
        share = len(chunk) / total_chars * float(item["seconds"])
        caps.append({"start": round(cursor, 3), "end": round(cursor + share - 0.06, 3), "text": chunk})
        cursor += share

axis_ticks = []
for index, item in enumerate(sections):
    x = 18 + index * (320 / max(1, len(sections) - 1))
    axis_ticks.append(f'<div class="tick" style="left:{x:.0f}px"></div>'
                      f'<div class="tick-l" style="left:{x:.0f}px">{index + 1:02d}</div>')

STOP = {"a", "an", "the", "that", "this", "it", "is", "are", "and", "or", "of", "to",
        "in", "on", "at", "for", "your", "you", "with", "as", "but", "not", "so", "by"}
UNITS = {"rep", "reps", "set", "sets", "day", "days", "week", "weeks", "month",
         "months", "minute", "minutes", "percent"}


def number_label(text: str, start: int, end: int) -> str:
    after = re.findall(r"[a-z][a-z'-]+", text[end:].lower())
    before = re.findall(r"[a-z][a-z'-]+", text[:start].lower())
    if before and before[-1] in UNITS:
        unit = before[-1]
        return (unit if unit.endswith("s") else unit + "s").upper()
    for word in after[:2]:
        if word not in STOP:
            return word.upper()
    for word in reversed(before):
        if word not in STOP:
            return word.upper()
    return "TIMES"


found, seen = [], set()
for index, item in enumerate(sections):
    for match in re.finditer(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", item["narration"].lower()):
        value = NUMBERS.get(match.group(1)) or int(match.group(1))
        if value < 2 or value in seen:
            continue
        seen.add(value)
        found.append({"value": value, "label": number_label(item["narration"], match.start(), match.end()),
                      "scene": index})
        if len(found) == 3:
            break
    if len(found) == 3:
        break
numbers_html = "".join(
    f'<div class="num"><span class="num-v">{item["value"] or "&mdash;"}</span>'
    f'<span class="num-l">{item["label"] or "&nbsp;"}</span></div>' for item in found
)

abstract = sections[0]["narration"].strip()
if len(abstract) > 260:
    abstract = abstract[:257].rsplit(" ", 1)[0] + "..."

ledger = "".join(
    f'<div class="lrow" id="lrow{i}"><span class="lnum">{i + 1:02d}</span>'
    f'<span class="ltext">{item["heading"]}</span></div>' for i, item in enumerate(sections)
)

notes = "".join(
    f'<div class="note" id="note{i}"><span class="note-n">{i + 1:02d}</span>'
    f'<span class="note-t">{item["heading"]}</span></div>'
    for i, item in enumerate(sections)
)

ANATOMY = """
<svg class="anatomy" viewBox="0 0 340 250" width="100%">
  <g stroke="#16181C" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="140" cy="30" r="21"/>
    <line x1="140" y1="51" x2="140" y2="66"/>
    <path d="M104 72 C96 112 98 152 108 178 L172 178 C182 152 184 112 176 72 Z"/>
    <line x1="104" y1="74" x2="88" y2="152" stroke-width="13"/>
    <line x1="176" y1="74" x2="192" y2="152" stroke-width="13"/>
    <path d="M112 90 Q140 82 168 90 L168 112 Q140 122 112 112 Z"/>
    <ellipse cx="89" cy="124" rx="9" ry="19" stroke-width="2.4"/>
    <ellipse cx="191" cy="124" rx="9" ry="19" stroke-width="2.4"/>
    <rect x="126" y="134" width="28" height="38" rx="6"/>
    <line x1="140" y1="134" x2="140" y2="172"/>
  </g>
  <g stroke="#9C988F" stroke-width="1.2" fill="none">
    <line x1="164" y1="96" x2="226" y2="86"/>
    <line x1="178" y1="70" x2="226" y2="58"/>
    <line x1="200" y1="126" x2="226" y2="124"/>
    <line x1="162" y1="154" x2="226" y2="158"/>
  </g>
  <g font-family="DejaVu Sans" font-size="10.5" fill="#6E6E76" letter-spacing="1.1">
    <text x="230" y="90">CHEST</text>
    <text x="230" y="62">SHOULDER</text>
    <text x="230" y="128">TRICEPS</text>
    <text x="230" y="162">CORE</text>
  </g>
  <circle id="ring" cx="158" cy="104" r="42" fill="none" stroke="#D62027" stroke-width="2.6"
          stroke-dasharray="7 6"/>
</svg>
"""

cap_html = "".join(
    f'<div class="clip cap" id="cap{i}" data-start="{c["start"]}" data-duration="{round(c["end"] - c["start"], 3)}"'
    f' data-track-index="2">{c["text"]}</div>'
    for i, c in enumerate(caps)
)

tl = ['  tl.fromTo("#presenter", { opacity: 0 }, { opacity: 1, duration: 0.7 }, 0);',
      '  tl.fromTo(".rise", { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.55, '
      'ease: "power3.out", stagger: 0.08 }, 0.1);',
      f'  tl.fromTo("#pfill", {{ width: 0 }}, {{ width: 1920, duration: {total}, ease: "none" }}, 0);']
for index, item in enumerate(plan):
    at = item["start"]
    tl.append(f'  tl.to("#note{index}", {{ opacity: 1, duration: 0.35 }}, {at});')
    if index:
        tl.append(f'  tl.to("#note{index - 1}", {{ opacity: 0, duration: 0.25 }}, {at});')
    x = 18 + index * (320 / max(1, len(sections) - 1))
    tl.append(f'  tl.to("#marker", {{ x: {x:.1f}, duration: 0.6, ease: "power2.inOut" }}, {at});')
    tl.append(f'  tl.to("#lrow{index}", {{ color: "{RED}", duration: 0.3 }}, {at});')
    if index:
        tl.append(f'  tl.to("#lrow{index - 1}", {{ color: "{MUTED}", duration: 0.3 }}, {at});')
    cx, cy, r = REGIONS.get(item["region"], REGIONS["chest"])
    tl.append(f'  tl.to("#ring", {{ attr: {{ cx: {cx}, cy: {cy}, r: {r} }}, duration: 0.6, '
              f'ease: "power2.inOut" }}, {at});')
for index, c in enumerate(caps):
    tl.append(f'  tl.fromTo("#cap{index}", {{ opacity: 0, y: 16 }}, '
              f'{{ opacity: 1, y: 0, duration: 0.22, ease: "power2.out" }}, {c["start"]});')
    tl.append(f'  tl.to("#cap{index}", {{ opacity: 0, duration: 0.18 }}, {max(c["start"], c["end"] - 0.1)});')

html = f"""<!doctype html>
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="assets/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: {PAPER}; }}
      #root {{ position: relative; width: 1920px; height: 1080px; background: {PAPER};
               font-family: {SANS}; color: {INK}; }}
      .topbar {{ position: absolute; top: 0; left: 0; width: 1920px; height: 10px; background: {RED}; }}
      .progress {{ position: absolute; top: 10px; left: 0; width: 1920px; height: 4px; background: #E7E4DE; }}
      .progress-fill {{ height: 4px; width: 0; background: {RED}; }}
      .head {{ position: absolute; top: 34px; left: 40px; right: 40px; display: flex;
               justify-content: space-between; font-size: 17px; letter-spacing: 0.2em; color: {MUTED}; }}
      .head b {{ color: {RED}; }}
      .split {{ position: absolute; top: 92px; bottom: 210px; left: 632px; width: 1px; background: {RULE}; }}
      #presenter {{ position: absolute; left: 60px; top: 116px; width: 486px; height: 826px;
                    mix-blend-mode: multiply; }}
      .figA-top {{ position: absolute; top: 138px; left: 74px; font-size: 14px; letter-spacing: 0.2em;
                   color: {RED}; font-weight: 700; }}
      .sheet {{ position: absolute; left: 672px; top: 96px; width: 1208px; }}
      .title {{ font-family: {SERIF}; font-size: {title_size}px; line-height: 1.12; }}
      .byline {{ font-size: 16px; line-height: 1.5; color: {MUTED}; margin-top: 14px; max-width: 1000px; }}
      .cols {{ display: flex; gap: 54px; margin-top: 34px; }}
      .colA {{ width: 512px; }}
      .colB {{ flex: 1; }}
      .label {{ font-size: 13px; letter-spacing: 0.2em; color: {RED}; font-weight: 700; }}
      .abstract {{ font-family: {SERIF}; font-size: 18px; line-height: 1.55; margin-top: 10px; }}
      .axis {{ position: relative; height: 84px; margin-top: 14px; }}
      .axis-line {{ position: absolute; top: 34px; left: 12px; right: 12px; height: 2px; background: {INK}; }}
      .tick {{ position: absolute; top: 28px; width: 2px; height: 14px; background: {INK}; }}
      .tick-l {{ position: absolute; top: 50px; transform: translateX(-50%); font-size: 12px;
                 letter-spacing: 0.1em; color: {MUTED}; }}
      #marker {{ position: absolute; top: 20px; left: 10px; width: 0; height: 0;
                 border-left: 7px solid transparent; border-right: 7px solid transparent;
                 border-top: 12px solid {RED}; }}
      .notes {{ position: relative; height: 96px; margin-top: 26px; }}
      .nums {{ display: flex; gap: 30px; margin-top: 30px; }}
      .num {{ flex: 1; }}
      .num-v {{ display: block; font-size: 52px; font-weight: 700; letter-spacing: -0.03em; }}
      .num-l {{ display: block; font-size: 12px; letter-spacing: 0.12em; color: {MUTED}; margin-top: 2px; }}
      .ledger {{ margin-top: 34px; }}
      .lrow {{ display: flex; gap: 14px; align-items: baseline; padding: 7px 0;
               border-bottom: 1px solid #E4E0D8; font-family: {SERIF}; font-size: 17px; color: {MUTED}; }}
      .lnum {{ font-family: {SANS}; font-size: 12px; letter-spacing: 0.16em; }}
      .note {{ position: absolute; top: 0; left: 0; width: 100%; opacity: 0; }}
      .note-n {{ font-size: 12px; letter-spacing: 0.2em; color: {MUTED}; margin-right: 10px; }}
      .note-t {{ font-family: {SERIF}; font-size: 19px; font-style: italic; }}
      .cap {{ position: absolute; left: 672px; right: 40px; bottom: 58px; font-size: 44px;
              line-height: 1.2; font-weight: 700; }}
      .cap:nth-of-type(3n) {{ color: {INK}; }}
      .foot {{ position: absolute; bottom: 26px; left: 40px; font-size: 12px; letter-spacing: 0.14em;
               color: {MUTED}; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1920" data-height="1080">
      <div class="topbar"></div>
      <div class="progress"><div class="progress-fill" id="pfill"></div></div>
      <div class="head"><span><b>FITFUEL</b> &middot; SCIENTIFIC BRIEF</span><span>VOL. 12 / NO. 3</span></div>
      <div class="split"></div>
      <video id="presenter" class="clip" src="assets/presenter.mp4" data-start="0" data-duration="{total}" data-track-index="1" muted playsinline></video>
      <div class="figA-top rise">FIG. A &mdash; NARRATOR, SCHEMATIC</div>
      <div class="sheet">
        <div class="title rise">{title}</div>
        <div class="byline rise">Illustration only. No study data is claimed: every number and claim on this sheet comes from the narration.</div>
        <div class="cols">
          <div class="colA rise"><div class="label">ABSTRACT</div><div class="abstract">{abstract}</div>
            <div class="nums">{numbers_html}</div>
            <div class="notes">{notes}</div>
            <div class="ledger"><div class="label">TABLE 1 &mdash; CLAIMS, IN ORDER</div>{ledger}</div>
          </div>
          <div class="colB rise"><div class="label">FIG. 1 &mdash; MARKERS NAMED IN THE SCRIPT</div>
            <div class="axis"><div class="axis-line"></div>{"".join(axis_ticks)}<div id="marker"></div></div>
            <div class="label" style="margin-top:26px">FIG. 2 &mdash; REGIONS UNDER LOAD</div>{ANATOMY}</div>
        </div>
      </div>
{cap_html}
      <div class="foot">FITFUEL &middot; SCIENTIFIC BRIEF &middot; ILLUSTRATIVE SCHEMATIC</div>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
{"".join(tl)}
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""
(OUT / "index.html").write_text(html, encoding="utf-8")
print(f"wrote landscape index.html: {len(sections)} sections, {len(caps)} caption blocks, {total}s")
