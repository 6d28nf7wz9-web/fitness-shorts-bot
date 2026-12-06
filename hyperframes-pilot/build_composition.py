"""Build the HyperFrames pilot composition for one existing Short script.

Reads the word timings from the Short's ASS captions and the scene script, and
writes a single deterministic index.html (no network, no randomness).
"""
import json
from pathlib import Path

words = json.load(open("/tmp/words.json"))
script = json.load(open("/tmp/repo/output/script.json"))
scenes = script["scenes"]
durations = [4.99, 10.82, 10.73, 8.60, 9.73]
starts = []
acc = 0.0
for d in durations:
    starts.append(round(acc, 2))
    acc += d
total = round(acc, 2)

# group words into caption lines of at most 20 characters / 4 words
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

PAPER = "#FCFBF9"
INK = "#16181C"
RED = "#D62027"

scene_html = []
for i, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
    label = scene["visual_title"]
    sub = scene["visual_subtitle"]
    extra = ""
    if i >= 1:
        day_pct = {1: 100 / 30, 2: 7 / 30 * 100, 3: 14 / 30 * 100, 4: 100.0}[i]
        extra += (
            f'\n      <div class="track"><div class="track-fill" id="fill{i}" style="width:{day_pct:.2f}%"></div>'
            f'<div class="dot" id="dot{i}" style="left:calc({day_pct:.2f}% - 11px)"></div></div>'
        )
    if i == 1:
        extra = """
      <div class="counter-wrap">
        <div class="counter" id="counter">0</div>
        <div class="counter-label">REPS BEFORE THE BURN</div>
      </div>"""
    elif i == 4:
        bars = [("D1", 20), ("D7", 140), ("D14", 280), ("D30", 600)]
        rows = []
        for name, value in bars:
            h = 30 + (value / 600.0) * 285
            rows.append(
                f'<div class="bar-col"><div class="bar-value">{value}</div>'
                f'<div class="bar" style="height:{h:.0f}px"></div><div class="bar-name">{name}</div></div>'
            )
        extra = (
            '\n      <div class="chart"><div class="chart-title">TOTAL REPS, CUMULATIVE</div>'
            '<div class="bars">' + "".join(rows) + "</div></div>"
        )
    scene_html.append(
        f"""
    <div class="clip scene" id="scene{i}" data-start="{start}" data-duration="{dur}" data-track-index="0">
      <div class="day{' long' if i == 0 else ''}" id="day{i}">{label}</div>
      <div class="sub" id="sub{i}">{sub.upper()}</div>{extra}
    </div>"""
    )

cap_html = []
for i, cap in enumerate(caps):
    spans = "".join(f'<span class="w" id="w{i}_{j}">{w["w"]}</span> ' for j, w in enumerate(cap["words"]))
    cap_html.append(
        f'    <div class="clip cap" id="cap{i}" data-start="{cap["start"]}" data-duration="{round(cap["end"] - cap["start"], 3)}"'
        f' data-track-index="1">{spans}</div>'
    )

tl = []
for i in range(5):
    tl.append(
        f'  tl.fromTo("#day{i}", {{ y: 60, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {starts[i]});'
    )
    tl.append(
        f'  tl.fromTo("#sub{i}", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }}, {round(starts[i] + 0.18, 2)});'
    )
for i in range(1, 5):
    tl.append(f'  tl.fromTo("#fill{i}", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.7, ease: "power2.out", transformOrigin: "left center" }}, {round(starts[i] + 0.35, 2)});')
    tl.append(f'  tl.fromTo("#dot{i}", {{ opacity: 0, scale: 0.4 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }}, {round(starts[i] + 0.9, 2)});')
# kinetic number in scene 2
tl.append('  const counterObj = { v: 0 };')
tl.append(
    f'  tl.to(counterObj, {{ v: 15, duration: {durations[1] - 1.2}, ease: "none", '
    f'onUpdate: () => {{ document.getElementById("counter").textContent = Math.round(counterObj.v); }} }}, {round(starts[1] + 0.9, 2)});'
)
# chart bars in scene 5
tl.append(
    f'  tl.fromTo(".bar", {{ scaleY: 0 }}, {{ scaleY: 1, duration: 0.55, ease: "power3.out", stagger: 0.16, '
    f'transformOrigin: "bottom center" }}, {round(starts[4] + 1.0, 2)});'
)
tl.append(
    f'  tl.fromTo(".bar-value", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, stagger: 0.16 }}, {round(starts[4] + 1.35, 2)});'
)
# caption words
for i, cap in enumerate(caps):
    for j, w in enumerate(cap["words"]):
        tl.append(
            f'  tl.fromTo("#w{i}_{j}", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.14, ease: "power2.out" }}, {round(w["t"], 3)});'
        )

html = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="assets/gsap.min.js"></script>
    <style>
      :root {{
        --ground: {PAPER};
        --ink: {INK};
        --red: {RED};
        --font-display: "DejaVu Sans", "Liberation Sans", Arial, sans-serif;
      }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: var(--ground); }}
      #root {{ position: relative; width: 1080px; height: 1920px; font-family: var(--font-display); background: var(--ground); color: var(--ink); }}
      .topbar {{ position: absolute; top: 0; left: 0; width: 1080px; height: 14px; background: var(--red); }}
      .kicker {{ position: absolute; top: 200px; left: 70px; font-size: 26px; letter-spacing: 0.22em; font-weight: 700; color: var(--red); }}
      .series {{ position: absolute; top: 246px; left: 70px; font-size: 22px; letter-spacing: 0.16em; color: #73737a; }}
      .scene {{ position: absolute; inset: 0; }}
      .day {{ position: absolute; top: 360px; left: 70px; right: 70px; font-size: 116px; line-height: 1.02; font-weight: 700; letter-spacing: -0.02em; }}
      .day.long {{ font-size: 92px; }}
      .track {{ position: absolute; top: 670px; left: 70px; width: 940px; height: 10px; background: #E8E6E2; border-radius: 5px; }}
      .track-fill {{ height: 10px; background: var(--red); border-radius: 5px; }}
      .dot {{ position: absolute; top: -6px; width: 22px; height: 22px; border-radius: 50%; background: var(--red); }}
      .sub {{ position: absolute; top: 580px; left: 70px; right: 70px; font-size: 34px; font-weight: 700; color: var(--red); letter-spacing: 0.04em; }}
      .counter-wrap {{ position: absolute; top: 820px; left: 70px; right: 70px; }}
      .counter {{ font-size: 420px; line-height: 0.9; font-weight: 700; color: var(--red); letter-spacing: -0.04em; }}
      .counter-label {{ margin-top: 10px; font-size: 30px; letter-spacing: 0.18em; color: #73737a; font-weight: 700; }}
      .chart {{ position: absolute; top: 800px; left: 70px; right: 70px; }}
      .chart-title {{ font-size: 26px; letter-spacing: 0.16em; color: #73737a; font-weight: 700; margin-bottom: 28px; }}
      .bars {{ display: flex; align-items: flex-end; gap: 34px; height: 430px; border-bottom: 4px solid var(--ink); }}
      .bar-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }}
      .bar {{ width: 100%; background: var(--ink); border-radius: 6px 6px 0 0; }}
      .bar-col:last-child .bar {{ background: var(--red); }}
      .bar-value {{ font-size: 32px; font-weight: 700; margin-bottom: 10px; }}
      .bar-name {{ margin-top: 14px; font-size: 26px; letter-spacing: 0.1em; color: #73737a; font-weight: 700; }}
      .bar-col {{ position: relative; }}
      .cap {{ position: absolute; left: 70px; right: 70px; bottom: 320px; font-size: 66px; line-height: 1.16; font-weight: 700; letter-spacing: -0.01em; }}
      .cap .w {{ display: inline-block; }}
      .cap .w:nth-child(3n) {{ color: var(--red); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
      <div class="topbar"></div>
      <div class="kicker">FITFUEL</div>
      <div class="series">30-DAY BODY</div>
{"".join(scene_html)}
{"".join(cap_html)}
      <audio id="narration" src="assets/narration.mp3" data-start="0" data-duration="{total}" data-track-index="2"></audio>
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

out = Path("/tmp/repo/hyperframes-pilot/index.html")
out.write_text(html, encoding="utf-8")
print(f"wrote {out} ({len(html)} bytes), {len(caps)} caption lines, total {total}s")
