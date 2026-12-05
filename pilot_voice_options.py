"""Render the same line in the candidate Kokoro male voices, back to back.

Pilot only. Each voice introduces itself, then reads the same hook line, so the
choice is a straight comparison on identical text.

    python pilot_voice_options.py     ->  output/voice_options.mp3
"""
import subprocess
import tempfile
from pathlib import Path

import kokoro_voice

LINE = "Twenty push-ups a day. That's it. Here's what happens to your body in thirty days."
VOICES = [
    ("am_michael", "This is Michael."),
    ("am_puck", "This is Puck."),
    ("am_adam", "This is Adam."),
    ("bm_george", "This is George."),
]
OUT = Path("output/voice_options.mp3")


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for index, (voice, intro) in enumerate(VOICES):
            part = Path(tmp) / f"{index:02d}_{voice}.mp3"
            kokoro_voice.synthesize_mp3(f"{intro} {LINE}", part, voice=voice)
            parts.append(part)
            print(f"{voice}: {part.stat().st_size / 1024:.0f} KB")
        listing = Path(tmp) / "list.txt"
        listing.write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-c:a", "libmp3lame", "-b:a", "128k", str(OUT)],
            check=True,
        )
    print(f"Done: {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
