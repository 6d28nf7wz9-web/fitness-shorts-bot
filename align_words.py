"""Word timings for the cartoon pilot from real forced alignment.

faster-whisper transcribes each scene's narration and returns word timestamps.
Those are matched back onto the script's own words with difflib, and any word
that did not survive transcription is interpolated between its neighbours. The
renderer reads output/word_timings.json when it exists and falls back to the
old length-weighted estimate when it does not.

    python align_words.py
"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
MODEL = "base.en"


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", word.lower())


ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(value: int):
    """Whisper writes 36 where the script says thirty six; expand so they match."""
    if value < 20:
        return [ONES[value]]
    if value < 100:
        tens, ones = divmod(value, 10)
        return [TENS[tens]] + ([ONES[ones]] if ones else [])
    if value < 1000:
        hundreds, rest = divmod(value, 100)
        out = [ONES[hundreds], "hundred"]
        return out + number_words(rest) if rest else out
    return [str(value)]


def fill_gaps(times, words, duration):
    """Give every word a start and end, interpolating whatever did not match."""
    count = len(words)
    known = [i for i, item in enumerate(times) if item is not None]
    if not known:
        weights = [max(len(w), 1) for w in words]
        total = sum(weights) or 1
        t = 0.0
        out = []
        for w, weight in zip(words, weights):
            d = duration * weight / total
            out.append([round(t, 3), round(t + d, 3)])
            t += d
        return out
    out = list(times)
    first = known[0]
    if first > 0:
        start = max(0.0, out[first][0] - 0.09 * first)
        step = (out[first][0] - start) / first
        for i in range(first):
            out[i] = [round(start + step * i, 3), round(start + step * (i + 1), 3)]
    for left, right in zip(known, known[1:]):
        gap = right - left - 1
        if gap <= 0:
            continue
        start = out[left][1]
        end = out[right][0]
        step = max(0.0, (end - start)) / (gap + 1)
        for k in range(gap):
            i = left + 1 + k
            out[i] = [round(start + step * (k + 1), 3), round(start + step * (k + 2), 3)]
    last = known[-1]
    if last < count - 1:
        start = out[last][1]
        step = max(0.05, (duration - start) / (count - last))
        for k in range(count - last - 1):
            i = last + 1 + k
            out[i] = [round(start + step * k, 3), round(start + step * (k + 1), 3)]
    # keep it monotonic and inside the scene
    prev = 0.0
    for i, item in enumerate(out):
        start, end = item
        start = max(start, prev)
        end = max(end, start + 0.04)
        out[i] = [round(min(start, duration), 3), round(min(max(end, start + 0.04), duration), 3)]
        prev = out[i][0] + 0.001
    return out


def main() -> int:
    script = json.loads((OUT / "script.json").read_text(encoding="utf-8"))
    audio = json.loads((OUT / "audio_info.json").read_text(encoding="utf-8"))
    from faster_whisper import WhisperModel

    print(f"ALIGN: loading {MODEL}", flush=True)
    model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    scenes, total_matched, total_words = [], 0, 0
    for index, (scene, info) in enumerate(zip(script["scenes"], audio), 1):
        segments, _ = model.transcribe(info["file"], word_timestamps=True, language="en",
                                       vad_filter=False, beam_size=1)
        heard = []
        for segment in segments:
            for word in segment.words or []:
                key = norm(word.word)
                if not key:
                    continue
                if key.isdigit() and len(key) <= 3:
                    parts = number_words(int(key))
                    start, end = float(word.start), float(word.end)
                    step = (end - start) / len(parts)
                    for n, part in enumerate(parts):
                        heard.append((part, start + n * step, start + (n + 1) * step))
                else:
                    heard.append((key, float(word.start), float(word.end)))
        words = [w for w in scene["narration"].split() if w]
        keys = [norm(w) for w in words]
        times = [None] * len(words)
        matcher = SequenceMatcher(a=keys, b=[h[0] for h in heard], autojunk=False)
        for block in matcher.get_matching_blocks():
            for k in range(block.size):
                start, end = heard[block.b + k][1], heard[block.b + k][2]
                times[block.a + k] = [round(start, 3), round(end, 3)]
        matched = sum(1 for t in times if t is not None)
        total_matched += matched
        total_words += len(words)
        print(f"ALIGN: scene {index} {matched}/{len(words)} words matched, "
              f"{info['seconds']}s", flush=True)
        scenes.append(fill_gaps(times, words, float(info["seconds"])))
    (OUT / "word_timings.json").write_text(json.dumps(scenes, indent=1), encoding="utf-8")
    print(f"ALIGN: {total_matched}/{total_words} words aligned, wrote output/word_timings.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
