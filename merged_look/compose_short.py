"""Build the merged HyperFrames composition: our stickman body + HyperFrames type.

Reads the Short's script and word timings, and writes index.html that lays the
rendered body video (assets/body_short.mp4, drawn by our own rig) under a
HyperFrames typographic layer: day cards, word captions, a kinetic counter and a
cumulative-volume chart. Nothing here is random or time-dependent.
"""
import argparse
import json
import os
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
# The counter under the figure is a rep counter only when the script is about reps.
# On a Short about sleep or hormones, "00 REPS" reads as a bug, so the same counter
# counts days of the 30-day program instead (the rail already says D30).
NARRATION = " ".join(str(s.get("narration", "")) for s in scenes).lower()
HAS_REPS = bool(re.search(r"\b(reps?|sets?)\b", NARRATION))
UNIT_LABEL = "REPS" if HAS_REPS else "DAYS"
CHART_TITLE = "TOTAL REPS, CUMULATIVE" if HAS_REPS else "TOTAL, CUMULATIVE"
audio = json.load(open(args.audio_info))
durations = [round(float(item["seconds"]), 2) for item in audio]
if len(durations) != len(scenes):
    durations = durations[: len(scenes)]
starts, acc = [], 0.0
for d in durations:
    starts.append(round(acc, 2))
    acc += d
total = round(acc, 2)

# The script generator allows four or five scenes, so nothing here may assume five.
LAST = len(scenes) - 1

# Diet Basics is not a 30-day push-up programme, so the programme furniture
# (day counter, cumulative chart, "30-DAY BODY") is left off its videos.
DIET = str(script.get("series") or "") == "Diet Basics"

PAPER, INK, RED, MUTED = "#FCFBF9", "#16181C", "#D62027", "#73737a"

from captions import caption_plan  # noqa: E402  (merged_look is on the path)

caps = caption_plan(scenes, words, starts, total)
for cap in caps:
    print("CAPTION %5.2f-%5.2f scene %d: %s" % (
        cap["start"], cap["end"], cap["scene"], " ".join(str(w["w"]) for w in cap["words"])))

# Pose rotation. Every video starts at a different point in the cycle and walks
# the same order, so two Shorts never draw the same figures in the same order.
# The seed is the topic, so a re-render of the same script keeps its poses.
POSE_CYCLE = ["pushup", "squat", "row", "hinge", "run", "stretch", "squat_front", "lunge", "curl"]
SEED = str(script.get("topic") or script.get("title") or "")
OFFSET = sum(ord(ch) for ch in SEED) % len(POSE_CYCLE)
CYCLE = POSE_CYCLE[OFFSET:] + POSE_CYCLE[:OFFSET]
plan = [
    {"scene": CYCLE[i % len(CYCLE)], "reps": max(1, int(round(durations[i] / 2.4))),
     "start": starts[i], "end": round(starts[i] + durations[i], 2)}
    for i in range(len(scenes))
]
# The lib_a look shows one drawing per scene from the 100-drawing library the
# owner picked on 2026-12-08, instead of the vector rig. Same rule as the poses:
# no drawing repeats inside a video, and the same script keeps its drawings.
LOOK = (os.getenv("LOOK") or "paper").strip().lower()
if LOOK == "lib_a":
    from drawings import plan as drawing_plan  # noqa: E402  (merged_look is on the path)

    # The 66 code-drawn blocks join the rotation instead of replacing it: scenes
    # alternate between the hand-drawn set the owner approved and a block, so a
    # video still carries the stickman and still gains the new diagrams. Both
    # pools are planned separately, so neither repeats inside a video.
    try:
        import drawings as _drawings  # noqa: E402

        hand = [d for d in _drawings.load() if not str(d["id"]).startswith("blk_")]
        drawn_blocks = _drawings._blocks()
        if hand and drawn_blocks:
            mixed = [None] * len(scenes)
            mixed[0::2] = drawing_plan(scenes[0::2], seed=SEED, library=hand, root=ROOT)
            mixed[1::2] = drawing_plan(scenes[1::2], seed=SEED, library=drawn_blocks, root=ROOT)
            if all(mixed) and len({m["id"] for m in mixed}) == len(mixed):
                picks = mixed
                print("DRAWINGS: mixed hand-drawn and blocks")
            else:
                picks = drawing_plan(scenes, seed=SEED, root=ROOT)
        else:
            picks = drawing_plan(scenes, seed=SEED, root=ROOT)
    except Exception as err:  # any trouble here and the plain library plan stands
        print("DRAWINGS: mix skipped - %s" % err)
        picks = drawing_plan(scenes, seed=SEED, root=ROOT)
    if len(picks) == len(plan):
        for seg, pick in zip(plan, picks):
            seg["drawing"] = pick["path"]
            seg["drawing_id"] = pick["id"]
        print("DRAWINGS: " + " ".join(p["id"] for p in picks))
    else:
        print("DRAWINGS: skipped - %d drawings for %d scenes" % (len(picks), len(plan)))

    # Diet Basics opens on an ordinary-life object pair drawn for that episode's
    # hook, so the first scene shows the contrast the narration states.
    hook_done = False
    if DIET and plan:
        try:
            episode = int(script.get("episode_number") or 0)
        except (TypeError, ValueError):
            episode = 0
        hook_file = ROOT / "drawings" / ("hook_%02d.png" % episode)
        if 1 <= episode <= 15 and hook_file.exists():
            plan[0]["drawing"] = str(hook_file)
            plan[0]["drawing_id"] = "hook_%02d" % episode
            hook_done = True
            print("HOOK DRAWING: hook_%02d" % episode)
        else:
            print("HOOK DRAWING: none for episode %s" % episode)

    # The claim card. Every video opens on the episode's own claim, drawn in the
    # same ink language, with the device rotating from video to video so two
    # Shorts never open the same way. It holds the first seconds, then the scene
    # drawing takes over; the narration timing is untouched.
    if plan and not hook_done:
        try:
            from blocks import claim_for, hook_png, load_blocks, pick_hook  # noqa: E402

            print("BLOCKS: %d code-drawn blocks in the library" % len(load_blocks()))
            claim = claim_for(script)
            device = pick_hook(SEED)
            if not claim:
                print("HOOK DRAWING: none - the script has no claim to draw")
            else:
                hook_card = hook_png(device, claim, OUT / "assets" / "hook_card.png")
                length = round(min(2.6, max(1.2, plan[0]["end"] - 1.0)), 2)
                plan.insert(0, {"scene": CYCLE[0], "reps": 1, "start": 0.0, "end": length,
                                "drawing": hook_card, "drawing_id": "hook_" + device})
                plan[1]["start"] = length
                print("HOOK DRAWING: %s \"%s\" (%.2fs)" % (device, claim, length))
        except Exception as err:  # a broken card must never cost the video
            print("HOOK DRAWING: none - %s" % err)

(OUT / "assets" / "body_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

def title_size(title):
    """Heading size from the heading itself, so a long one cannot wrap into the subtitle."""
    length = len(title or "")
    if length <= 24:
        return 104
    if length <= 34:
        return 88
    if length <= 48:
        return 72
    return 60


scene_html = []
for i, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
    extra = ""
    if i == LAST and not DIET:
        bars = [("D1", 20), ("D7", 140), ("D14", 280), ("D30", 600)]
        rows = []
        for name, value in bars:
            h = 30 + (value / 600.0) * 285
            rows.append(
                f'<div class="bar-col"><div class="bar-value">{value}</div>'
                f'<div class="bar" style="height:{h:.0f}px"></div><div class="bar-name">{name}</div></div>'
            )
        extra += (
            f'\n      <div class="chart"><div class="chart-title">{CHART_TITLE}</div>'
            '<div class="bars">' + "".join(rows) + "</div></div>"
        )
    scene_html.append(
        f"""
    <div class="clip scene" id="scene{i}" data-start="{start}" data-duration="{dur}" data-track-index="0">
      <div class="head">
        <div class="day" id="day{i}" style="font-size:{title_size(scene['visual_title'])}px">{scene['visual_title']}</div>
        <div class="sub" id="sub{i}">{scene['visual_subtitle'].upper()}</div>
      </div>{extra}
    </div>"""
    )

cap_html = []
for i, cap in enumerate(caps):
    spans = "".join(f'<span class="w" id="w{i}_{j}">{w["w"]}</span> ' for j, w in enumerate(cap["words"]))
    cap_html.append(
        f'    <div class="clip cap" id="cap{i}" data-start="{cap["start"]}"'
        f' data-duration="{round(cap["end"] - cap["start"], 3)}" data-track-index="2">{spans}</div>'
    )

tl = []
for i in range(len(scenes)):
    if i == 0:
        # Frame one carries the heading already: the first second is where most
        # viewers leave, so nothing on this scene animates in.
        tl.append(f'  tl.set("#day{i}", {{ y: 0, opacity: 1 }}, 0);')
        tl.append(f'  tl.set("#sub{i}", {{ y: 0, opacity: 1 }}, 0);')
    else:
        tl.append(f'  tl.fromTo("#day{i}", {{ y: 60, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {starts[i]});')
        tl.append(f'  tl.fromTo("#sub{i}", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }}, {round(starts[i] + 0.18, 2)});')
if not DIET:  # the shrink only makes room for the chart Diet Basics does not show
    tl.append(f'  tl.to("#body", {{ scale: 0.55, transformOrigin: "100% 100%", duration: 0.55, ease: "power2.inOut" }}, {round(starts[LAST] - 0.15, 2)});')
tl.append('  tl.fromTo("#pfill", { width: 0 }, { width: 1080, duration: %s, ease: "none" }, 0);' % total)
if not DIET:
    tl.append('  tl.fromTo("#railfill", { height: 0 }, { height: 1100, duration: %s, ease: "none" }, 0);' % total)
if not DIET:
    tl.append('  const counterObj = { v: 0 };')
    tl.append(
        f'  tl.to(counterObj, {{ v: 15, duration: {round(starts[LAST] - starts[0] - 1.0, 2)}, ease: "none", '
        f'onUpdate: () => {{ document.getElementById("counter").textContent = String(Math.round(counterObj.v)).padStart(2, "0"); }} }}, {round(starts[0] + 0.4, 2)});'
    )
    tl.append(
        f'  tl.fromTo(".bar", {{ scaleY: 0 }}, {{ scaleY: 1, duration: 0.55, ease: "power3.out", stagger: 0.16, '
        f'transformOrigin: "bottom center" }}, {round(starts[LAST] + 1.0, 2)});'
    )
    tl.append(f'  tl.fromTo(".bar-value", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, stagger: 0.16 }}, {round(starts[LAST] + 1.35, 2)});')
for i, cap in enumerate(caps):
    # The whole line lands together: a viewer reads the phrase, and the red
    # highlight alone follows the voice. A word-by-word reveal left stills
    # showing fragments like a lone "SKIP".
    tl.append(f'  tl.fromTo("#cap{i}", {{ opacity: 0, y: 14 }}, {{ opacity: 1, y: 0, duration: 0.16, ease: "power2.out" }}, {cap["start"]});')
    for j, w in enumerate(cap["words"]):
        start = round(w["t"], 3)
        # Word-by-word highlight: each word turns red as it is spoken and stays
        # red for the rest of its line, with a short pop while it is the active word.
        tl.append(f'  tl.to("#w{i}_{j}", {{ color: "{RED}", scale: 1.09, duration: 0.08, ease: "power1.out" }}, {start});')
        tl.append(f'  tl.to("#w{i}_{j}", {{ scale: 1, duration: 0.12, ease: "power1.in" }}, {round(start + 0.08, 3)});')
        # The highlight follows the voice: the word goes back to ink once it has
        # been spoken, so only the current word is red.
        tl.append(f'  tl.to("#w{i}_{j}", {{ color: "{INK}", duration: 0.06, ease: "none" }}, {round(start + max(w["d"], 0.08), 3)});')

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
      :root {{ --ground: {PAPER}; --ink: {INK}; --red: {RED}; --muted: {MUTED};
              --font-display: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: var(--ground); }}
      #root {{ position: relative; width: 1080px; height: 1920px; background: var(--ground);
               font-family: var(--font-display); color: var(--ink); }}
      .topbar {{ position: absolute; top: 0; left: 0; width: 1080px; height: 14px; background: var(--red); }}
      .kicker {{ position: absolute; top: 200px; left: 70px; font-size: 26px; letter-spacing: 0.22em; font-weight: 700; color: var(--red); }}
      .series {{ position: absolute; top: 246px; left: 70px; font-size: 22px; letter-spacing: 0.16em; color: var(--muted); }}
      .scene {{ position: absolute; inset: 0; }}
      .head {{ position: absolute; top: 330px; left: 70px; right: 70px; }}
      .day {{ font-size: 104px; line-height: 1.02; font-weight: 700; letter-spacing: -0.02em; }}
      .sub {{ margin-top: 26px; font-size: 32px; font-weight: 700; color: var(--red); letter-spacing: 0.04em; }}
      #body {{ position: absolute; left: 90px; top: 690px; width: 900px; height: 620px; mix-blend-mode: multiply; }}
      .progress {{ position: absolute; top: 14px; left: 0; width: 1080px; height: 8px; background: #E7E4DE; }}
      .progress-fill {{ height: 8px; width: 0; background: var(--red); }}
      .rail {{ position: absolute; top: 300px; right: 26px; width: 8px; height: 1100px; background: #E7E4DE; }}
      .rail-fill {{ width: 8px; height: 0; background: var(--ink); }}
      .rail-cap {{ position: absolute; top: -38px; right: -14px; font-size: 20px; font-weight: 700; letter-spacing: 0.12em; color: var(--muted); }}
      .reps {{ position: absolute; top: 1236px; left: 70px; }}
      .reps-num {{ display: block; font-size: 122px; line-height: 1; font-weight: 700; color: var(--red); letter-spacing: -0.03em; }}
      .reps-label {{ display: block; font-size: 24px; letter-spacing: 0.18em; color: var(--muted); font-weight: 700; margin-top: 4px; }}
      .chart {{ position: absolute; top: 620px; left: 70px; width: 420px; }}
      .chart-title {{ font-size: 22px; letter-spacing: 0.14em; color: var(--muted); font-weight: 700; margin-bottom: 24px; }}
      .bars {{ display: flex; align-items: flex-end; gap: 18px; height: 300px; border-bottom: 4px solid var(--ink); }}
      .bar-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }}
      .bar {{ width: 100%; background: var(--ink); border-radius: 6px 6px 0 0; }}
      .bar-col:last-child .bar {{ background: var(--red); }}
      .bar-value {{ font-size: 26px; font-weight: 700; margin-bottom: 8px; }}
      .bar-name {{ margin-top: 12px; font-size: 22px; letter-spacing: 0.08em; color: var(--muted); font-weight: 700; }}
      .cap {{ position: absolute; left: 70px; right: 70px; bottom: 250px; font-size: 62px; line-height: 1.16; font-weight: 700; }}
      .cap .w {{ display: inline-block; transform-origin: center bottom; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
      <div class="topbar"></div>
      <div class="progress"><div class="progress-fill" id="pfill"></div></div>
      <div class="kicker">FITFUEL</div>
      {"" if DIET else '<div class="series">30-DAY BODY</div>'}
      {"" if DIET else '<div class="rail"><div class="rail-fill" id="railfill"></div><div class="rail-cap">D30</div></div>'}
      {"" if DIET else f'<div class="reps"><span class="reps-num" id="counter">00</span><span class="reps-label">{UNIT_LABEL}</span></div>'}
      <video id="body" class="clip" src="assets/body_short.mp4" data-start="0" data-duration="{total}" data-track-index="1" muted playsinline></video>
{"".join(scene_html)}
{"".join(cap_html)}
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
print(f"wrote index.html, {len(caps)} caption lines, body 0s to {total}s, total {total}s")
