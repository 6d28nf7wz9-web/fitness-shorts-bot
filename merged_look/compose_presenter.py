"""Portrait composition: the narrator beside live scientific figures.

Each scene shows one figure panel, in the style of the reference the owner
picked: a section label (ANATOMY / MECHANICS / PROGRESSION), a plain bold title,
the figure itself built to move under HyperFrames, and a source credit. Red is
used only on the active element: the lit muscle, the measured angle, the current
week.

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
parser.add_argument("--preview-start", type=float, default=0.0,
                    help="dev only: render a window of the timeline starting here")
parser.add_argument("--preview-seconds", type=float, default=0.0,
                    help="dev only: length of that window")
args = parser.parse_args()

ROOT = Path(args.here)
OUT = Path(args.out_dir)
(OUT / "assets").mkdir(parents=True, exist_ok=True)
shutil.copyfile(ROOT / "gsap.min.js", OUT / "assets" / "gsap.min.js")
PLATE = ROOT.parent / "assets" / "anatomy" / "gray410_pectoral.png"
if PLATE.exists():
    shutil.copyfile(PLATE, OUT / "assets" / "gray410.png")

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

PAPER, INK, RED, MUTED, RULE = "#FCFBF7", "#16181C", "#D62027", "#6E6E76", "#CFCBC2"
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
    if index == last:
        return "thumbs"
    low = text.lower()
    if re.search(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", low) and index % 2 == 1:
        return "count"
    return CYCLE[index % len(CYCLE)]


ANATOMY_WORDS = ("chest", "pec", "tricep", "shoulder", "muscle", "deltoid", "fibre", "fiber")
MECHANICS_WORDS = ("rep", "form", "angle", "elbow", "range", "technique", "burn", "motion",
                   "movement", "cleaner", "control", "tempo")
PROGRESSION_WORDS = ("week", "month", "habit", "progress", "volume", "consistency", "started",
                     "routine")
FIGURES = ["anatomy", "mechanics", "progression"]


def scores_for(text: str) -> dict:
    low = text.lower()
    return {
        "anatomy": sum(low.count(word) for word in ANATOMY_WORDS),
        "mechanics": sum(low.count(word) for word in MECHANICS_WORDS),
        "progression": sum(low.count(word) for word in PROGRESSION_WORDS),
    }


def assign_figures(scenes) -> list:
    """Best-scoring figure per line, never the same one twice in a row."""
    kinds, previous = [], None
    for index, scene in enumerate(scenes):
        scores = scores_for(scene["narration"])
        order = sorted(scores.items(), key=lambda kv: (-kv[1], FIGURES.index(kv[0])))
        pick = order[0][0] if order[0][1] > 0 else FIGURES[index % len(FIGURES)]
        if pick == previous:
            alternative = [kind for kind, score in order if kind != pick and score > 0]
            if alternative:
                pick = alternative[0]
        kinds.append(pick)
        previous = pick
    if len(kinds) > 2 and "anatomy" not in kinds:
        kinds[0] = "anatomy"
    return kinds


def daily_reps(text: str) -> int:
    """The script's own per-day number, if it states one."""
    low = text.lower()
    match = re.search(r"\b(" + "|".join(NUMBERS) + r"|\d+)\b", low)
    if not match:
        return 20
    value = NUMBERS.get(match.group(1)) or int(match.group(1))
    return value if 2 <= value <= 200 else 20


kinds = assign_figures(scenes)
plan = []
for index, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
    plan.append({
        "start": start,
        "end": round(start + dur, 2),
        "gesture": gesture_for(scene["narration"], index, len(scenes) - 1),
        "figure": kinds[index],
    })
(OUT / "assets" / "presenter_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
print("scenes:", ", ".join(f"{p['gesture']}/{p['figure']}" for p in plan))

# ---------------------------------------------------------------- figures
def anatomy_panel() -> str:
    return """
      <div class="plate">
        <img src="assets/gray410.png" alt="Gray's Anatomy plate of the pectoralis major" />
        <svg class="overlay" viewBox="0 0 531 650">
          <defs>
            <radialGradient id="lit">
              <stop offset="0%" stop-color="#D62027" stop-opacity="0.95"/>
              <stop offset="65%" stop-color="#D62027" stop-opacity="0.55"/>
              <stop offset="100%" stop-color="#D62027" stop-opacity="0"/>
            </radialGradient>
          </defs>
          <ellipse class="lit" cx="205" cy="262" rx="168" ry="150" fill="url(#lit)"/>
          <ellipse class="hot" cx="190" cy="250" rx="96" ry="84" fill="url(#lit)" opacity="0.55"/>
          <ellipse class="litring" cx="205" cy="262" rx="150" ry="132" fill="none"
                   stroke="#D62027" stroke-width="3" stroke-dasharray="9 7"/>
        </svg>
      </div>
      <div class="callout">
        <div class="cname">PECTORALIS MAJOR</div>
        <div class="crole">Draws the arm across the body and rotates it inward.</div>
        <div class="cmove">Working muscle in the push-up: horizontal adduction.</div>
      </div>
      <div class="credit">Plate: Gray's Anatomy, 1918 (public domain) &middot; drawn by H. V. Carter</div>
"""


def mechanics_panel() -> str:
    return """
      <svg class="mech" viewBox="0 0 460 540">
        <line x1="20" y1="516" x2="440" y2="516" stroke="#16181C" stroke-width="3"/>
        <text x="20" y="538" font-size="12" letter-spacing="2" fill="#6E6E76">GROUND</text>
        <line x1="84" y1="40" x2="84" y2="516" stroke="#6E6E76" stroke-width="2"
              stroke-dasharray="7 7"/>
        <text x="50" y="32" font-size="12" letter-spacing="2" fill="#6E6E76">SPINE</text>
        <line x1="200" y1="90" x2="200" y2="300" stroke="#16181C" stroke-width="34"
              stroke-linecap="round"/>
        <circle cx="200" cy="90" r="21" fill="#16181C"/>
        <g id="forearm">
          <line x1="200" y1="300" x2="400" y2="300" stroke="#16181C" stroke-width="28"
                stroke-linecap="round"/>
          <circle cx="400" cy="300" r="19" fill="#16181C"/>
        </g>
        <circle cx="200" cy="300" r="9" fill="#D62027"/>
        <path id="arc" d="M 200 220 A 80 80 0 0 1 216.6 221.8" fill="none" stroke="#D62027"
              stroke-width="4"/>
        <text id="angleVal" x="300" y="96" font-size="62" font-weight="700" fill="#D62027">102&#176;</text>
        <text x="302" y="128" font-size="12" letter-spacing="2.4" fill="#6E6E76">ELBOW ANGLE</text>
      </svg>
      <div class="credit">Schematic arm, not a photograph &middot; angle measured at the elbow joint</div>
"""


def progression_panel(reps: int) -> str:
    weeks = [reps * 7 * (i + 1) for i in range(4)]
    peak = max(weeks) or 1
    bars = []
    for index, value in enumerate(weeks):
        height = 40 + (value / peak) * 230
        bars.append(
            f'<div class="bcol"><div class="bval">{value}</div>'
            f'<div class="bar" id="bar{index}" style="height:{height:.0f}px"></div>'
            f'<div class="bname">W{index + 1}</div></div>'
        )
    return (
        '<div class="chart"><div class="charthead">CUMULATIVE REPS BY WEEK AT ' + str(reps) + ' A DAY</div>'
        '<div class="bars">' + "".join(bars) + "</div></div>"
        '<div class="credit">Arithmetic from the script\'s own daily number &middot; not study data</div>'
    )


LABELS = {"anatomy": "ANATOMY", "mechanics": "MECHANICS", "progression": "PROGRESSION"}
reps = daily_reps(" ".join(scene["narration"] for scene in scenes))

panels = []
for index, (scene, item) in enumerate(zip(scenes, plan)):
    kind = item["figure"]
    body = {"anatomy": anatomy_panel(), "mechanics": mechanics_panel(),
            "progression": progression_panel(reps)}[kind]
    panels.append(f"""
      <div class="panel" id="panel{index}">
        <div class="seclabel">{LABELS[kind]}</div>
        <div class="ptitle">{scene['visual_title']}</div>
        <div class="psub">{scene['visual_subtitle']}</div>
        {body}
      </div>""")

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

cap_html = []
for i, cap in enumerate(caps):
    spans = "".join(f'<span class="w" id="w{i}_{j}">{w["w"]}</span> ' for j, w in enumerate(cap["words"]))
    cap_html.append(
        f'    <div class="clip cap" id="cap{i}" data-start="{cap["start"]}"'
        f' data-duration="{round(cap["end"] - cap["start"], 3)}" data-track-index="2">{spans}</div>'
    )

OFFSET = args.preview_start
if OFFSET or args.preview_seconds:
    starts = [round(max(0.0, value - OFFSET), 2) for value in starts]
    for item in plan:
        item["start"] = round(max(0.0, item["start"] - OFFSET), 2)
        item["end"] = round(max(0.2, item["end"] - OFFSET), 2)
    caps = [dict(cap, start=round(max(0.0, cap["start"] - OFFSET), 3),
                 end=round(max(0.1, cap["end"] - OFFSET), 3)) for cap in caps]
    for cap in caps:
        for word in cap["words"]:
            word["t"] = round(max(0.0, word["t"] - OFFSET), 3)
    if args.preview_seconds:
        total = round(args.preview_seconds, 2)

title = script.get("title", "").strip()
title_size = 42 if len(title) <= 44 else (37 if len(title) <= 60 else 32)

# ---------------------------------------------------------------- timeline
tl = ['  tl.fromTo("#presenter", { opacity: 0 }, { opacity: 1, duration: 0.6 }, 0);',
      '  tl.fromTo(".rise", { y: 16, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, '
      'ease: "power3.out", stagger: 0.08 }, 0.1);',
      f'  tl.fromTo("#pfill", {{ width: 0 }}, {{ width: 1080, duration: {total}, ease: "none" }}, 0);']

# the lit muscle breathes for the whole run
tl.append('  tl.to(".lit", { opacity: 0.45, duration: 1.1, repeat: -1, yoyo: true, ease: "sine.inOut" }, 0);')
tl.append('  tl.to(".hot", { opacity: 0.85, duration: 0.9, repeat: -1, yoyo: true, ease: "sine.inOut" }, 0);')
tl.append('  tl.fromTo(".litring", { scale: 0.94, opacity: 0.5 }, '
          '{ scale: 1, opacity: 1, duration: 1.4, repeat: -1, yoyo: true, ease: "sine.inOut", '
          'transformOrigin: "50% 50%" }, 0);')

for index, item in enumerate(plan):
    at = item["start"]
    tl.append(f'  tl.fromTo("#panel{index}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, {at});')
    if index:
        tl.append(f'  tl.to("#panel{index - 1}", {{ opacity: 0, duration: 0.3 }}, {at});')
    tl.append(f'  tl.fromTo("#panel{index} .seclabel, #panel{index} .ptitle, #panel{index} .psub", '
              f'{{ y: 14, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, stagger: 0.07, '
              f'ease: "power3.out" }}, {round(at + 0.05, 2)});')
    if item["figure"] == "mechanics":
        # the rep: 102 degrees to 179 and back, the number tracking the angle
        dur = max(1.2, (item["end"] - at - 0.6) / 2.0)
        tl.append(f'  const arm{index} = {{ a: 12 }};')
        tl.append(f'  tl.fromTo("#panel{index} #forearm", {{ rotation: 12 }}, '
                  f'{{ rotation: 89, duration: {dur:.2f}, ease: "sine.inOut", yoyo: true, repeat: 1, '
                  f'svgOrigin: "200px 300px" }}, {round(at + 0.3, 2)});')
        tl.append(
            f'  tl.to(arm{index}, {{ a: 89, duration: {dur:.2f}, ease: "sine.inOut", yoyo: true, '
            f'repeat: 1, onUpdate: () => {{ const p = "#panel{index} "; '
            f'const el = document.querySelector(p + "#angleVal"); '
            f'el.textContent = Math.round(arm{index}.a + 90) + "\\u00b0"; '
            f'const th = (90 + arm{index}.a) * Math.PI / 180; '
            f'const ex = (200 + 80 * Math.sin(th)).toFixed(1); '
            f'const ey = (300 - 80 * Math.cos(th)).toFixed(1); '
            f'document.querySelector(p + "#arc").setAttribute("d", '
            f'"M 200 220 A 80 80 0 0 1 " + ex + " " + ey); }} }}, {round(at + 0.3, 2)});')
        tl.append(f'  tl.fromTo("#panel{index} #arc", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3 }}, '
                  f'{round(at + 0.3, 2)});')
    if item["figure"] == "progression":
        tl.append(f'  tl.fromTo("#panel{index} .bar", {{ scaleY: 0 }}, {{ scaleY: 1, duration: 0.55, '
                  f'stagger: 0.14, ease: "power3.out", transformOrigin: "bottom center" }}, '
                  f'{round(at + 0.4, 2)});')
        tl.append(f'  tl.fromTo("#panel{index} .bval", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, '
                  f'stagger: 0.14 }}, {round(at + 0.65, 2)});')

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
      .head span {{ font-size: 18px; letter-spacing: 0.18em; color: {MUTED}; }}
      .rule {{ position: absolute; left: 56px; right: 56px; height: 1px; background: {RULE}; }}
      .col-split {{ position: absolute; top: 118px; bottom: 300px; left: 486px; width: 1px; background: {RULE}; }}
      #presenter {{ position: absolute; left: -4px; top: 561px; width: 520px; height: 884px;
                    mix-blend-mode: multiply; }}
      .figA-top {{ position: absolute; top: 592px; left: 44px; font-size: 14px;
                   letter-spacing: 0.2em; color: {RED}; font-weight: 700; }}
      .figA {{ position: absolute; top: 1452px; left: -4px; width: 520px; text-align: center;
               font-size: 15px; letter-spacing: 0.16em; color: {MUTED}; }}
      .sheet {{ position: absolute; left: 522px; top: 132px; width: 502px; }}
      .title {{ font-family: {SERIF}; font-size: {title_size}px; line-height: 1.14; }}
      .byline {{ font-size: 14px; line-height: 1.5; color: {MUTED}; margin-top: 10px; }}
      .panel {{ position: absolute; left: 0; top: 0; width: 502px; opacity: 0; }}
      .seclabel {{ font-size: 13px; letter-spacing: 0.24em; color: {RED}; font-weight: 700; }}
      .ptitle {{ font-size: 34px; font-weight: 700; letter-spacing: -0.01em; margin-top: 8px; }}
      .psub {{ font-size: 17px; color: {MUTED}; margin-top: 4px; }}
      .plate {{ position: relative; margin-top: 18px; width: 460px; height: 563px; overflow: hidden; }}
      .plate img {{ width: 100%; height: 100%; object-fit: fill;
                    filter: grayscale(1) contrast(1.05) brightness(1.04); }}
      .plate .overlay {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
      .plate .lit {{ mix-blend-mode: multiply; opacity: 0.75; }}
      .plate .hot {{ mix-blend-mode: multiply; }}
      .callout {{ margin-top: 10px; padding-left: 12px; border-left: 3px solid {RED}; }}
      .cname {{ font-size: 17px; font-weight: 700; letter-spacing: 0.06em; }}
      .crole {{ font-size: 15px; color: {INK}; margin-top: 4px; }}
      .cmove {{ font-size: 15px; color: {MUTED}; margin-top: 3px; }}
      .mech {{ margin-top: 10px; width: 460px; height: 540px; }}
      .chart {{ margin-top: 22px; }}
      .charthead {{ font-size: 13px; letter-spacing: 0.2em; color: {MUTED}; font-weight: 700; }}
      .bars {{ display: flex; align-items: flex-end; gap: 22px; height: 300px; margin-top: 54px;
               border-bottom: 3px solid {INK}; }}
      .bcol {{ flex: 1; display: flex; flex-direction: column; align-items: center;
               justify-content: flex-end; }}
      .bar {{ width: 100%; background: {INK}; border-radius: 4px 4px 0 0; }}
      .bcol:last-child .bar {{ background: {RED}; }}
      .bval {{ font-size: 22px; font-weight: 700; margin-bottom: 6px; }}
      .bname {{ margin-top: 10px; font-size: 14px; letter-spacing: 0.1em; color: {MUTED}; }}
      .credit {{ margin-top: 14px; font-size: 12px; letter-spacing: 0.06em; color: {MUTED}; }}
      .cap {{ position: absolute; left: 56px; right: 56px; bottom: 200px; font-size: 60px;
              line-height: 1.16; font-weight: 700; }}
      .cap .w {{ display: inline-block; }}
      .cap .w:nth-child(3n) {{ color: {RED}; }}
      .foot {{ position: absolute; bottom: 118px; left: 56px; right: 56px; font-size: 13px;
               letter-spacing: 0.14em; color: {MUTED}; display: flex; justify-content: space-between; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
      <div class="topbar"></div>
      <div class="progress"><div class="progress-fill" id="pfill"></div></div>
      <div class="head"><b>FITFUEL</b><span>SCIENTIFIC BRIEF</span><span>VOL. 12 / NO. 3</span></div>
      <div class="rule" style="top:112px"></div>
      <div class="col-split"></div>
      <video id="presenter" class="clip" src="assets/presenter.mp4" data-start="0" data-duration="{total}" data-track-index="1" muted playsinline></video>
      <div class="figA-top rise">FIG. A &mdash; NARRATOR</div>
      <div class="figA rise">SCHEMATIC &middot; NOT TO SCALE</div>
      <div class="sheet">
        <div class="title rise">{title}</div>
        <div class="byline rise">Illustrative figures. Every number comes from the narration; no study data is claimed.</div>
      </div>
      <div class="sheet" style="top:330px">{"".join(panels)}</div>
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
print(f"wrote index.html: {len(panels)} figure panels, {len(caps)} caption lines, total {total}s")
