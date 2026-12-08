"""Write the cinematic HyperFrames composition for one Short.

Same renderer and the same word timings as the current look; what changes is the
design: a filmed plate per beat instead of the flat page, a lit panel with the
heading and the figure above the presenter, captions clear of the Shorts UI, and
camera motion on every scene.

Motion (approved 2026-12-07): a slow dolly on the plate, a foreground layer cut
from the same frame travelling faster so the room separates into depth, the lamp
breathing, and the panel settling in. All of it is a CSS transform animated by
GSAP, which the browser rasterises at sub-pixel precision. An ffmpeg zoompan on
a 1080-wide frame snaps to whole pixels and reads as camera shake, which is what
the owner rejected; build.py measures the jitter on every render to keep it out.

The opening beat carries the hook inside the scene: two states side by side in
the same gym with the same character and the same light, and no panel over the
picture. Owner's instruction, 2026-12-08.
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

FIGURES = ("curve", "bars", "loop")

# Camera move per scene. The plate creeps; the foreground travels further, which
# is what sells the depth. Values are the approved sample, unchanged.
DOLLY_SCALE = 1.055
DOLLY_X = -10
DOLLY_Y = 4
FG_SCALE = 1.10
FG_X = -22
FG_Y = -14
LAMP_CYCLE = 0.42

# Beat 4 pulls back instead of pushing in, so five beats on one plate do not
# read as the same shot five times.
PULL_BACK = {3: (1.06, 1.0)}

CSS = """
:root{--red:#ff5a52;--amber:#ffb070;--paper:#fbf3e6;--muted:#a9a29a}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:#05060a}
#root{position:relative;width:1080px;height:1920px;overflow:hidden;
  font-family:"DejaVu Sans","Liberation Sans",Arial,sans-serif}
.scene-img{position:absolute;left:0;top:0;width:1080px;height:1920px;object-fit:cover;
  transform-origin:52% 44%;will-change:transform}
.fg{position:absolute;left:0;top:0;width:1080px;height:1920px;transform-origin:0% 60%;
  will-change:transform;pointer-events:none}
.lamp{position:absolute;left:-60px;top:-60px;width:760px;height:760px;border-radius:50%;
  pointer-events:none;background:radial-gradient(closest-side,rgba(255,178,104,.30),
  rgba(255,178,104,0) 72%);mix-blend-mode:screen}
.panel{position:absolute;left:64px;top:48px;width:800px;padding:20px 38px;border-radius:12px;
  display:flex;gap:28px;align-items:center;justify-content:space-between;
  background:linear-gradient(135deg,rgba(14,18,22,.66),rgba(8,10,12,.82));
  border:1px solid rgba(255,190,120,.34);
  box-shadow:0 30px 80px rgba(0,0,0,.7),0 0 60px rgba(255,160,90,.12)}
.kicker{font-size:22px;letter-spacing:.22em;color:var(--red);font-weight:700}
.head{margin-top:12px;font-size:56px;line-height:1.04;font-weight:700;color:var(--paper);
  letter-spacing:-.02em;text-shadow:0 0 30px rgba(255,170,100,.25)}
.sub{margin-top:12px;font-size:26px;letter-spacing:.05em;color:var(--amber);font-weight:700}
.cap{position:absolute;left:60px;right:250px;bottom:400px;font-size:54px;line-height:1.16;
  font-weight:700;color:#fff;text-shadow:0 3px 16px rgba(0,0,0,.95),0 0 40px rgba(0,0,0,.85)}
.cap .w{display:inline-block}
.count{position:absolute;left:70px;bottom:585px;font-size:40px;font-weight:700;color:var(--red);
  letter-spacing:.04em;text-shadow:0 2px 12px rgba(0,0,0,.9)}
.vig{position:absolute;inset:0;pointer-events:none;
  background:radial-gradient(120% 88% at 46% 42%,rgba(0,0,0,0) 40%,rgba(0,0,0,.62) 80%,rgba(0,0,0,.9) 100%)}
.grain{position:absolute;inset:0;pointer-events:none;opacity:.10;mix-blend-mode:overlay;
  background-image:url("assets/grain.png");background-size:300px 300px}
"""


def figure(kind: str) -> str:
    line = "#cfc6b8"
    if kind == "bars":
        return (
            f'<svg viewBox="0 0 520 250" width="340" height="163">'
            f'<line x1="0" y1="230" x2="520" y2="230" stroke="{line}" stroke-width="3"/>'
            '<rect x="60" y="110" width="120" height="120" fill="#9aa4ad" rx="4"/>'
            '<rect x="300" y="40" width="120" height="190" fill="#ff5a52" rx="4"/>'
            '<text x="120" y="98" text-anchor="middle" font-size="26" font-weight="700" '
            'fill="#e8e0d2" font-family="DejaVu Sans">STILL</text>'
            '<text x="360" y="28" text-anchor="middle" font-size="26" font-weight="700" '
            'fill="#e8e0d2" font-family="DejaVu Sans">MOVING</text></svg>'
        )
    if kind == "loop":
        return (
            f'<svg viewBox="0 0 520 250" width="340" height="163">'
            '<circle cx="150" cy="125" r="86" fill="none" stroke="#9aa4ad" stroke-width="9"/>'
            '<path d="M150 39 A 86 86 0 0 1 236 125" fill="none" stroke="#ff5a52" stroke-width="9"/>'
            '<path d="M236 125 l -18 -11 l 4 23 z" fill="#ff5a52"/>'
            f'<line x1="300" y1="125" x2="430" y2="125" stroke="{line}" stroke-width="6"/>'
            f'<path d="M430 125 l -18 -12 l 0 24 z" fill="{line}"/>'
            '<text x="150" y="134" text-anchor="middle" font-size="28" font-weight="700" '
            'fill="#e8e0d2" font-family="DejaVu Sans">FLOW</text></svg>'
        )
    return (
        f'<svg viewBox="0 0 520 250" width="340" height="163">'
        f'<line x1="0" y1="230" x2="520" y2="230" stroke="{line}" stroke-width="3"/>'
        f'<line x1="0" y1="230" x2="0" y2="0" stroke="{line}" stroke-width="3"/>'
        '<path d="M6 24 C90 40,150 96,210 140 C280 190,360 214,508 222" fill="none" '
        'stroke="#9aa4ad" stroke-width="9" stroke-linecap="round"/>'
        '<path d="M6 24 C120 60,220 150,300 196 C380 226,440 228,508 229" fill="none" '
        'stroke="#ff5a52" stroke-width="9" stroke-linecap="round"/></svg>'
    )


def heading_for(scene: dict) -> str:
    for key in ("visual_title", "title", "heading", "day_title"):
        value = str(scene.get(key) or "").strip()
        if value:
            return value
    words = str(scene.get("narration", "")).split()
    return " ".join(words[:3]).capitalize()


def subtitle_for(scene: dict) -> str:
    for key in ("subtitle", "sub", "tag"):
        value = str(scene.get(key) or "").strip()
        if value:
            return value.upper()
    return ""


def chunks(words, size=3):
    return [words[i:i + size] for i in range(0, len(words), size)]


def foreground_layer(plate: Path, out_path: Path, width: int = 250,
                     blur: int = 14, brightness: float = 0.45) -> Path:
    """Cut the near edge of the frame into a soft foreground layer.

    The left column of the frame is what the camera would pass closest to: the
    dumbbell rack. Blurring and darkening it and feathering its inner edge lets
    it travel faster than the plate without a visible seam, which is what turns
    one flat card into two planes. The hook beat keeps the band narrow so it
    never eats the character on the left of the split.
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    image = Image.open(plate).convert("RGB").resize((1080, 1920), Image.LANCZOS)
    band = image.crop((0, 760, width, 1920)).convert("RGBA")
    band = band.filter(ImageFilter.GaussianBlur(blur))
    band = ImageEnhance.Brightness(band).enhance(brightness)
    mask = Image.new("L", band.size, 0)
    draw = ImageDraw.Draw(mask)
    feather = max(60, int(band.size[0] * 0.85))
    for i in range(feather):
        draw.line([(band.size[0] - i, 0), (band.size[0] - i, band.size[1])],
                  fill=int(255 * (i / feather)))
    for i in range(90):
        draw.line([(0, i), (band.size[0], i)], fill=int(255 * (i / 90)))
    band.putalpha(mask)
    canvas = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    canvas.alpha_composite(band, (0, 760))
    canvas.save(out_path)
    return out_path


def build_composition(script: dict, audio: list, words: list, plates: list[Path],
                      out_dir: Path) -> Path:
    scenes = script["scenes"]
    durations = [round(float(item["seconds"]), 2) for item in audio][: len(scenes)]
    starts, acc = [], 0.0
    for d in durations:
        starts.append(round(acc, 3))
        acc += d
    total = round(acc, 3)

    out_dir.mkdir(parents=True, exist_ok=True)
    assets = out_dir / "assets"
    assets.mkdir(exist_ok=True)
    shutil.copyfile(Path(__file__).resolve().parent.parent / "gsap.min.js", assets / "gsap.min.js")
    _write_grain(assets / "grain.png")
    for i, plate_path in enumerate(plates):
        shutil.copyfile(plate_path, assets / f"scene{i + 1}.png")
        if i:
            # The hook beat keeps the frame clean: its two boards are already the
            # foreground, and a second plane over them would double the room.
            foreground_layer(plate_path, assets / f"fg{i + 1}.png")

    scene_html, cap_html, panel_html, tl = [], [], [], []
    tl.append(f'tl.fromTo("#lamp", {{opacity:.72}}, {{opacity:1, duration:{LAMP_CYCLE}, '
              f'yoyo:true, repeat:-1, ease:"sine.inOut"}}, 0);')

    for i, (scene, start, dur) in enumerate(zip(scenes, starts, durations)):
        scene_html.append(
            f'<img class="clip scene-img" id="img{i}" src="assets/scene{i + 1}.png" '
            f'data-start="{start}" data-duration="{dur}" data-track-index="0">'
        )
        if i:
            scene_html.append(
                f'<img class="clip fg" id="fg{i}" src="assets/fg{i + 1}.png" '
                f'data-start="{start}" data-duration="{dur}" data-track-index="3">'
            )
        if i:
            # Beat 1 carries the hook inside the scene and takes no panel, so the
            # two states are the first thing the viewer sees.
            panel_html.append(
                f'<div class="clip panel" id="panel{i}" data-start="{start}" data-duration="{dur}" '
                f'data-track-index="1"><div><div class="kicker">FITFUEL &middot; 30-DAY BODY</div>'
                f'<div class="head">{html.escape(heading_for(scene))}</div>'
                f'<div class="sub">{html.escape(subtitle_for(scene))}</div></div>'
                f'{figure(FIGURES[i % len(FIGURES)])}</div>'
            )
            tl.append(
                f'tl.fromTo("#panel{i}", {{opacity:0, y:-26, scale:.985}}, '
                f'{{opacity:1, y:0, scale:1, duration:0.55, ease:"power3.out"}}, {start + 0.1});'
            )
        # the dolly: the plate creeps, the foreground travels further
        from_scale, to_scale = PULL_BACK.get(i, (1.0, DOLLY_SCALE))
        tl.append(
            f'tl.fromTo("#img{i}", {{scale:{from_scale}, x:0, y:0}}, '
            f'{{scale:{to_scale}, x:{DOLLY_X}, y:{DOLLY_Y}, duration:{dur}, ease:"none"}}, {start});'
        )
        if i:
            tl.append(
                f'tl.fromTo("#fg{i}", {{scale:1.0, x:0, y:0}}, '
                f'{{scale:{FG_SCALE}, x:{FG_X}, y:{FG_Y}, duration:{dur}, ease:"none"}}, {start});'
            )

    for ci, chunk in enumerate(chunks(words)):
        first = chunk[0]["t"]
        last = chunk[-1]
        end = round(last["t"] + max(last["d"], 0.18) + 0.06, 3)
        end = min(end, total)
        if end <= first:
            continue
        spans = "".join(
            f'<span class="w" id="w{ci}_{k}">{html.escape(str(w["w"]))}</span> '
            for k, w in enumerate(chunk)
        )
        cap_html.append(
            f'<div class="clip cap" id="cap{ci}" data-start="{first}" '
            f'data-duration="{round(end - first, 3)}" data-track-index="2">{spans}</div>'
        )
        tl.append(
            f'tl.fromTo("#cap{ci}", {{opacity:0, y:14}}, '
            f'{{opacity:1, y:0, duration:0.18, ease:"power2.out"}}, {first});'
        )
        for k, w in enumerate(chunk):
            wt = round(float(w["t"]), 3)
            tl.append(f'tl.to("#w{ci}_{k}", {{color:"#ffcf5a", duration:0.10, ease:"none"}}, {wt});')
            tl.append(f'tl.to("#w{ci}_{k}", {{color:"#ffffff", duration:0.10, ease:"none"}}, '
                      f'{round(wt + 0.20, 3)});')

    doc = f"""<!doctype html>
<html lang="en" data-resolution="portrait">
<head><meta charset="UTF-8"><meta name="viewport" content="width=1080, height=1920">
<script src="assets/gsap.min.js"></script><style>{CSS}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{total}"
 data-width="1080" data-height="1920">
{chr(10).join(scene_html)}
<div class="lamp" id="lamp"></div>
{chr(10).join(panel_html)}
{chr(10).join(cap_html)}
<div class="count" id="count">01 DAYS</div>
<div class="vig"></div><div class="grain"></div>
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{paused: true}});
{chr(10).join(tl)}
tl.set("#count", {{opacity: 0}}, 0);
tl.to("#count", {{opacity: 1, duration: 0.4, ease: "none"}}, {starts[1] if len(starts) > 1 else 0});
const dayObj = {{v: 1}};
tl.to(dayObj, {{v: 30, duration: {total}, ease: "none", onUpdate: () => {{
  document.getElementById("count").textContent =
    String(Math.round(dayObj.v)).padStart(2, "0") + " DAYS";
}}}}, 0);
window.__timelines["main"] = tl;
tl.seek(0);
</script></body></html>"""
    index = out_dir / "index.html"
    index.write_text(doc, encoding="utf-8")
    (out_dir / "hyperframes.json").write_text(
        json.dumps({"composition": "index.html", "width": 1080, "height": 1920, "fps": 30}),
        encoding="utf-8",
    )
    print(f"CINEMATIC: composition {len(scenes)} scenes, {len(cap_html)} caption beats, {total}s")
    return index


def _write_grain(path: Path) -> None:
    """One static grain tile: generated once and held, so it cannot shimmer."""
    try:
        import random

        from PIL import Image

        random.seed(7)
        img = Image.new("L", (300, 300))
        img.putdata([random.randint(90, 170) for _ in range(300 * 300)])
        img.convert("RGB").save(path)
        return
    except Exception:
        pass
    path.write_bytes(b"")
