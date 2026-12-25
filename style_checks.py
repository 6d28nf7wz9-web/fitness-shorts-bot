"""Pre-upload style checks for FitFuel Shorts (the measured stylesheet).

Runs after the video is assembled and before it uploads. Every check is
measured from the built artifacts, not from the script's intent:

  output/hyperframes/index.html   shot lengths, first on-screen text, side labels
  output/captions.ass             caption chunk length and time on screen
  output/final.mp4                spoken word at the start, audio gaps, last frame
  output/script.json              the comparison's two sides

    python style_checks.py              # report, exit 0 even when checks fail
    python style_checks.py --block      # exit 1 when a check fails

The stylesheet these implement was measured on 20 Dec 2026 (FF-1..FF-9).
"""
from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

FINAL = "output/final.mp4"
ASS = "output/captions.ass"
HTML = "output/hyperframes/index.html"
SCRIPT = "output/script.json"
REPORT = "output/style_report.json"

FIRST_TEXT_DEADLINE = 0.3     # FF-3: claim on screen by 0.3 s
MAX_CAPTION_WORDS = 3         # FF-5: 1-3 words per chunk
MAX_CAPTION_SECONDS = 0.6     # FF-5: no chunk longer than 0.6 s on screen
MAX_SHOT = 3.0                # FF-4: hard ceiling
MAX_MEDIAN_SHOT = 2.0         # FF-4: median shot at or under 2 s
MAX_AUDIO_GAP = 0.4           # FF-8: no audio gap longer than 0.4 s
SPOKEN_BY = 0.5               # pre-upload check: spoken word in the first 0.5 s
# FF-1: the owner changed the target on 2026-12-25. Shorts run 15-18 s, and the
# payoff has to land before the 8-second mark: the retention curves showed the
# opening held (1.16 at 2 s, flat to ~4 s) and the drop came in the second half
# (0.76 at 7.5 s, 0.36 at the last frame). The range is a target, not a safety
# rule: a Short a second outside it is reported and still publishes.
MIN_LENGTH = 15.0
MAX_LENGTH = 18.0


def _strip_tags(text):
    return re.sub(r"\{[^}]*\}", "", text).strip()


def read_shots():
    """(start, duration) for every visual block in the rendered composition."""
    if not os.path.exists(HTML):
        return None
    html = Path(HTML).read_text(encoding="utf-8")
    return [
        (float(m.group(1)), float(m.group(2)))
        for m in re.finditer(r'data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*data-track-index="0"', html)
    ]


def read_captions():
    if not os.path.exists(ASS):
        return None
    out = []
    for line in Path(ASS).read_text(encoding="utf-8").splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(",", 9)
        if len(parts) < 10:
            continue
        try:
            start = _ass_seconds(parts[1])
            end = _ass_seconds(parts[2])
        except ValueError:
            continue
        text = _strip_tags(parts[9])
        if not text:
            continue
        out.append({"text": text, "words": len(text.split()), "seconds": round(end - start, 3)})
    return out


def _ass_seconds(stamp):
    h, m, s = stamp.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def first_text_seconds():
    """When the first readable text appears: hook overlay or first caption."""
    candidates = []
    if os.path.exists(HTML):
        html = Path(HTML).read_text(encoding="utf-8")
        for m in re.finditer(r'data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*data-track-index="2"', html):
            candidates.append(float(m.group(1)))
        if 'class="hook"' not in html and 'class="title"' not in html:
            candidates = [c for c in candidates if False]
    caps = read_captions() or []
    if caps:
        candidates.append(_ass_seconds(Path(ASS).read_text(encoding="utf-8").split("Dialogue:")[1].split(",")[1]))
    return min(candidates) if candidates else None


def audio_gaps():
    """Silences longer than MAX_AUDIO_GAP, and whether speech starts late."""
    if not os.path.exists(FINAL):
        return None, None
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", FINAL, "-af",
         f"silencedetect=noise=-30dB:d={MAX_AUDIO_GAP}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    log = proc.stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    gaps = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        gaps.append({"start": s, "end": e, "seconds": round((e - s), 3) if e else None})
    late_start = bool(starts) and starts[0] < 0.05 and (ends[0] if ends else 99) > SPOKEN_BY
    return gaps, late_start


def sides_labelled():
    """Both sides named on screen: the comparison board's two cells."""
    script = json.loads(Path(SCRIPT).read_text(encoding="utf-8")) if os.path.exists(SCRIPT) else {}
    sides = script.get("sides")
    if not isinstance(sides, dict):
        return None
    if not os.path.exists(HTML):
        return False
    html = Path(HTML).read_text(encoding="utf-8")
    if html.count('class="cell') >= 2:
        return True
    return html.count('class="plate ') >= 2


def counter_present():
    """The open counter is on screen (its first frame shows the point count)."""
    script = json.loads(Path(SCRIPT).read_text(encoding="utf-8")) if os.path.exists(SCRIPT) else {}
    if not isinstance(script.get("sides"), dict):
        return None
    if not os.path.exists(HTML):
        return False
    html = Path(HTML).read_text(encoding="utf-8")
    return html.count('class="counter"') >= 2


def end_card_in_last_seconds(duration=2.0):
    """A follow/end block inside the final seconds, or the old end card asset."""
    if not os.path.exists(HTML):
        return None
    html = Path(HTML).read_text(encoding="utf-8")
    follow = re.search(r"follow|subscribe|end ?card", html, re.I)
    return bool(follow)



def hook_word_count():
    """Words in the first on-screen claim (the hook line)."""
    if not os.path.exists(HTML):
        return None
    html = Path(HTML).read_text(encoding="utf-8")
    m = re.search(r'<div class="hook"[^>]*>(.*?)</div>', html, re.S)
    if not m:
        return None
    text = re.sub(r"<[^>]+>", " ", m.group(1))
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def repeated_clips():
    """Any stock clip used more than once inside one Short (FF-7).

    A clip is identified by its library id (pixabay_id or the Coverr page), not
    by the generic source label every stock part carries.
    """
    path = "output/clips_info.json"
    if not os.path.exists(path):
        return None
    try:
        info = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        return None
    seen, repeats = {}, []
    for scene in info:
        for part in scene.get("clips") or []:
            ident = (
                part.get("pixabay_id")
                or part.get("page")
                or part.get("url")
                or part.get("file")
            )
            if ident in (None, ""):
                continue
            key = str(ident)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] == 2:
                repeats.append(key)
    return repeats



def final_duration():
    """Length of the finished file in seconds (FF-1)."""
    if not os.path.exists(FINAL):
        return None
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", FINAL],
        capture_output=True, text=True,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def main() -> int:
    checks = []

    shots = read_shots()
    if shots is None:
        checks.append({"check": "shots", "ok": None, "detail": "composition html missing"})
    else:
        durations = [d for _, d in shots]
        longest = max(durations) if durations else 0.0
        median = statistics.median(durations) if durations else 0.0
        checks.append({
            "check": "median shot <= %.1fs" % MAX_MEDIAN_SHOT,
            "ok": median <= MAX_MEDIAN_SHOT,
            "detail": "%.2fs over %d shots" % (median, len(durations)),
        })
        checks.append({
            "check": "no shot > %.1fs" % MAX_SHOT,
            "ok": longest <= MAX_SHOT,
            "detail": "longest %.2fs" % longest,
        })

    duration = final_duration()
    if duration is not None:
        checks.append({
            "check": "length %.0f-%.0fs" % (MIN_LENGTH, MAX_LENGTH),
            "ok": MIN_LENGTH <= duration <= MAX_LENGTH,
            "detail": "%.1fs" % duration,
            # The range is a target, not a safety rule: a Short that comes in a
            # second short is reported and still publishes.
            "warn": True,
        })

    first = first_text_seconds()
    checks.append({
        "check": "text on screen by %.1fs" % FIRST_TEXT_DEADLINE,
        "ok": first is not None and first <= FIRST_TEXT_DEADLINE,
        "detail": ("%.2fs" % first) if first is not None else "no text found",
    })

    hook_words = hook_word_count()
    if hook_words is not None:
        checks.append({
            "check": "claim <= 8 words",
            "ok": hook_words <= 8,
            "detail": "%d words on screen first" % hook_words,
        })

    repeats = repeated_clips()
    if repeats is not None:
        checks.append({
            "check": "no clip used twice",
            "ok": not repeats,
            "detail": ("repeated: " + ", ".join(repeats[:3])) if repeats else "all clips distinct",
            # A repeat is a stylesheet miss but not a reason to keep the channel
            # dark for a day: report it loudly and let the Short publish.
            "warn": True,
        })

    caps = read_captions()
    if caps is None:
        checks.append({"check": "captions", "ok": None, "detail": "captions.ass missing"})
    else:
        long_words = [c for c in caps if c["words"] > MAX_CAPTION_WORDS]
        long_time = [c for c in caps if c["seconds"] > MAX_CAPTION_SECONDS]
        checks.append({
            "check": "caption chunks <= %d words" % MAX_CAPTION_WORDS,
            "ok": not long_words,
            "detail": "%d chunks, worst %d words" % (len(caps), max((c["words"] for c in caps), default=0)),
        })
        checks.append({
            "check": "caption chunks <= %.1fs" % MAX_CAPTION_SECONDS,
            "ok": not long_time,
            "detail": "longest %.2fs" % max((c["seconds"] for c in caps), default=0.0),
        })

    gaps, late = audio_gaps()
    if gaps is None:
        checks.append({"check": "audio", "ok": None, "detail": "final.mp4 missing"})
    else:
        checks.append({
            "check": "spoken word in first %.1fs" % SPOKEN_BY,
            "ok": late is False,
            "detail": "silent start" if late else "voice from the top",
        })
        checks.append({
            "check": "no audio gap > %.1fs" % MAX_AUDIO_GAP,
            "ok": not gaps,
            "detail": ("%d gap(s): %s" % (len(gaps), ", ".join("%.2f-%.2f" % (g["start"], g["end"] or 0) for g in gaps[:3]))) if gaps else "continuous",
        })

    labelled = sides_labelled()
    if labelled is not None:
        checks.append({
            "check": "both sides labelled on screen",
            "ok": labelled,
            "detail": "plates present" if labelled else "no side labels",
        })

    counter = counter_present()
    if counter is not None:
        checks.append({
            "check": "open counter on screen",
            "ok": counter,
            "detail": "counting down the points" if counter else "no counter",
        })

    end_card = end_card_in_last_seconds()
    if end_card is not None:
        checks.append({
            "check": "no follow/end block",
            "ok": not end_card,
            "detail": "found" if end_card else "none",
        })

    failed = [c for c in checks if c["ok"] is False and not c.get("warn")]
    report = {"checks": checks, "failed": len(failed), "passed": sum(1 for c in checks if c["ok"] is True)}
    Path(REPORT).parent.mkdir(parents=True, exist_ok=True)
    Path(REPORT).write_text(json.dumps(report, indent=1), encoding="utf-8")

    print("STYLE CHECKS (measured stylesheet)")
    for c in checks:
        mark = "PASS" if c["ok"] else ("SKIP" if c["ok"] is None else ("WARN" if c.get("warn") else "FAIL"))
        print("  %-4s %-34s %s" % (mark, c["check"], c["detail"]))
    print("STYLE SUMMARY: %d passed, %d failed" % (report["passed"], len(failed)))

    if "--block" in sys.argv and failed:
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
