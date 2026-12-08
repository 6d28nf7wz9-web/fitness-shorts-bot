"""Caption lines for the paper look: one phrase per line, one scene per line."""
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
    #    transcript and the script do not always spell a line the same way (a
    #    number, a contraction), so split by how much each scene says instead of
    #    matching the words themselves. This is what stops a caption from
    #    sliding onto the next scene's card.
    counts = [len(_tokens(scene.get("narration", ""))) for scene in scenes]
    spoken = sum(counts) or 1
    bounds, walked = [], 0
    for count in counts:
        bounds.append(round(len(words) * walked / spoken))
        walked += count
    bounds.append(len(words))

    caps = []
    for index in range(len(scenes)):
        picked = [dict(w) for w in words[bounds[index]:bounds[index + 1]]]
        if not picked:
            continue
        scene_start = starts[index]
        scene_end = starts[index + 1] if index + 1 < len(starts) else total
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
