"""Build the merged long-form composition: stickman body + HyperFrames type.

Landscape 1920x1080. The body layer (our rig, rendered to assets/body_short.mp4)
sits on the left in repeated clips; HyperFrames owns the section titles, the
phrase captions from the Whisper SRT, and the three science cards.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

PAPER, INK, RED, MUTED = "#FCFBF9", "#16181C", "#D62027", "#73737a"
TOTAL = 162.83
TIME = re.compile(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)")


def sec(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


caps = []
for raw in (ASSETS / "long_captions.srt").read_text(encoding="utf-8").replace("\r", "").split("\n\n"):
    lines = [l for l in raw.strip().split("\n") if l.strip()]
    if len(lines) < 2:
        continue
    match = TIME.search(" ".join(lines[:2]))
    if not match:
        continue
    text = " ".join(lines[2:]).strip()
    if not text:
        continue
    caps.append({"start": round(sec(*match.groups()[:4]), 3), "end": round(sec(*match.groups()[4:]), 3), "text": text})

SECTIONS = [
    ("THE RECOMPOSITION MYTH", 0.0, 22.0),
    ("KEEP DEFICITS SMALL", 22.0, 60.0),
    ("PRIORITIZE DAILY PROTEIN", 60.0, 96.0),
    ("APPLY PROGRESSIVE OVERLOAD", 96.0, 128.0),
    ("PROTECT YOUR SLEEP", 128.0, 152.0),
    ("THE BOTTOM LINE", 152.0, TOTAL),
]
SCIENCE = [
    ("anatomy", 61.0, 74.0, "WHERE THE WORK HAPPENS", "Protein is the raw material your body rebuilds muscle from, and a deficit makes it scarce."),
    ("mechanics", 97.0, 110.0, "FORM: ELBOW ANGLE THROUGH THE REP", "Overload means a little more than last time: one more rep, a cleaner rep, a little more load."),
    ("chart", 152.0, 165.0, "WEEKLY VOLUME CLIMBS", "Small increases, week after week, are what move the line."),
]

section_html = []
for i, (title, start, end) in enumerate(SECTIONS):
    section_html.append(
        f'    <div class="clip section" id="section{i}" data-start="{start}" data-duration="{round(end - start, 2)}"'
        f' data-track-index="0"><div class="kicker">THE SCIENCE</div><div class="section-title">{title}</div></div>'
    )

cap_html = []
for i, cap in enumerate(caps):
    cap_html.append(
        f'    <div class="clip cap" id="cap{i}" data-start="{cap["start"]}" data-duration="{round(cap["end"] - cap["start"], 3)}"'
        f' data-track-index="2">{cap["text"]}</div>'
    )

science_html = []
for i, (kind, start, end, title, body) in enumerate(SCIENCE):
    science_html.append(
        f"""    <div class="clip sci" id="sci{i}" data-start="{start}" data-duration="{round(min(end, TOTAL) - start, 2)}" data-track-index="3">
      <img class="sci-img" src="assets/sci_{kind}.png" />
      <div class="sci-copy"><div class="sci-kicker">THE SCIENCE</div><div class="sci-title">{title}</div><div class="sci-body">{body}</div></div>
    </div>"""
    )

# body clips: the 44.9 s loop, repeated to cover the film
body_html = []
cursor = 0.0
while cursor < TOTAL - 0.2:
    length = min(44.9, TOTAL - cursor)
    body_html.append(
        f'      <video id="body{int(cursor)}" class="clip body" src="assets/body_short.mp4" data-start="{round(cursor, 2)}"'
        f' data-duration="{round(length, 2)}" data-track-index="1" muted playsinline></video>'
    )
    cursor += 44.9

tl = []
for i, (title, start, end) in enumerate(SECTIONS):
    tl.append(f'  tl.fromTo("#section{i} .section-title", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {start});')
for i, cap in enumerate(caps):
    tl.append(f'  tl.fromTo("#cap{i}", {{ y: 14, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.18, ease: "power2.out" }}, {cap["start"]});')
for i, (kind, start, end, title, body) in enumerate(SCIENCE):
    tl.append(f'  tl.fromTo("#sci{i}", {{ opacity: 0, x: 40 }}, {{ opacity: 1, x: 0, duration: 0.45, ease: "power3.out" }}, {start});')

html = f"""<!doctype html>
<html lang="en" data-resolution="landscape">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="assets/gsap.min.js"></script>
    <style>
      :root {{ --ground: {PAPER}; --ink: {INK}; --red: {RED}; --muted: {MUTED};
              --font-display: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: var(--ground); }}
      #root {{ position: relative; width: 1920px; height: 1080px; background: var(--ground);
               font-family: var(--font-display); color: var(--ink); }}
      .topbar {{ position: absolute; top: 0; left: 0; width: 1920px; height: 14px; background: var(--red); }}
      .bottombar {{ position: absolute; bottom: 0; left: 0; width: 1920px; height: 10px; background: var(--ink); }}
      .body {{ position: absolute; left: 40px; top: 300px; width: 1000px; height: 690px; mix-blend-mode: multiply; }}
      .kicker {{ font-size: 22px; letter-spacing: 0.22em; font-weight: 700; color: var(--red); }}
      .section {{ position: absolute; top: 120px; left: 70px; }}
      .section-title {{ margin-top: 10px; font-size: 52px; font-weight: 700; letter-spacing: -0.01em; }}
      .cap {{ position: absolute; left: 1080px; right: 80px; top: 420px; font-size: 46px; line-height: 1.2; font-weight: 700; }}
      .sci {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; background: var(--ground); }}
      .sci-img {{ position: absolute; right: 90px; top: 90px; height: 900px; }}
      .sci-copy {{ position: absolute; left: 90px; top: 300px; width: 800px; }}
      .sci-kicker {{ font-size: 22px; letter-spacing: 0.22em; font-weight: 700; color: var(--red); }}
      .sci-title {{ margin-top: 12px; font-size: 56px; font-weight: 700; line-height: 1.08; }}
      .sci-body {{ margin-top: 22px; font-size: 30px; line-height: 1.35; color: var(--muted); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
      <div class="topbar"></div>
      <div class="bottombar"></div>
{"".join(body_html)}
{"".join(section_html)}
{"".join(cap_html)}
{"".join(science_html)}
      <audio id="narration" src="assets/long_narration.mp3" data-start="0" data-duration="{TOTAL}" data-track-index="4"></audio>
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
(ROOT / "long.html").write_text(html, encoding="utf-8")
print(f"wrote long.html: {len(caps)} captions, {len(body_html)} body clips, {len(SCIENCE)} science cards, {TOTAL}s")
