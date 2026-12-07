from hyperframes_render import hook_text
import json
import os
import random
import re
import subprocess

import endcard

W, H = 1080, 1920
ASS_FILE = "output/captions.ass"
FINAL = "output/final.mp4"
MUSIC_VOLUME = 0.12
FONT = "DejaVu Sans"
MAX_TEXT_WIDTH = 920
BASE_SIZE = 76
MIN_SIZE = 48
CHAR_WIDTH = 0.80
MAX_CHARS = 28

HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{FONT},{BASE_SIZE},&H00FFFFFF,&H000000FF,&H00101828,&H90101828,-1,0,0,0,100,100,0,0,3,2,1,2,90,90,300,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_time(t):
    cs = int(round(max(t, 0) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def clean(text):
    return re.sub(r"[{}\\]", "", text).upper()


def _dangling_word(word):
    from hyperframes_render import _DANGLING
    return re.sub(r"[^a-z']", "", word.lower()) in _DANGLING


_CONJ = {"and", "but", "or", "so", "because", "while", "which", "that", "when", "if", "then", "yet"}
_PREP = {"to", "for", "in", "on", "at", "with", "from", "by", "into", "during", "after", "before",
         "without", "through", "over", "under", "about", "than", "of"}
MAX_WORDS = 6
PHRASE_CHARS = 30


def _phrases(clause):
    """Split one clause before conjunctions and prepositions so each piece is a phrase."""
    words = clause.split()
    out, cur = [], []
    for w in words:
        lw = re.sub(r"[^a-z']", "", w.lower())
        if cur and (lw in _CONJ or (lw in _PREP and len(cur) >= 2)):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def _balanced(words):
    """Split a too-long word list into balanced pieces, never ending a piece on a dangling word."""
    if len(words) <= MAX_WORDS and len(" ".join(words)) <= PHRASE_CHARS:
        return [words]
    n = 2
    while len(words) / n > MAX_WORDS or len(" ".join(words)) / n > PHRASE_CHARS:
        n += 1
    size = len(words) / n
    cuts, last = [], 0
    for k in range(1, n):
        c = int(round(size * k))
        c = max(c, last + (3 if len(words) >= 6 else 1))
        c = min(c, len(words) - (3 if len(words) >= 6 else 1))
        # move the cut so the piece before it does not end on a dangling word
        while c < len(words) - 1 and _dangling_word(words[c - 1]):
            c += 1
        cuts.append(c)
        last = c
    pieces, prev = [], 0
    for c in cuts + [len(words)]:
        if c > prev:
            pieces.append(words[prev:c])
        prev = c
    return pieces


def chunk_words(text):
    """Caption chunks that read as spoken phrases: split at punctuation, conjunctions and
    prepositions; balance long clauses; never end a chunk on a dangling word."""
    text = text.replace("\n", " ")
    clauses = [c for c in re.split(r"(?<=[,;:.!?])\s+|\s[\u2012-\u2015]\s", text) if c.strip()]
    chunks = []
    for clause in clauses:
        for phrase in _phrases(clause):
            chunks.extend(_balanced(phrase))
    # attach any chunk ending on a dangling word to the next one
    i = 0
    while i < len(chunks) - 1:
        if _dangling_word(chunks[i][-1]):
            chunks[i + 1] = chunks[i] + chunks[i + 1]
            del chunks[i]
        else:
            i += 1
    # merge one-word fragments into a neighbour when it fits
    merged = []
    for ch in chunks:
        if merged and len(ch) == 1 and len(merged[-1]) + 1 <= MAX_WORDS and \
                len(" ".join(merged[-1] + ch)) <= PHRASE_CHARS and not re.search(r"[,;:.!?]$", merged[-1][-1]):
            merged[-1] = merged[-1] + ch
        else:
            merged.append(ch)
    # re-balance any chunk the attachments made too long
    final = []
    for ch in merged:
        final.extend(_balanced(ch))
    out = [" ".join(c) for c in final]
    if out:
        out[-1] = out[-1].rstrip(" ,;:")
    return out


def fit_size(chunk):
    size = int(MAX_TEXT_WIDTH / (max(len(chunk), 1) * CHAR_WIDTH))
    return max(MIN_SIZE, min(BASE_SIZE, size))


def build_captions(script, audio):
    lines = [HEADER]
    pop = "{\\fscx85\\fscy85\\t(0,90,\\fscx100\\fscy100)}"
    yellow = "{\\c&H00FFFF&}"
    scene_start = 0.0
    k = 0
    total = round(sum(float(a["seconds"]) for a in audio), 3)
    hook_on_screen = bool(hook_text(script, script["scenes"]))
    for idx, (scene, a) in enumerate(zip(script["scenes"], audio)):
        duration = a["seconds"]
        if idx == 0 and hook_on_screen:
            # Scene 1 shows the hook as large on-screen text; word captions would repeat it.
            scene_start += duration
            continue
        chunks = chunk_words(clean(scene["narration"]))
        weights = [len(c) + 2 for c in chunks]
        total_w = sum(weights)
        t = scene_start
        for c, w in zip(chunks, weights):
            d = duration * w / total_w
            color = yellow if k % 3 == 2 else ""
            fs = "{\\fs%d}" % fit_size(c)
            karaoke = ""
            word_weights = [max(len(word), 1) for word in c.split()]
            word_total = sum(word_weights) or 1
            for word, word_weight in zip(c.split(), word_weights):
                karaoke += "{\\k%d}%s " % (max(1, int(round(d * 100 * word_weight / word_total))), word)
            lines.append(f"Dialogue: 0,{ass_time(t)},{ass_time(min(t + d, total))},Cap,,0,0,0,,{pop}{color}{fs}{karaoke.strip()}")
            t += d
            k += 1
        scene_start += duration
    return "\n".join(lines) + "\n"


def main():
    with open("output/script.json", encoding="utf-8") as f:
        script = json.load(f)
    with open("output/audio_info.json", encoding="utf-8") as f:
        audio = json.load(f)
    scenes = script.get("scenes", [])
    if not scenes or len(scenes) != len(audio):
        raise SystemExit(f"Preflight failed: {len(scenes)} script scenes but {len(audio)} audio files")
    for i, item in enumerate(audio, 1):
        clip = f"output/clips/scene_{i}.mp4"
        voice = item.get("file", "")
        for path in (clip, voice):
            if not path or not os.path.isfile(path) or os.path.getsize(path) < 10000:
                raise SystemExit(f"Preflight failed: missing or invalid file: {path}")
        if item.get("scene") != i or item.get("seconds", 0) <= 0:
            raise SystemExit(f"Preflight failed: invalid audio metadata for scene {i}")
    print(f"Preflight passed: {len(scenes)} scenes, all clips and audio files verified.")

    n = len(audio)
    secs = [float(a["seconds"]) for a in audio]
    total = round(sum(secs), 3)
    card = endcard.build()
    extra = endcard.SECONDS if card else 0.0
    final_total = round(total + extra, 3)
    if card:
        print(f"End card: {endcard.ASSET} for {extra:.1f}s ({endcard.LINK})")
    if os.getenv("HYPERFRAMES_RENDER", "1").lower() not in ("0", "false", "no", "off"):
        print("Visual engine: HyperFrames (scene-matched Coverr/Pixabay stock footage + safe typography)")
        subprocess.run(["python", "hyperframes_render.py"], check=True)
        visual = "output/hyperframes/base.mp4"
        if not os.path.isfile(visual) or os.path.getsize(visual) < 100000:
            raise SystemExit("HyperFrames output missing or invalid")
    else:
        print("Visual engine: legacy FFmpeg concat (HYPERFRAMES_RENDER=0)")
        science_enabled = os.getenv("SCIENCE_VISUALS", "1").lower() not in ("0", "false", "no", "off")
        science_clips = [f"output/science/scene_{i}.mp4" for i in range(1, n + 1)]
        use_science = science_enabled and all(os.path.isfile(p) and os.path.getsize(p) > 10000 for p in science_clips)
        video_clips = science_clips if use_science else [f"output/clips/scene_{i}.mp4" for i in range(1, n + 1)]
        visual = None

    music_files = [f"music/{name}" for name in os.listdir("music") if name.lower().endswith((".mp3", ".wav", ".m4a"))]
    if not music_files:
        raise SystemExit("No music files found in the music/ folder")
    music = random.choice(music_files)
    print("Music:", music)
    os.makedirs(os.path.dirname(ASS_FILE), exist_ok=True)
    with open(ASS_FILE, "w", encoding="utf-8") as f:
        f.write(build_captions(script, audio))

    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if visual:
        cmd += ["-i", visual]
    else:
        for clip in video_clips:
            cmd += ["-i", clip]
    if card:
        cmd += ["-i", card]
    for item in audio:
        cmd += ["-i", item["file"]]
    cmd += ["-stream_loop", "-1", "-i", music]

    parts = []
    video_count = 1 if visual else n
    if card:
        # Captions belong to the scenes only. Burning them after the card is
        # concatenated let the last caption run over the card whenever its
        # timing overshot the visual track, so caption the scenes first and
        # append the card afterwards.
        if visual:
            parts.append(f"[0:v]ass={ASS_FILE}[vscenes]")
        else:
            parts.append("".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vsraw]")
            parts.append(f"[vsraw]ass={ASS_FILE}[vscenes]")
        parts.append(f"[vscenes][{video_count}:v]concat=n=2:v=1:a=0[v]")
        voice_offset = video_count + 1
    elif visual:
        parts.append(f"[0:v]ass={ASS_FILE}[v]")
        voice_offset = 1
    else:
        parts.append("".join(f"[{i}:v]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc]")
        parts.append(f"[vc]ass={ASS_FILE}[v]")
        voice_offset = n
    music_index = voice_offset + n
    for i in range(n):
        parts.append(f"[{voice_offset+i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=whole_dur={secs[i]},atrim=0:{secs[i]},asetpts=PTS-STARTPTS[a{i}]")
    parts.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1,apad=whole_dur={final_total}[voice]")
    fade_start = max(final_total - 1.2, 0)
    parts.append(f"[{music_index}:a]atrim=0:{final_total},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,volume={MUSIC_VOLUME},afade=t=in:d=0.5,afade=t=out:st={fade_start}:d=1.2[mus]")
    parts.append("[voice][mus]amix=inputs=2:duration=first:dropout_transition=0,volume=2,alimiter=limit=0.95[aout]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", str(final_total), FINAL]
    print("Final mux: HyperFrames visuals + scene-timed voice + safe word captions + music")
    subprocess.run(cmd, check=True)
    size_mb = os.path.getsize(FINAL) / 1e6
    print(f"Done: {FINAL} ({final_total:.2f}s, {size_mb:.1f} MB)")
    if final_total > 58:
        print("Warning: longer than 58 seconds. Shorts must be under 60.")


main()
