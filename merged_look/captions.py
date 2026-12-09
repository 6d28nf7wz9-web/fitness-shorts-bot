"""Caption lines for the paper look: one phrase per line, one scene per line."""
import difflib
import re


def _tokens(text):
    return re.findall(r"[A-Za-z0-9']+", str(text))


def _norm(token):
    return re.sub(r"[^a-z0-9']", "", str(token).lower())


def caption_plan(scenes, words, starts, total):
    """Caption lines that each read as a whole phrase.

    Three rules, from the owner's note on 2026-12-08 that captions must read on
    their own: a line never crosses a scene, so it always matches the card on
    screen; a line never holds a single word, because one word is a fragment;
    and a line breaks at punctuation first, so it ends a sentence instead of
    starting the next one mid-phrase.
    """
    # 1. Give every word to the scene whose narration it belongs to. The
    #    transcript is not a copy of the script: it drops a clause, spells a
    #    number differently, adds a filler. Align the two token streams and the
    #    differences fall out, instead of sliding every later scene along.
    said = []
    for index, scene in enumerate(scenes):
        said.extend((index, _norm(token)) for token in _tokens(scene.get("narration", "")))
    heard = [_norm(w["w"]) for w in words]
    owner = [0] * len(words)
    matcher = difflib.SequenceMatcher(a=[token for _, token in said], b=heard, autojunk=False)
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            owner[block.b + offset] = said[block.a + offset][0]
    # words the transcript added take the scene of the word before them
    last = 0
    for index in range(len(words)):
        if owner[index]:
            last = owner[index]
        else:
            owner[index] = last

    caps = []
    for index in range(len(scenes)):
        picked = [dict(w) for w, scene in zip(words, owner) if scene == index]
        scene_start = starts[index]
        scene_end = starts[index + 1] if index + 1 < len(starts) else total
        if not picked:
            # assemble.py leaves the hook scene out of the captions file because
            # the assembled video prints it as a big title. The paper look does
            # not, so give the opening its own line from the script instead of
            # leaving the first seconds blank.
            spoken = [t for t in re.findall(r"[A-Za-z0-9']+[.,;:!?]?", scenes[index].get("narration", ""))]
            if not spoken:
                continue
            span = max(scene_end - scene_start - 0.2, 0.6)
            step = span / len(spoken)
            # The transcript lines are upper case, so the line written from the
            # script is too. A sentence-case first line under upper-case lines
            # after it reads as a bug on screen.
            picked = [{"w": t.upper(), "t": round(scene_start + i * step, 3),
                       "d": round(step * 0.9, 3)} for i, t in enumerate(spoken)]
        # 2. Fit the scene's words inside its own card. The caption timings and
        #    the card timings come from different sources and can drift apart,
        #    and a caption that drifts shows over the next scene's heading. The
        #    words keep their order and their relative pace.
        t0 = picked[0]["t"]
        t1 = max(picked[-1]["t"] + picked[-1]["d"], t0 + 0.4)
        scale = max(scene_end - scene_start - 0.12, 0.4) / (t1 - t0)
        for w in picked:
            w["t"] = round(scene_start + (w["t"] - t0) * scale, 3)
            w["d"] = round(max(w["d"] * scale, 0.10), 3)

        # 3. Break at punctuation, and only then on length.
        lines, cur, chars = [], [], 0
        for w in picked:
            text = str(w["w"])
            chars += len(text) + (1 if cur else 0)
            cur.append(w)
            ends = bool(re.search(r"[.,;:!?]$", text))
            too_wide = len(cur) >= 2 and chars > 26
            if ends or too_wide or len(cur) >= 5:
                lines.append(cur)
                cur, chars = [], 0
        if cur:
            lines.append(cur)

        fixed = []
        for line in lines:
            if len(line) == 1 and fixed:
                if len(fixed[-1]) < 5:
                    fixed[-1].extend(line)
                    continue
                line = [fixed[-1].pop()] + line
            fixed.append(line)
        # A comma is not the end of a sentence. A line that stops at one and
        # carries a word or two is a fragment ("THE GYM," on its own), so it
        # joins the line beside it instead of standing alone.
        joined, carry = [], []
        for line in fixed:
            line = carry + line
            carry = []
            text = " ".join(str(w["w"]) for w in line)
            ends_sentence = bool(re.search(r"[.!?]$", text))
            if len(line) < 3 and not ends_sentence:
                previous = joined[-1] if joined else []
                previous_closed = bool(re.search(r"[.!?]$", " ".join(str(w["w"]) for w in previous)))
                if previous and not previous_closed and len(previous) + len(line) <= 6:
                    joined[-1].extend(line)
                else:
                    carry = line
                continue
            joined.append(line)
        if carry:
            if joined:
                joined[-1].extend(carry)
            else:
                joined.append(carry)
        fixed = joined
        # a lone word at the start of a scene merges forward instead
        while len(fixed) > 1 and len(fixed[0]) == 1:
            fixed[1] = fixed[0] + fixed[1]
            fixed.pop(0)
        lines = [line for line in fixed if line]

        for k, line in enumerate(lines):
            # The line lives inside its own scene's card, never over the next one.
            start = min(max(line[0]["t"], scene_start), max(scene_end - 0.30, scene_start))
            spoken_end = line[-1]["t"] + line[-1]["d"]
            nxt = lines[k + 1][0]["t"] if k + 1 < len(lines) else scene_end
            end = max(spoken_end, min(nxt - 0.04, spoken_end + 0.9))
            end = min(end, scene_end)
            caps.append({"start": round(start, 3),
                         "end": round(max(end, start + 0.30), 3),
                         "words": line, "scene": index})
    return caps
