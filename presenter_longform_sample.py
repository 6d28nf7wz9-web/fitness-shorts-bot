"""Build a landscape presenter-look sample from a long-form script.

Narrates each section with Kokoro, lays the sections out on the paper sheet with
the narrator beside it, renders with HyperFrames and muxes the narration back on.
Nothing is uploaded; this exists to show the look at long-form length.

    python presenter_longform_sample.py --script queue/L001.json --out-dir output/presenter_long --sections 6
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HERE = ROOT / "merged_look"


def run(cmd, **kwargs):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--sections", type=int, default=6)
    parser.add_argument("--voice", default="am_michael")
    args = parser.parse_args()

    work = Path(args.out_dir)
    assets = work / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    script = json.loads(Path(args.script).read_text(encoding="utf-8"))
    sections = script["sections"][: args.sections]

    sys.path.insert(0, str(ROOT))
    import kokoro_voice

    spoken, pieces = [], []
    for index, section in enumerate(sections, start=1):
        target = assets / f"scene_{index}.mp3"
        seconds = kokoro_voice.synthesize_mp3(section["narration"], target, voice=args.voice)
        pieces.append(target)
        spoken.append({"heading": section["heading"], "narration": section["narration"],
                       "seconds": round(seconds, 2)})
        print(f"narration {index}: {seconds:.2f}s {section['heading']}", flush=True)

    listing = work / "concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in pieces), encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c:a", "libmp3lame", "-b:a", "160k", str(assets / "narration.mp3")])

    sections_json = work / "sections.json"
    sections_json.write_text(json.dumps(spoken, indent=2), encoding="utf-8")
    title = script.get("title", "Muscle and fat: what the evidence actually shows")

    run([sys.executable, str(HERE / "compose_presenter_landscape.py"),
         "--sections", str(sections_json), "--title", title,
         "--out-dir", str(work), "--here", str(HERE)], env={"PYTHONPATH": str(ROOT)})
    run([sys.executable, str(HERE / "presenter.py"),
         "--out", str(assets / "presenter.mp4"), "--width", "500", "--height", "850",
         "--plan", str(assets / "presenter_plan.json")], env={"PYTHONPATH": str(ROOT)})
    shutil.copyfile(HERE / "hyperframes.json", work / "hyperframes.json")

    candidates = [shutil.which("hyperframes"),
                  str(ROOT / "node_modules" / ".bin" / "hyperframes"),
                  str(work / "node_modules" / ".bin" / "hyperframes")]
    binary = next((c for c in candidates if c and Path(c).exists()), "")
    if not binary:
        raise SystemExit("no HyperFrames CLI found: " + repr(candidates))
    print(f"hyperframes: {binary}", flush=True)
    silent = work / "silent.mp4"
    run([binary, "render", str(work.resolve()), "-c", "index.html", "-o", str(silent.resolve()),
         "-q", "looks"], cwd=str(work))

    total = round(sum(item["seconds"] for item in spoken), 2)
    final = work / "presenter_longform_sample.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(assets / "narration.mp3"),
         "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
         "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "160k",
         "-movflags", "+faststart", "-t", str(total), str(final)])
    print(f"sample: {final} ({duration(final):.2f}s, {final.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
