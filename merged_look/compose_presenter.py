"""Portrait composition: a scientific paper sheet with the stickman presenting.

The sheet carries the brief: a title, an abstract, a day-marker figure, a
schematic anatomy figure and the key numbers the narration uses. The stickman
stands beside it on the paper and gestures at it. Nothing in the sheet is
invented study data: every number comes from the script's own narration, and
the sheet says so in the footer.

    python compose_presenter.py --words w.json --script s.json --audio-info a.json --out-dir out
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--words", required=True)
parser.add_argument("--script", required=True)
parser.add_argument("--audio-info", required=True)
parser.add_argument("--out-dir", required=True)
parser.add_argument("--here", default=str(Path(__file__).resolve().parent))
args = parser.parse_args()

ROOT = Path(args.here)
OUT = Path(args.out_dir)
(OUT / "assets").mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "gsap.min.js", OUT / "assets" / "gsap.min.js")

words = json.load(open(args.words))
script = json.load(open(args.script))
scenes = script["scenes"]
audio = json.load(open(args.audio_info))
durations = [round(float(item["seconds"]), 2) for item in audio][: len(scenes)]
starts, acc = [], 0.0
for d in durations:
    starts.append(round(acc, 2))
    acc += d
total = round(acc, 2)

PAPER, INK, RED, MUTED, RULE = "#FCFBF7", "#16181C", "#D62027", "#6E6E76", "#C9C5BC"
SERIF = '"DejaVu Serif", "Liberation Serif", Georgia, serif'
SANS = '"DejaVu Sans", "Liberation Sans", Arial, sans-serif'

# ---------------------------------------------------------------- gestures
NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "ninety": 90, "hundred": 100,
}


CYCLE = ["open", "count", "point_high", "point", "open", "count"]


def gesture_for(text: str, index: int, last: int) -> str:
    """A small, varied set of gestures: never the same one three scenes running."""
    if index == last:
        return "thumbs"
    low = text.lower()
    has_number = bool(re.search(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", low))
    if has_number and index % 2 == 1:
        return "count"
    return CYCLE[index % len(CYCLE)]


REGIONS = {
    "chest": (158, 104, 42),
    "shoulder": (172, 74, 26),
    "triceps": (191, 124, 26),
    "core": (140, 152, 34),
    "head": (140, 30, 26),
}


def region_for(text: str) -> str:
    low = text.lower()
    for key, words_ in (
        ("head", ("nerve", "brain", "signal", "system")),
        ("triceps", ("tricep", "arm", "elbow")),
        ("shoulder", ("shoulder", "deltoid")),
        ("core", ("core", "abs", "habit")),
        ("chest", ("chest", "pec", "push")),
    ):
        if any(word in low for word in words_):
            return key
    return "chest"


plan = []
for index, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
    plan.append({
        "start": start,
        "end": round(start + dur, 2),
        "gesture": gesture_for(scene["narration"], index, len(scenes) - 1),
        "region": region_for(scene["narration"]),
    })
(OUT / "assets" / "presenter_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
print("gestures:", ", ".join(f"{p['gesture']}/{p['region']}" for p in plan))

# ---------------------------------------------------------------- numbers
STOP = {"a", "an", "the", "that", "this", "it", "is", "are", "and", "or", "of", "to",
        "in", "on", "at", "for", "your", "you", "with", "as", "but", "not", "so", "by"}


UNITS = {"rep", "reps", "set", "sets", "day", "days", "week", "weeks", "month",
         "months", "minute", "minutes", "second", "seconds", "percent"}


def number_label(text: str, start: int, end: int) -> str:
    """One word that says what the number counts, from its own sentence."""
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
for index, scene in enumerate(scenes):
    for match in re.finditer(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", scene["narration"].lower()):
        value = NUMBERS.get(match.group(1)) or int(match.group(1))
        if value < 2 or value in seen:
            continue
        seen.add(value)
        label = number_label(scene["narration"], match.start(), match.end())
        found.append({"value": value, "label": label, "scene": index})
        if len(found) == 3:
            break
    if len(found) == 3:
        break
numbers_html = "".join(
    f'<div class="num" id="num{i}"><span class="num-v">{item["value"]}</span>'
    f'<span class="num-l">{item["label"]}</span></div>' for i, item in enumerate(found)
)
numbers_block = ""
if found:
    numbers_block = ('<div class="block rise"><div class="label">KEY NUMBERS</div>'
                     f'<div class="nums">{numbers_html}</div></div>')

# ---------------------------------------------------------------- captions
lines, cur, cur_len = [], [], 0
for w in words:
    add = len(w["w"]) + (1 if cur else 0)
    if cur and (cur_len + add > 26 or len(cur) >= 5):
        lines.append(cur)
        cur, cur_len = [], 0
        add = len(w["w"])
    cur.append(w)
    cur_len += add
if cur:
    lines.append(cur)

caps = []
for index, line in enumerate(lines):
    start = line[0]["t"]
    spoken_end = line[-1]["t"] + line[-1]["d"]
    nxt = lines[index + 1][0]["t"] if index + 1 < len(lines) else total
    end = max(spoken_end, min(nxt - 0.04, spoken_end + 0.9))
    caps.append({"start": round(start, 3), "end": round(end, 3), "words": line})

# ---------------------------------------------------------------- sheet
abstract = scenes[0]["narration"].strip()
if len(abstract) > 210:
    abstract = abstract[:207].rsplit(" ", 1)[0] + "..."

title = script.get("title", "").strip()
title_size = 44 if len(title) <= 46 else (38 if len(title) <= 62 else 33)
series = (script.get("series") or "30-DAY BODY").upper()

notes = []
for index, scene in enumerate(scenes):
    notes.append(
        f'<div class="note" id="note{index}">'
        f'<span class="note-n">NOTE {index + 1}</span>'
        f'<span class="note-t">{scene["visual_title"]}</span></div>'
    )

axis_ticks = []
for index, scene in enumerate(scenes):
    x = 20 + index * (300 / max(1, len(scenes) - 1))
    axis_ticks.append(f'<div class="tick" style="left:{x:.0f}px"></div>'
                      f'<div class="tick-l" style="left:{x:.0f}px">{index + 1:02d}</div>')

ANATOMY = """
<svg class="anatomy" viewBox="0 0 340 260" width="100%">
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

ledger = "".join(
    f'<div class="lrow" id="lrow{i}"><span class="lnum">{i + 1:02d}</span>'
    f'<span class="ltext">{scene["visual_title"]}</span></div>'
    for i, scene in enumerate(scenes)
)

scene_blocks = "".join(notes)

cap_html = []
for i, cap in enumerate(caps):
    spans = "".join(f'<span class="w" id="w{i}_{j}">{w["w"]}</span> ' for j, w in enumerate(cap["words"]))
    cap_html.append(
        f'    <div class="clip cap" id="cap{i}" data-start="{cap["start"]}"'
        f' data-duration="{round(cap["end"] - cap["start"], 3)}" data-track-index="2">{spans}</div>'
    )

tl = []
tl.append('  tl.fromTo("#presenter", { opacity: 0 }, { opacity: 1, duration: 0.6 }, 0);')
tl.append('  tl.fromTo(".rise", { y: 18, opacity: 0 }, { y: 0, opacity: 1, duration: 0.55, '
          'ease: "power3.out", stagger: 0.09 }, 0.1);')
tl.append(f'  tl.fromTo("#pfill", {{ width: 0 }}, {{ width: 1080, duration: {total}, ease: "none" }}, 0);')
for index, item in enumerate(plan):
    at = item["start"]
    tl.append(f'  tl.to("#note{index}", {{ opacity: 1, duration: 0.35 }}, {at});')
    if index:
        tl.append(f'  tl.to("#note{index - 1}", {{ opacity: 0, duration: 0.25 }}, {at});')
    x = 20 + index * (300 / max(1, len(scenes) - 1))
    tl.append(f'  tl.to("#marker", {{ x: {x:.1f}, duration: 0.6, ease: "power2.inOut" }}, {at});')
    tl.append(f'  tl.to("#lrow{index}", {{ color: "{RED}", duration: 0.3 }}, {at});')
    if index:
        tl.append(f'  tl.to("#lrow{index - 1}", {{ color: "{MUTED}", duration: 0.3 }}, {at});')
    cx, cy, r = REGIONS.get(item["region"], REGIONS["chest"])
    tl.append(f'  tl.to("#ring", {{ attr: {{ cx: {cx}, cy: {cy}, r: {r} }}, duration: 0.6, '
              f'ease: "power2.inOut" }}, {at});')
for index, item in enumerate(found):
    if item["scene"] < 0:
        continue
    at = starts[item["scene"]]
    tl.append(f'  tl.to("#num{index}", {{ color: "{RED}", duration: 0.3 }}, {at});')
    tl.append(f'  tl.to("#num{index}", {{ color: "{INK}", duration: 0.3 }}, '
              f'{round(starts[item["scene"]] + durations[item["scene"]], 2)});')
for i, cap in enumerate(caps):
    for j, w in enumerate(cap["words"]):
        tl.append(f'  tl.fromTo("#w{i}_{j}", {{ opacity: 0, y: 14 }}, '
                  f'{{ opacity: 1, y: 0, duration: 0.14, ease: "power2.out" }}, {round(w["t"], 3)});')

audio_tag = (
    f'<audio id="narration" src="assets/narration.mp3" data-start="0" data-duration="{total}"'
    ' data-track-index="3"></audio>'
    if (OUT / "assets" / "narration.mp3").exists()
    else ""
)

html = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="assets/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: {PAPER}; }}
      #root {{ position: relative; width: 1080px; height: 1920px; background: {PAPER};
               font-family: {SANS}; color: {INK}; }}
      .topbar {{ position: absolute; top: 0; left: 0; width: 1080px; height: 12px; background: {RED}; }}
      .progress {{ position: absolute; top: 12px; left: 0; width: 1080px; height: 5px; background: #E7E4DE; }}
      .progress-fill {{ height: 5px; width: 0; background: {RED}; }}
      .head {{ position: absolute; top: 46px; left: 56px; right: 56px; display: flex;
               justify-content: space-between; align-items: baseline; }}
      .head b {{ font-size: 22px; letter-spacing: 0.22em; color: {RED}; }}
      .head span {{ font-size: 19px; letter-spacing: 0.18em; color: {MUTED}; }}
      .rule {{ position: absolute; left: 56px; right: 56px; height: 1px; background: {RULE}; }}
      .col-split {{ position: absolute; top: 118px; bottom: 330px; left: 492px; width: 1px; background: {RULE}; }}
      #presenter {{ position: absolute; left: -4px; top: 561px; width: 520px; height: 884px;
                    mix-blend-mode: multiply; }}
      .figA {{ position: absolute; top: 1452px; left: -4px; width: 520px; text-align: center;
               font-size: 15px; letter-spacing: 0.16em; color: {MUTED}; }}
      .figA-top {{ position: absolute; top: 592px; left: 44px; font-size: 14px;
                   letter-spacing: 0.2em; color: {RED}; font-weight: 700; }}
      .sheet {{ position: absolute; left: 528px; top: 132px; width: 496px; }}
      .kicker {{ font-size: 16px; letter-spacing: 0.24em; color: {RED}; font-weight: 700; }}
      .title {{ font-family: {SERIF}; font-size: {title_size}px; line-height: 1.14; margin-top: 14px; }}
      .byline {{ font-size: 15px; line-height: 1.5; color: {MUTED}; margin-top: 14px; }}
      .label {{ font-size: 14px; letter-spacing: 0.2em; color: {RED}; font-weight: 700; }}
      .abstract {{ font-family: {SERIF}; font-size: 18px; line-height: 1.5; margin-top: 8px; }}
      .block {{ margin-top: 26px; }}
      .note {{ position: absolute; opacity: 0; top: 0; left: 0; width: 100%; }}
      .note-n {{ display: block; font-size: 12px; letter-spacing: 0.2em; color: {MUTED}; }}
      .note-t {{ display: block; font-family: {SERIF}; font-size: 17px; font-style: italic; margin-top: 4px; }}
      .notes {{ position: relative; height: 62px; }}
      .axis {{ position: relative; height: 74px; margin-top: 12px; }}
      .axis-line {{ position: absolute; top: 30px; left: 14px; right: 14px; height: 2px; background: {INK}; }}
      .tick {{ position: absolute; top: 24px; width: 2px; height: 14px; background: {INK}; }}
      .tick-l {{ position: absolute; top: 44px; transform: translateX(-50%); font-size: 12px;
                 letter-spacing: 0.1em; color: {MUTED}; }}
      #marker {{ position: absolute; top: 16px; left: 12px; width: 0; height: 0;
                 border-left: 7px solid transparent; border-right: 7px solid transparent;
                 border-top: 12px solid {RED}; }}
      .anatomy {{ margin-top: 8px; }}
      .nums {{ display: flex; gap: 26px; margin-top: 10px; }}
      .num {{ flex: 1; }}
      .num-v {{ display: block; font-size: 58px; font-weight: 700; letter-spacing: -0.03em; }}
      .num-l {{ display: block; font-size: 12px; letter-spacing: 0.12em; color: {MUTED}; margin-top: 2px; }}
      .lrow {{ display: flex; gap: 14px; align-items: baseline; padding: 8px 0;
               border-bottom: 1px solid #E4E0D8; font-family: {SERIF}; font-size: 19px; color: {MUTED}; }}
      .lnum {{ font-family: {SANS}; font-size: 12px; letter-spacing: 0.16em; }}
      .cap {{ position: absolute; left: 56px; right: 56px; bottom: 210px; font-size: 60px;
              line-height: 1.16; font-weight: 700; }}
      .cap .w {{ display: inline-block; }}
      .cap .w:nth-child(3n) {{ color: {RED}; }}
      .foot {{ position: absolute; bottom: 120px; left: 56px; right: 56px; font-size: 13px;
               letter-spacing: 0.14em; color: {MUTED}; display: flex; justify-content: space-between; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
      <div class="topbar"></div>
      <div class="progress"><div class="progress-fill" id="pfill"></div></div>
      <div class="head"><b>FITFUEL</b><span>SCIENTIFIC BRIEF &middot; {series}</span><span>VOL. 12 / NO. 3</span></div>
      <div class="rule" style="top:112px"></div>
      <div class="col-split"></div>
      <video id="presenter" class="clip" src="assets/presenter.mp4" data-start="0" data-duration="{total}" data-track-index="1" muted playsinline></video>
      <div class="figA-top rise">FIG. A &mdash; NARRATOR</div>
      <div class="figA rise">SCHEMATIC &middot; NOT TO SCALE</div>
      <div class="sheet">
        <div class="kicker rise">SCIENTIFIC BRIEF</div>
        <div class="title rise">{title}</div>
        <div class="byline rise">{series} &middot; illustration only. No study data is claimed; every number below comes from the narration.</div>
        <div class="block rise"><div class="label">ABSTRACT</div><div class="abstract">{abstract}</div></div>
        <div class="block rise notes">{scene_blocks}</div>
        <div class="block rise"><div class="label">FIG. 1 &mdash; MARKERS NAMED IN THE SCRIPT</div>
          <div class="axis"><div class="axis-line"></div>{"".join(axis_ticks)}<div id="marker"></div></div>
        </div>
        <div class="block rise"><div class="label">FIG. 2 &mdash; REGIONS UNDER LOAD</div>{ANATOMY}</div>
        {numbers_block}
        <div class="block rise"><div class="label">TABLE 1 &mdash; CLAIMS, IN ORDER</div>{ledger}</div>
      </div>
{"".join(cap_html)}
      <div class="foot"><span>FITFUEL &middot; SCIENTIFIC BRIEF</span><span>ILLUSTRATIVE SCHEMATIC</span></div>
      {audio_tag}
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
print(f"wrote index.html, {len(caps)} caption lines, {len(notes)} notes, total {total}s")
