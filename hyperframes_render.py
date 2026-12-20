"""Render Gemini scene visuals and matching Pixabay footage through HyperFrames.

The legacy FFmpeg caption/audio mixer remains responsible for word-level subtitles
and sound. HyperFrames owns the complete visual timeline and safe typography.
"""
import html
import json
import os
import re
import subprocess
import shutil
from pathlib import Path

from visual_engine import build_visual_panel, visual_css
from scene_presentation_director import direct_scenes

ROOT = Path("output/hyperframes")
W, H, FPS = 1080, 1920, 30
SAFE_TITLE_WIDTH = 880
SAFE_SUB_WIDTH = 820
def wrap_words(text, limit):
    words = re.sub(r"\s+", " ", str(text or "")).strip().split()
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) > limit and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def fit_text(text, max_lines, max_chars, base, minimum):
    """Fit overlay copy to a hard line limit so it cannot collide with captions."""
    hard_lines = min(4, max(1, max_lines + 1))
    lines = wrap_words(text, max_chars)
    size = base

    if len(lines) > hard_lines:
        size = max(minimum, int(base * hard_lines / len(lines)))
        effective_chars = max(max_chars, int(max_chars * base / size))
        lines = wrap_words(text, effective_chars)
    else:
        effective_chars = max_chars

    if len(lines) > hard_lines:
        # Visual labels are summaries; keep narration intact but bound on-screen
        # copy to its safe box rather than allowing text to spill into captions.
        lines = lines[:hard_lines]
        last = lines[-1].rstrip()
        if len(last) >= effective_chars:
            last = last[:effective_chars - 1].rstrip()
        lines[-1] = last.rstrip(" .") + "…"

    return lines, size


HOOK_MAX_WORDS = 6
HOOK_SIZE = 110
PUSH_IN_SECONDS = 0.5
PUSH_IN_ZOOM = 1.06


HOOK_WHOLE_MAX_WORDS = 11
_DANGLING = set("""a an the of to in on at by for with from into onto over under about as and or but nor so if than that
this these those my your our their its his her is are was were be been being do does did can could will would should may might must
has have had not no actually really just also very more most less improve improves help helps boost boosts affect affects increase
increases decrease reduce reduces build builds change changes make makes cause causes get gets give gives need needs keep keeps
hurt hurts burn burns stop stops lose loses gain gains support supports trigger triggers follow subscribe like watch try""".split())


def _dangling(words):
    """True when a hook ends on an article, preposition, conjunction, auxiliary or bare verb."""
    if not words:
        return True
    return re.sub(r"[^a-z']", "", words[-1].lower()) in _DANGLING


def hook_text(script, scenes):
    """Opening promise as a complete sentence: authored hook, else first narration sentence."""
    raw = str(script.get("hook") or "").strip()
    if not raw and scenes:
        raw = str(scenes[0].get("narration") or "").strip()
    raw = re.split(r"(?<=[.!?])\s", raw)[0] if raw else raw
    mark = raw[-1] if raw and raw[-1] in "?!" else ""
    dash = r"\s*[\u2012-\u2015\u2212]+\s*|\s+-+\s+|--+"
    whole = re.sub(r"[{}<>]", "", re.sub(dash, " ", raw)).split()
    first = re.sub(r"[{}<>]", "", re.split(dash, raw, maxsplit=1)[0]).split()
    if len(whole) <= HOOK_WHOLE_MAX_WORDS:
        # Short enough to keep whole (5 lines max): never leave a fragment.
        words = whole
    elif len(first) >= 3 and not _dangling(first) and len(first) <= HOOK_MAX_WORDS + 2:
        # Long line: the first clause only if it stands alone on a noun or complete thought.
        words, mark = first, ""
    else:
        words = whole[:HOOK_MAX_WORDS + 2]
        while len(words) > 3 and _dangling(words):
            words.pop()
        if len(words) < len(whole):
            mark = ""
    text = " ".join(words).upper().rstrip(".,;:?!")
    return text + mark


def push_in(src, dst, seconds=PUSH_IN_SECONDS, zoom=PUSH_IN_ZOOM):
    """Bake a 1.00 -> zoom push-in over the first `seconds`, then hold."""
    z = f"1+{zoom - 1:.4f}*min(t/{seconds},1)"
    vf = (
        f"scale=w='trunc({W}*({z})/2)*2':h='trunc({H}*({z})/2)*2':eval=frame,"
        f"crop={W}:{H},setsar=1"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-an", "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", str(dst)],
        check=True,
    )


HOOK_MAX_LINES = 5
HOOK_MIN_SIZE = 78
HOOK_WIDTH = 840


def hook_layout(text):
    """Largest font size (<=HOOK_SIZE) whose wrap fits in HOOK_MAX_LINES lines."""
    size = HOOK_SIZE
    while True:
        chars = max(6, int(HOOK_WIDTH / (size * 0.64)))
        lines = wrap_words(text, chars)
        if len(lines) <= HOOK_MAX_LINES or size <= HOOK_MIN_SIZE:
            return lines, size
        size -= 4


def hook_html(text, top=False):
    lines, size = hook_layout(text)
    body = "<br>".join(html.escape(x) for x in lines)
    return f'<div class="hookbox{" top" if top else ""}"><div class="hook" style="font-size:{size}px">{body}</div></div>'



# Stylesheet FF-4/FF-7: median shot at or under 2.0 s, hard ceiling 3.0 s, and a
# visible change every shot. Each scene is cut into equal parts no longer than
# MAX_SHOT, and consecutive parts are framed differently so the cut is visible.
MAX_SHOT = 2.0
_CROP_VARIANTS = (
    "",
    "crop=trunc(iw*0.86/2)*2:trunc(ih*0.86/2)*2,scale=%d:%d,setsar=1" % (W, H),
    "crop=trunc(iw*0.86/2)*2:trunc(ih*0.86/2)*2:trunc(iw*0.07/2)*2:trunc(ih*0.07/2)*2,scale=%d:%d,setsar=1" % (W, H),
)


def split_shots(src, assets, index, dur):
    """Cut one scene clip into shots of <=MAX_SHOT seconds with alternating framing."""
    count = max(1, int(-(-dur // MAX_SHOT)))
    shot = dur / count
    if count == 1:
        return [(src, shot)]
    parts = []
    for j in range(count):
        dst = assets / f"scene_{index}_shot{j + 1}.mp4"
        variant = _CROP_VARIANTS[j % len(_CROP_VARIANTS)]
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{j * shot:.3f}", "-t", f"{shot:.3f}",
               "-i", str(src), "-an"]
        if variant:
            cmd += ["-vf", variant]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-r", str(FPS), str(dst)]
        subprocess.run(cmd, check=True)
        parts.append((dst, shot))
    return parts


def sides_html(sides):
    """Both sides of the comparison labelled on screen at the same moment (FF-6)."""
    if not isinstance(sides, dict):
        return ""
    a = str((sides.get("a") or {}).get("label") or "").strip()
    b = str((sides.get("b") or {}).get("label") or "").strip()
    if not a or not b:
        return ""
    return (
        '<div class="plates">'
        f'<div class="plate left">{html.escape(a.upper())}</div>'
        f'<div class="plate right">{html.escape(b.upper())}</div>'
        "</div>"
    )



def _side_labels(script):
    sides = script.get("sides")
    if not isinstance(sides, dict):
        return None
    a = str((sides.get("a") or {}).get("label") or "").strip()
    b = str((sides.get("b") or {}).get("label") or "").strip()
    if not a or not b:
        return None
    return a, b, str(sides.get("verdict") or "").strip().lower()


def devices_html(script, scene_no, scene_count, points_total, points_done, is_last):
    """The open counter and the fixed comparison board.

    Counter: how many points the Short makes, then how many are done, visible
    from the first frame. Board: both sides named, fixed in place for the whole
    Short, filling its progress bar as the Short runs and marking the winning
    side on the verdict. Both sit below the caption band and above the very
    bottom edge, so they never cover captions or the subject.
    """
    labels = _side_labels(script)
    if labels is None:
        return ""
    a, b, verdict = labels
    both = verdict in ("no_difference", "not_enough_evidence")
    win_a = " win" if is_last and (both or verdict == "a") else ""
    win_b = " win" if is_last and (both or verdict == "b") else ""
    counter = ""
    if points_total > 0:
        if scene_no == 1:
            counter = '<div class="counter">%d POINTS</div>' % points_total
        elif 2 <= scene_no <= 1 + points_total:
            counter = '<div class="counter">%d/%d</div>' % (points_done, points_total)
    progress = 100.0 * scene_no / max(scene_count, 1)
    return (
        counter
        + '<div class="board"><div class="cell%s">%s</div><div class="cell%s">%s</div></div>'
        % (win_a, html.escape(a.upper()), win_b, html.escape(b.upper()))
        + '<div class="boardbar"><i style="width:%.0f%%"></i></div>' % progress
    )


def main():
    with open("output/script.json", encoding="utf-8") as f:
        script = json.load(f)
    with open("output/audio_info.json", encoding="utf-8") as f:
        audio = json.load(f)
    scenes = direct_scenes(script.get("scenes", []))
    if not scenes or len(scenes) != len(audio):
        raise SystemExit("HyperFrames: scene/audio count mismatch")

    ROOT.mkdir(parents=True, exist_ok=True)
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    total = sum(float(x["seconds"]) for x in audio)
    try:
        with open("output/clips_info.json", encoding="utf-8") as f:
            clip_meta = {int(x["scene"]): x for x in json.load(f)}
    except (OSError, ValueError, TypeError, KeyError):
        clip_meta = {}
    css = """
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#07111d;color:#f5f8ff;font-family:Arial,'DejaVu Sans',sans-serif}
#root{position:relative;width:1080px;height:1920px;overflow:hidden;background:#07111d}
.bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;filter:brightness(.48) saturate(.78)}
.bg.anatomy{filter:brightness(.84) saturate(1.05)}
.bg.stick{filter:none}
.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(4,10,18,.82) 0%,rgba(5,13,23,.20) 34%,rgba(5,13,23,.30) 58%,rgba(4,10,18,.88) 100%)}
.shade.anatomy-shade{background:linear-gradient(180deg,rgba(4,10,18,.48) 0%,rgba(5,13,23,.05) 38%,rgba(5,13,23,.10) 62%,rgba(4,10,18,.58) 100%)}
.grid{position:absolute;inset:0;opacity:.12;background-image:linear-gradient(#6ea4c8 1px,transparent 1px),linear-gradient(90deg,#6ea4c8 1px,transparent 1px);background-size:72px 72px}
.brand{position:absolute;left:84px;right:84px;top:120px;text-align:center;font-size:25px;letter-spacing:7px;color:#72e6c2;font-weight:800}
.hookbox.top{top:70px;height:640px;left:70px;right:70px}
.hookbox{position:absolute;left:90px;right:160px;top:430px;height:560px;display:flex;align-items:center;justify-content:center;text-align:center}
.hook{font-weight:900;line-height:.95;color:#fff;max-width:830px;-webkit-text-stroke:8px #000;paint-order:stroke fill;text-shadow:0 6px 24px #000;overflow-wrap:normal}
.titlebox{position:absolute;left:90px;right:90px;top:420px;height:300px;overflow:hidden;display:flex;align-items:center;justify-content:center;text-align:center}
.title{font-weight:900;letter-spacing:-2px;line-height:1.06;color:#fff;text-shadow:0 5px 28px #000;max-width:900px;overflow-wrap:anywhere}
.subbox{position:absolute;left:130px;right:130px;top:790px;height:150px;overflow:hidden;display:flex;align-items:center;justify-content:center;text-align:center}
.sub{font-weight:700;line-height:1.22;color:#72e6c2;text-shadow:0 3px 18px #000;max-width:820px;overflow-wrap:anywhere}
.counter{position:absolute;right:64px;top:140px;padding:10px 22px;border:3px solid #72e6c2;background:rgba(4,10,18,.82);color:#fff;font-weight:900;font-size:42px;letter-spacing:2px}
.board{position:absolute;left:64px;right:64px;bottom:430px;display:flex;gap:18px}
.cell{flex:1;padding:14px 10px;border:3px solid rgba(114,230,194,.45);background:rgba(4,10,18,.80);color:#eaf6ff;font-weight:900;font-size:30px;text-align:center;letter-spacing:1px}
.cell.win{border-color:#72e6c2;background:rgba(17,74,62,.90);color:#fff}
.boardbar{position:absolute;left:64px;right:64px;bottom:392px;height:9px;background:rgba(255,255,255,.16)}
.boardbar i{display:block;height:100%;background:#72e6c2}
.plates{position:absolute;left:60px;right:60px;bottom:520px;display:flex;justify-content:space-between;gap:24px}
.plate{flex:1;padding:16px 12px;border:3px solid #72e6c2;background:rgba(4,10,18,.72);color:#fff;font-weight:900;font-size:34px;text-align:center;letter-spacing:1px}

"""
    css += visual_css()
    hook = hook_text(script, scenes)
    scene_count = len(scenes)
    points_total = max(scene_count - 2, 0)
    blocks = []
    cursor = 0.0
    for i, (scene, meta) in enumerate(zip(scenes, audio), 1):
        dur = max(.1, float(meta["seconds"]))
        title = str(scene.get("visual_title") or scene.get("narration") or script.get("title") or "FITNESS SCIENCE").strip()
        subtitle = str(scene.get("visual_subtitle") or "").strip()
        title_lines, title_size = fit_text(title, 3, 20, 78, 48)
        sub_lines, sub_size = fit_text(subtitle, 2, 30, 43, 30)
        title_html = "<br>".join(html.escape(x) for x in title_lines)
        sub_html = "<br>".join(html.escape(x) for x in sub_lines)
        start = f"{cursor:.3f}"
        enddur = f"{dur:.3f}"
        source = Path("output/clips") / f"scene_{i}.mp4"
        if not source.exists() or source.stat().st_size < 10_000:
            raise SystemExit(f"Missing visual scene {i}: {source}")
        if i == 1 and hook:
            push_in(source, assets / f"scene_{i}.mp4")
        else:
            shutil.copy2(source, assets / f"scene_{i}.mp4")
        is_anatomy = clip_meta.get(i, {}).get("source") == "anatomy"
        is_stick = clip_meta.get(i, {}).get("source") == "stickman"
        bg_class = "bg anatomy" if is_anatomy else ("bg stick" if is_stick else "bg")
        shots = split_shots(assets / f"scene_{i}.mp4", assets, i, dur)
        shot_cursor = cursor
        for j, (shot_path, shot_len) in enumerate(shots, 1):
            blocks.append(f'<video id="bg{i}_{j}" class="{bg_class}" data-start="{shot_cursor:.3f}" data-duration="{shot_len:.3f}" data-track-index="0" data-volume="0" muted src="assets/{shot_path.name}"></video>')
            shot_cursor += shot_len
        science_panel = ""  # no science panel on any scene
        if i == 1 and hook:
            # Frame 0 carries the promise: huge hook text, visible from t=0,
            # in place of the brand label, title/subtitle and science panel.
            blocks.append(f"""
<div id="overlay{i}" class="clip" data-start="{start}" data-duration="{enddur}" data-track-index="2">
 {"" if is_stick else '<div class="shade"></div>'}
 {hook_html(hook, top=is_stick)}
 {devices_html(script, i, scene_count, points_total, 0, i == scene_count)}
</div>""")
            cursor += dur
            continue
        if is_stick:
            # Stickman art is the whole visual: no shade, grid, panel or title on top.
            cursor += dur
            continue
        blocks.append(f"""
<div id="overlay{i}" class="clip" data-start="{start}" data-duration="{enddur}" data-track-index="2">
 <div class="shade{" anatomy-shade" if is_anatomy else ""}"></div>
 <div class="titlebox"><div class="title" style="font-size:{title_size}px">{title_html}</div></div>
 <div class="subbox"><div class="sub" style="font-size:{sub_size}px">{sub_html}</div></div>
 {devices_html(script, i, scene_count, points_total, max(0, min(i - 1, points_total)), i == scene_count)}
 {science_panel}
</div>""")
        cursor += dur
    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FitFuel HyperFrames render</title><style>{css}
video{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
</style></head><body><div id="root" data-composition-id="fitfuel-short" data-start="0" data-duration="{total:.3f}" data-width="{W}" data-height="{H}" data-fps="{FPS}" data-no-timeline>
{''.join(blocks)}
</div></body></html>"""
    (ROOT / "index.html").write_text(html_doc, encoding="utf-8")
    # Guard against accidental overlay/caption collision: caption ASS is bottom
    # anchored in assemble.py, visual text is confined to the middle safe zone.
    print(f"HyperFrames composition: {len(scenes)} scenes, {total:.2f}s; safe title/subtitle zones")
    subprocess.run(
        ["hyperframes", "lint", "."],
        cwd=str(ROOT), check=True
    )
    subprocess.run(
        ["hyperframes", "render", "--output", "base.mp4", "--fps", str(FPS), "--quality", "standard"],
        cwd=str(ROOT), check=True
    )
    output = ROOT / "base.mp4"
    if not output.exists() or output.stat().st_size < 100_000:
        raise SystemExit("HyperFrames render did not produce a valid base.mp4")
    print(f"HyperFrames visual render complete: {output} ({output.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
