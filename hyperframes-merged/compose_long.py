"""Build the merged long-form composition: stickman body + HyperFrames type.

Landscape 1920x1080. The body layer is rendered by our own rig from a
script-driven scene list (assets/body_long.mp4); HyperFrames owns the section
titles, the captions, and the three native landscape science panels.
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
    if text:
        caps.append({"start": round(sec(*match.groups()[:4]), 3), "end": round(sec(*match.groups()[4:]), 3), "text": text})

# section -> the body scene that matches what the voice is saying
SECTIONS = [
    ("THE RECOMPOSITION MYTH", 0.0, 22.0, "pushup", 4),
    ("KEEP DEFICITS SMALL", 22.0, 60.0, "squat", 14),
    ("PRIORITIZE DAILY PROTEIN", 60.0, 96.0, "curl", 12),
    ("APPLY PROGRESSIVE OVERLOAD", 96.0, 128.0, "pushup", 11),
    ("PROTECT YOUR SLEEP", 128.0, 152.0, "idle", 6),
    ("THE BOTTOM LINE", 152.0, TOTAL, "pushup", 8),
]
SCIENCE = [
    ("anatomy", 15.5, 23.5),
    ("mechanics", 97.0, 110.0),
    ("chart", 152.0, 165.0),
]

plan = [{"scene": scene, "reps": reps, "start": start, "end": round(min(end, TOTAL), 2)}
        for _, start, end, scene, reps in SECTIONS]

# each science panel carries the words being spoken while it is on screen
def narration_at(start, end):
    """The narration spoken over a panel, always ending on a complete sentence."""
    chunk = " ".join(c["text"] for c in caps if c["start"] < end and c["end"] > start).strip()
    if chunk.endswith((".", "?", "!", "\u2026")):
        return chunk
    cut = max(chunk.rfind(". "), chunk.rfind("? "), chunk.rfind("! "))
    if cut >= 100:
        return chunk[:cut + 1].strip()
    if len(chunk) > 200:
        chunk = chunk[:200].rsplit(" ", 1)[0]
    return chunk.rstrip(",;:") + "\u2026"


science_copy = {kind: narration_at(start, end) for kind, start, end in SCIENCE}
(ASSETS / "science_copy.json").write_text(json.dumps(science_copy, indent=2), encoding="utf-8")
(ASSETS / "body_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

section_html = []
for i, (title, start, end, scene, reps) in enumerate(SECTIONS):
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
for i, (kind, start, end) in enumerate(SCIENCE):
    science_html.append(
        f'    <div class="clip sci" id="sci{i}" data-start="{start}" data-duration="{round(min(end, TOTAL) - start, 2)}"'
        f' data-track-index="3"><video class="sci-video" src="assets/sci_{kind}_l.mp4" muted playsinline></video></div>'
    )

body_html = (
    f'      <video id="body" class="clip body" src="assets/body_long.mp4" data-start="0"'
    f' data-duration="{TOTAL}" data-track-index="1" muted playsinline></video>'
)

tl = []
for i, (title, start, end, scene, reps) in enumerate(SECTIONS):
    tl.append(f'  tl.fromTo("#section{i} .section-title", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {start});')
for i, cap in enumerate(caps):
    tl.append(f'  tl.fromTo("#cap{i}", {{ y: 16, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.18, ease: "power2.out" }}, {cap["start"]});')
for i, (kind, start, end) in enumerate(SCIENCE):
    tl.append(f'  tl.fromTo("#sci{i}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35, ease: "power2.out" }}, {start});')

tl.append(f'  tl.fromTo("#pfill", {{ width: 0 }}, {{ width: 1920, duration: {TOTAL}, ease: "none" }}, 0);')
for i, (title, start, end, scene, reps) in enumerate(SECTIONS):
    tl.append(f'  tl.fromTo("#ch{i} .ch-bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.4, ease: "power2.out" }}, {start});')
    tl.append(f'  tl.to("#ch{i}", {{ color: "{INK}", duration: 0.25 }}, {start});')
    tl.append(f'  tl.to("#ch{i}", {{ color: "{MUTED}", duration: 0.25 }}, {round(min(end, TOTAL) - 0.15, 2)});')
tl.append('  const clock = { v: 0 };')
tl.append(
    f'  tl.to(clock, {{ v: {TOTAL}, duration: {TOTAL}, ease: "none", '
    'onUpdate: () => {{ const s = Math.floor(clock.v); '
    'document.getElementById("clock").textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); }} }, 0);')


chapter_html = []
for i, (title, start, end, scene, reps) in enumerate(SECTIONS):
    chapter_html.append(
        f'<div class="chapter" id="ch{i}"><div class="ch-bar"></div><div class="ch-name">{title.title()}</div></div>'
    )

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
      .body {{ position: absolute; left: 110px; top: 300px; width: 470px; height: 546px; mix-blend-mode: multiply; }}
      .kicker {{ font-size: 22px; letter-spacing: 0.22em; font-weight: 700; color: var(--red); }}
      .section {{ position: absolute; top: 96px; left: 110px; width: 900px; }}
      .section-title {{ margin-top: 10px; font-size: 54px; font-weight: 700; letter-spacing: -0.01em; }}
      .cap {{ position: absolute; left: 560px; right: 460px; bottom: 96px; font-size: 62px; line-height: 1.14;
              font-weight: 700; text-align: center; }}
      .progress {{ position: absolute; top: 14px; left: 0; width: 1920px; height: 8px; background: #E7E4DE; }}
      .progress-fill {{ height: 8px; width: 0; background: var(--red); }}
      .clock {{ position: absolute; right: 90px; top: 54px; font-size: 26px; font-weight: 700; letter-spacing: 0.12em; color: var(--muted); }}
      .chapters {{ position: absolute; right: 70px; top: 130px; width: 330px; }}
      .chapter {{ display: flex; align-items: center; gap: 14px; margin-bottom: 26px; color: var(--muted); font-size: 21px; font-weight: 700; letter-spacing: 0.06em; line-height: 1.25; }}
      .ch-bar {{ flex: 0 0 auto; width: 26px; height: 4px; background: var(--red); transform-origin: left center; }}
      .ch-name {{ text-transform: uppercase; }}
      .sci {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; background: var(--ground); }}
      .sci-video {{ position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
      <div class="topbar"></div>
      <div class="progress"><div class="progress-fill" id="pfill"></div></div>
      <div class="bottombar"></div>
      <div class="clock" id="clock">00:00</div>
      <div class="chapters">{"".join(chapter_html)}</div>
{body_html}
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
print(f"wrote long.html: {len(caps)} captions, {len(SECTIONS)} sections, {len(SCIENCE)} science panels, plan={len(plan)} scenes")
