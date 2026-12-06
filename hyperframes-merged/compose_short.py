"""Build the merged HyperFrames composition: our stickman body + HyperFrames type.

Reads the Short's script and word timings, and writes index.html that lays the
rendered body video (assets/body_short.mp4, drawn by our own rig) under a
HyperFrames typographic layer: day cards, word captions, a kinetic counter and a
cumulative-volume chart. Nothing here is random or time-dependent.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
words = json.load(open("/tmp/words.json"))
script = json.load(open("/tmp/repo/output/script.json"))
scenes = script["scenes"]
durations = [4.99, 10.82, 10.73, 8.60, 9.73]
starts, acc = [], 0.0
for d in durations:
    starts.append(round(acc, 2))
    acc += d
total = round(acc, 2)

PAPER, INK, RED, MUTED = "#FCFBF9", "#16181C", "#D62027", "#73737a"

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

scene_html = []
for i, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
    extra = ""
    if i == 1:
        extra += '\n      <div class="counter-wrap"><div class="counter" id="counter">0</div><div class="counter-label">REPS BEFORE THE BURN</div></div>'
    if i == 4:
        bars = [("D1", 20), ("D7", 140), ("D14", 280), ("D30", 600)]
        rows = []
        for name, value in bars:
            h = 30 + (value / 600.0) * 285
            rows.append(
                f'<div class="bar-col"><div class="bar-value">{value}</div>'
                f'<div class="bar" style="height:{h:.0f}px"></div><div class="bar-name">{name}</div></div>'
            )
        extra += (
            '\n      <div class="chart"><div class="chart-title">TOTAL REPS, CUMULATIVE</div>'
            '<div class="bars">' + "".join(rows) + "</div></div>"
        )
    scene_html.append(
        f"""
    <div class="clip scene" id="scene{i}" data-start="{start}" data-duration="{dur}" data-track-index="0">
      <div class="day{' long' if i == 0 else ''}" id="day{i}">{scene['visual_title']}</div>
      <div class="sub" id="sub{i}">{scene['visual_subtitle'].upper()}</div>{extra}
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
for i in range(5):
    tl.append(f'  tl.fromTo("#day{i}", {{ y: 60, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {starts[i]});')
    tl.append(f'  tl.fromTo("#sub{i}", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, ease: "power3.out" }}, {round(starts[i] + 0.18, 2)});')
tl.append('  const counterObj = { v: 0 };')
tl.append(
    f'  tl.to(counterObj, {{ v: 15, duration: {durations[1] - 1.2}, ease: "none", '
    f'onUpdate: () => {{ document.getElementById("counter").textContent = Math.round(counterObj.v); }} }}, {round(starts[1] + 0.9, 2)});'
)
tl.append(
    f'  tl.fromTo(".bar", {{ scaleY: 0 }}, {{ scaleY: 1, duration: 0.55, ease: "power3.out", stagger: 0.16, '
    f'transformOrigin: "bottom center" }}, {round(starts[4] + 1.0, 2)});'
)
tl.append(f'  tl.fromTo(".bar-value", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, stagger: 0.16 }}, {round(starts[4] + 1.35, 2)});')
for i, cap in enumerate(caps):
    for j, w in enumerate(cap["words"]):
        tl.append(f'  tl.fromTo("#w{i}_{j}", {{ opacity: 0, y: 16 }}, {{ opacity: 1, y: 0, duration: 0.14, ease: "power2.out" }}, {round(w["t"], 3)});')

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
      .day {{ position: absolute; top: 330px; left: 70px; right: 70px; font-size: 104px; line-height: 1.02; font-weight: 700; letter-spacing: -0.02em; }}
      .day.long {{ font-size: 88px; }}
      .sub {{ position: absolute; top: 520px; left: 70px; right: 70px; font-size: 32px; font-weight: 700; color: var(--red); letter-spacing: 0.04em; }}
      #body {{ position: absolute; left: 90px; top: 690px; width: 900px; height: 620px; mix-blend-mode: multiply; }}
      .counter-wrap {{ position: absolute; top: 1320px; left: 70px; }}
      .counter {{ font-size: 150px; line-height: 1; font-weight: 700; color: var(--red); letter-spacing: -0.03em; }}
      .counter-label {{ font-size: 24px; letter-spacing: 0.18em; color: var(--muted); font-weight: 700; margin-top: 6px; }}
      .chart {{ position: absolute; top: 760px; left: 70px; right: 70px; }}
      .chart-title {{ font-size: 26px; letter-spacing: 0.16em; color: var(--muted); font-weight: 700; margin-bottom: 28px; }}
      .bars {{ display: flex; align-items: flex-end; gap: 34px; height: 430px; border-bottom: 4px solid var(--ink); }}
      .bar-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }}
      .bar {{ width: 100%; background: var(--ink); border-radius: 6px 6px 0 0; }}
      .bar-col:last-child .bar {{ background: var(--red); }}
      .bar-value {{ font-size: 32px; font-weight: 700; margin-bottom: 10px; }}
      .bar-name {{ margin-top: 14px; font-size: 26px; letter-spacing: 0.1em; color: var(--muted); font-weight: 700; }}
      .cap {{ position: absolute; left: 70px; right: 70px; bottom: 250px; font-size: 62px; line-height: 1.16; font-weight: 700; }}
      .cap .w {{ display: inline-block; }}
      .cap .w:nth-child(3n) {{ color: var(--red); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1080" data-height="1920">
      <div class="topbar"></div>
      <div class="kicker">FITFUEL</div>
      <div class="series">30-DAY BODY</div>
      <video id="body" class="clip" src="assets/body_short.mp4" data-start="{starts[1]}" data-duration="{round(starts[4] - starts[1], 2)}" data-track-index="1" muted playsinline></video>
{"".join(scene_html)}
{"".join(cap_html)}
      <audio id="narration" src="assets/narration.mp3" data-start="0" data-duration="{total}" data-track-index="3"></audio>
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
(ROOT / "index.html").write_text(html, encoding="utf-8")
print(f"wrote index.html, {len(caps)} caption lines, body {starts[1]}s to {starts[4]}s, total {total}s")
