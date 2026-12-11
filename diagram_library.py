"""Bespoke diagram blocks for the cartoon Shorts, drawn in code.

Every block is a function (draw, box, t, dur) that paints one scene of a diagram
inside box = (x0, y0, x1, y1). Blocks are pure drawing: no images, no network, no cost.
The registry DIAGRAMS maps a short name to the function, and each block also carries
a family and a plain one line description for the asset catalogue.

Naming rule: one name, one look. Two blocks never share geometry, so a video that
uses two of them never shows the same shape twice.
"""

import math

from PIL import Image, ImageDraw

G = {}
BG = INK = DIM = FAINT = ORANGE = BLUE = RED = None
FONT_B = FONT_R = None


def bind(g):
    """Pull the renderer's palette and helpers in, so the blocks look like the rest."""
    global BG, INK, DIM, FAINT, ORANGE, BLUE, RED, FONT_B, FONT_R
    G.update(g)
    BG, INK, DIM, FAINT = g["BG"], g["INK"], g["DIM"], g["FAINT"]
    ORANGE, BLUE, RED = g["ORANGE"], g["BLUE"], g["RED"]
    FONT_B, FONT_R = g["FONT_B"], g["FONT_R"]


def chip(*a, **k):
    return G["chip"](*a, **k)


def label(*a, **k):
    return G["label"](*a, **k)


def font(*a):
    return G["font"](*a)


def ease(x):
    return G["ease"](x)


def lerp(a, b, p):
    return G["lerp"](a, b, p)


# ------------------------------------------------------------------ helpers

def card(d, x0, y0, x1, y1, p=1.0, fill=(18, 21, 26), outline=(74, 80, 92), width=4, radius=22):
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                        fill=lerp(BG, fill, p), outline=lerp(BG, outline, p), width=width)


def arrow(d, x0, y0, x1, y1, p=1.0, fill=INK, width=6, head=16):
    if p <= 0:
        return
    xe = x0 + (x1 - x0) * p
    ye = y0 + (y1 - y0) * p
    d.line([x0, y0, xe, ye], fill=fill, width=width)
    if p > 0.85:
        ang = math.atan2(y1 - y0, x1 - x0)
        for s in (0.5, -0.5):
            d.line([xe, ye, xe - head * math.cos(ang - s), ye - head * math.sin(ang - s)],
                   fill=fill, width=width)


def dots(d, cx, cy, cols, rows, r, gap, p=1.0, fill=INK, upto=None):
    """A grid of dots that pops in one by one."""
    n = cols * rows
    upto = n if upto is None else upto
    for i in range(min(n, upto)):
        col, row = i % cols, i // cols
        x = cx + (col - (cols - 1) / 2) * (2 * r + gap)
        y = cy + (row - (rows - 1) / 2) * (2 * r + gap)
        q = ease((p * n - i) / 2.0)
        if q <= 0:
            continue
        rr = r * (0.6 + 0.4 * q)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=lerp(BG, fill, q))


def bars(d, x, base, values, width, gap, scale, p=1.0, fill=ORANGE, other=BLUE, labels=None):
    f = font(FONT_B, 30)
    for i, v in enumerate(values):
        h = v * scale * ease((p - i * 0.12) / 0.6)
        bx = x + i * (width + gap)
        d.rounded_rectangle([bx, base - h, bx + width, base], radius=8,
                            fill=fill if i == 0 else other)
        if labels and i < len(labels):
            label(d, labels[i], bx + width / 2, base + 12, f, DIM)


# ------------------------------------------------------------------ metabolism

def d_amino_pool(d, box, t, dur):
    """A pool of amino acids fed from food on one side and breakdown on the other."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    top, bot = y0 + 190, y0 + 470
    p = ease(t / 0.6)
    d.rounded_rectangle([cx - 250, top, cx + 250, bot], radius=26,
                        outline=lerp(BG, (150, 156, 168), p), width=5)
    level = bot - 30 - 150 * ease((t - 0.5) / 1.4)
    if t > 0.5:
        d.rounded_rectangle([cx - 240, level, cx + 240, bot - 10], radius=18, fill=(28, 32, 40))
    for i in range(18):
        fx = cx - 220 + (i * 97) % 430
        fy = bot - 40 - ((i * 61) % 120)
        if fy > level + 8:
            q = ease((t - 0.6 - i * 0.04) / 0.5)
            if q > 0:
                d.ellipse([fx - 9, fy - 9, fx + 9, fy + 9], fill=lerp(BG, ORANGE, q))
    for side, name in ((-1, "FROM FOOD"), (1, "FROM BREAKDOWN")):
        arrow(d, cx + side * 420, top + 40, cx + side * 262, top + 40,
              ease((t - 0.1) / 0.5), fill=lerp(BG, INK, 1), width=6)
        label(d, name, cx + side * 330, top - 62, font(FONT_B, 28), DIM, ease((t - 0.2) / 0.5))
    chip(d, cx, top - 130, "AMINO ACID POOL", font(FONT_B, 34), fg=INK, p=ease(t / 0.5))


def d_mps_balance(d, box, t, dur):
    """A balance scale: protein made on one side, protein broken down on the other."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    py = y0 + 420
    p = ease(t / 0.5)
    tilt = 0.20 * ease((t - 0.8) / 1.2)
    d.polygon([(cx - 70, py), (cx + 70, py), (cx, py - 150)], fill=lerp(BG, (44, 48, 58), p))
    d.line([cx, py - 150, cx, py - 330], fill=lerp(BG, (150, 156, 168), p), width=8)
    bx = cx
    by = py - 330
    lx, ly = bx - 300 * math.cos(tilt), by - 300 * math.sin(tilt)
    rx, ry = bx + 300 * math.cos(tilt), by + 300 * math.sin(tilt)
    d.line([lx, ly, rx, ry], fill=lerp(BG, (170, 176, 188), p), width=8)
    for (px, pyy, name, col) in ((lx, ly, "MADE", ORANGE), (rx, ry, "BROKEN DOWN", BLUE)):
        d.line([px, pyy, px, pyy + 70], fill=lerp(BG, (150, 156, 168), p), width=5)
        d.arc([px - 90, pyy + 44, px + 90, pyy + 132], 0, 180,
              fill=lerp(BG, (150, 156, 168), p), width=5)
        chip(d, px, pyy + 150, name, font(FONT_B, 28), fg=col, p=ease((t - 0.6) / 0.5))
    label(d, "MUSCLE PROTEIN", cx, y0 - 10, font(FONT_R, 36), DIM, ease(t / 0.5))


def d_ribosome(d, box, t, dur):
    """A ribosome reading a strand and building a chain of amino acids."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    sy = y0 + 420
    p = ease(t / 0.5)
    pts = [(x0 + 90 + i * 30, sy + 26 * math.sin(i * 0.45)) for i in range(29)]
    d.line(pts, fill=lerp(BG, (120, 126, 140), p), width=8, joint="curve")
    d.ellipse([cx - 120, sy - 150, cx + 60, sy - 10], fill=lerp(BG, (40, 44, 54), p),
              outline=lerp(BG, (150, 156, 168), p), width=5)
    d.ellipse([cx - 60, sy - 110, cx + 120, sy + 30], fill=lerp(BG, (32, 36, 44), p),
              outline=lerp(BG, (150, 156, 168), p), width=5)
    for i in range(7):
        q = ease((t - 0.5 - i * 0.22) / 0.5)
        if q <= 0:
            continue
        bx = cx + 150 + i * 46
        by = sy - 150 - i * 18
        d.ellipse([bx - 18, by - 18, bx + 18, by + 18], fill=lerp(BG, ORANGE, q))
        if i:
            d.line([bx - 46, by + 18, bx - 18, by + 18], fill=lerp(BG, (170, 176, 188), q), width=5)
    chip(d, cx, y0 + 30, "BUILDING MUSCLE PROTEIN", font(FONT_B, 32), p=ease(t / 0.5))


def d_liver_loop(d, box, t, dur):
    """Gut, blood, muscle, liver: where amino acids go and how nitrogen leaves."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 330
    R = 210
    names = ["GUT", "BLOOD", "MUSCLE", "LIVER"]
    p = ease(t / 0.5)
    for i, name in enumerate(names):
        a = -math.pi / 2 + i * math.pi / 2
        nx, ny = cx + R * math.cos(a), cy + R * math.sin(a)
        q = ease((t - 0.15 * i) / 0.5)
        d.ellipse([nx - 76, ny - 76, nx + 76, ny + 76], fill=lerp(BG, (24, 28, 35), q),
                  outline=lerp(BG, (150, 156, 168), q), width=5)
        label(d, name, nx, ny - 14, font(FONT_B, 26), INK, q)
        a2 = a + math.pi / 2
        arrow(d, cx + (R + 86) * math.cos(a + 0.18), cy + (R + 86) * math.sin(a + 0.18),
              cx + (R + 86) * math.cos(a2 - 0.18), cy + (R + 86) * math.sin(a2 - 0.18),
              ease((t - 0.6 - 0.1 * i) / 0.5), fill=(120, 126, 140), width=5, head=14)
    chip(d, cx, cy - 22, "WHERE IT GOES", font(FONT_B, 30), fg=DIM, p=p)


def d_fat_vs_muscle(d, box, t, dur):
    """Two tissues side by side: fibre packed muscle against fat cells."""
    x0, y0, x1, y1 = box
    cy = y0 + 300
    for side, name, col in ((-1, "MUSCLE", ORANGE), (1, "FAT", BLUE)):
        cx = (x0 + x1) / 2 + side * 240
        p = ease((t - (0.2 if side < 0 else 0.5)) / 0.6)
        card(d, cx - 190, cy - 170, cx + 190, cy + 170, p)
        if side < 0:
            for i in range(7):
                q = ease((p * 7 - i) / 2.0)
                if q <= 0:
                    continue
                yy = cy - 140 + i * 44
                d.line([cx - 150, yy, cx + 150, yy], fill=lerp(BG, (150, 120, 96), q), width=10)
                for k in range(6):
                    xx = cx - 130 + k * 52
                    d.ellipse([xx - 5, yy - 5, xx + 5, yy + 5], fill=lerp(BG, ORANGE, q))
        else:
            for i in range(3):
                for k in range(3):
                    q = ease((p * 9 - (i * 3 + k)) / 2.0)
                    if q <= 0:
                        continue
                    xx = cx - 110 + k * 110
                    yy = cy - 110 + i * 110
                    d.ellipse([xx - 46, yy - 46, xx + 46, yy + 46],
                              fill=lerp(BG, (30, 40, 62), q), outline=lerp(BG, BLUE, q), width=4)
        chip(d, cx, cy + 232, name, font(FONT_B, 30), fg=col, p=p)


def d_kidney(d, box, t, dur):
    """Nitrogen leaving the body: what happens to protein you cannot use."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    cy = y0 + 250
    p = ease(t / 0.6)
    for side in (-1, 1):
        kx = cx + side * 140
        d.arc([kx - 110, cy - 130, kx + 110, cy + 130], 35 if side < 0 else 145,
              325 if side < 0 else 215, fill=lerp(BG, (186, 132, 132), p), width=52)
        d.ellipse([kx - 34, cy - 44, kx + 34, cy + 44], fill=lerp(BG, (96, 62, 62), p))
        d.line([kx, cy + 110, kx, cy + 200], fill=lerp(BG, (176, 140, 140), p), width=14)
        d.line([kx, cy + 200, cx, cy + 250], fill=lerp(BG, (176, 140, 140), p), width=14)
    for i in range(7):
        q = ease((t - 0.6 - i * 0.12) / 0.7)
        if q <= 0:
            continue
        yy = cy + 270 + q * 160
        d.ellipse([cx - 11, yy - 11, cx + 11, yy + 11], fill=lerp(BG, ORANGE, 1 - 0.55 * q))
    arrow(d, cx, cy + 270, cx, cy + 470, ease((t - 0.6) / 0.6), fill=(120, 126, 140), width=5)
    chip(d, cx, y0 + 24, "NITROGEN OUT", font(FONT_B, 32), p=p)
    label(d, "LIVER AND KIDNEYS", cx, y0 + 500, font(FONT_R, 34), DIM, ease((t - 0.4) / 0.5))


# ------------------------------------------------------------------ studies

def d_participants_grid(d, box, t, dur):
    """The people in the study, one dot each."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 320
    dots(d, cx, cy, 9, 4, 17, 26, ease(t / 1.6), fill=(226, 230, 238))
    chip(d, cx, y0 + 30, "36 YOUNG MEN", font(FONT_B, 34), p=ease(t / 0.5))
    chip(d, cx, cy + 250, "ONE WORKOUT, ONE DOSE", font(FONT_B, 28), fg=DIM, p=ease((t - 1.2) / 0.5))


def d_timeline_dots(d, box, t, dur):
    """When the samples were taken."""
    x0, y0, x1, y1 = box
    y = y0 + 330
    p = ease(t / 0.6)
    d.line([x0 + 90, y, x1 - 90, y], fill=lerp(BG, (120, 126, 140), p), width=6)
    ticks = [("0 h", 0.0), ("1 h", 0.2), ("2 h", 0.34), ("4 h", 0.55), ("12 h", 1.0)]
    for i, (name, frac) in enumerate(ticks):
        xx = x0 + 90 + (x1 - x0 - 180) * frac
        q = ease((t - 0.4 - i * 0.16) / 0.45)
        if q <= 0:
            continue
        d.ellipse([xx - 16, y - 16, xx + 16, y + 16], fill=lerp(BG, ORANGE, q))
        d.line([xx, y - 34, xx, y - 78], fill=lerp(BG, (150, 156, 168), q), width=4)
        label(d, name, xx, y + 40, font(FONT_B, 30), INK, q)
    chip(d, (x0 + x1) / 2, y0 + 30, "BLOOD AND MUSCLE SAMPLES", font(FONT_B, 32), p=p)


def d_biopsy(d, box, t, dur):
    """A needle taking a muscle sample."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, cx - 330, y0 + 150, cx + 40, y0 + 450, p, fill=(24, 28, 35))
    for i in range(6):
        yy = y0 + 190 + i * 44
        d.line([cx - 300, yy, cx - 20, yy], fill=lerp(BG, (128, 96, 82), p), width=9)
    tip = cx - 60 + 150 * ease((t - 0.4) / 0.8)
    d.line([tip - 210, y0 + 300, tip, y0 + 300], fill=lerp(BG, (198, 202, 212), p), width=10)
    d.rectangle([tip, y0 + 288, tip + 18, y0 + 312], fill=lerp(BG, ORANGE, p))
    d.ellipse([cx + 60, y0 + 210, cx + 330, y0 + 480], outline=lerp(BG, (150, 156, 168), p), width=5)
    for i in range(4):
        yy = y0 + 260 + i * 50
        d.line([cx + 100, yy, cx + 290, yy], fill=lerp(BG, (150, 120, 96), p), width=8)
    chip(d, cx, y0 + 40, "MUSCLE BIOPSY", font(FONT_B, 32), p=p)


def d_two_arms(d, box, t, dur):
    """Two groups, two doses, one comparison."""
    x0, y0, x1, y1 = box
    for i, (name, col) in enumerate((("25 g", ORANGE), ("100 g", BLUE))):
        y = y0 + 150 + i * 190
        p = ease((t - 0.15 * i) / 0.5)
        chip(d, x0 + 170, y, name, font(FONT_B, 34), fg=col, p=p)
        arrow(d, x0 + 270, y, x1 - 320, y, ease((t - 0.4 - 0.15 * i) / 0.5), fill=(120, 126, 140))
        card(d, x1 - 310, y - 60, x1 - 40, y + 60, ease((t - 0.7 - 0.15 * i) / 0.5))
        label(d, "SAMPLES", x1 - 175, y - 16, font(FONT_B, 24), DIM, ease((t - 0.8) / 0.5))
    label(d, "TWO GROUPS", (x0 + x1) / 2, y0 + 30, font(FONT_B, 32), INK, ease(t / 0.5))


def d_error_bars(d, box, t, dur):
    """Three results with their spread."""
    x0, y0, x1, y1 = box
    base = y0 + 470
    vals = [0.55, 0.72, 0.68]
    errs = [0.10, 0.16, 0.12]
    f = font(FONT_B, 28)
    for i, (v, e) in enumerate(zip(vals, errs)):
        p = ease((t - 0.15 * i) / 0.6)
        bx = x0 + 180 + i * 280
        h = 330 * v * p
        d.rounded_rectangle([bx - 60, base - h, bx + 60, base], radius=10,
                            fill=(ORANGE if i == 0 else (58, 64, 76)))
        ey = base - 330 * v * p
        eh = 330 * e * p
        d.line([bx, ey - eh, bx, ey + eh], fill=lerp(BG, INK, p), width=5)
        for yy in (ey - eh, ey + eh):
            d.line([bx - 26, yy, bx + 26, yy], fill=lerp(BG, INK, p), width=5)
        label(d, f"GROUP {i + 1}", bx, base + 16, f, DIM, p)
    label(d, "RESULT WITH SPREAD", (x0 + x1) / 2, y0 + 30, font(FONT_B, 30), INK, ease(t / 0.5))


def d_meta_stack(d, box, t, dur):
    """Many studies stacked into one answer."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    for i in range(6):
        q = ease((t - 0.12 * i) / 0.5)
        if q <= 0:
            continue
        yy = y0 + 420 - i * 46
        dx = 8 * (i % 2)
        card(d, cx - 230 + dx, yy - 40, cx + 230 + dx, yy, q, fill=(22, 26, 33), radius=12)
        d.line([cx - 190 + dx, yy - 26, cx - 60 + dx, yy - 26], fill=lerp(BG, DIM, q), width=4)
        d.line([cx - 190 + dx, yy - 14, cx - 120 + dx, yy - 14], fill=lerp(BG, FAINT, q), width=4)
    chip(d, cx, y0 + 30, "MANY STUDIES, ONE ANSWER", font(FONT_B, 30), p=ease(t / 0.5))


def d_dose_ladder(d, box, t, dur):
    """A dose ladder: zero, twenty five, one hundred grams."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.5)
    d.line([cx - 190, y0 + 470, cx - 190, y0 + 170], fill=lerp(BG, (74, 80, 92), p), width=6)
    for i, name in enumerate(("0 g", "25 g", "100 g")):
        y = y0 + 470 - i * 150
        q = ease((t - 0.15 * i) / 0.5)
        d.line([cx - 200, y, cx + 190, y], fill=lerp(BG, (120, 126, 140), q), width=6)
        label(d, name, cx + 280, y - 20, font(FONT_B, 32), INK, q)
    marker = y0 + 470 - 300 * ease((t - 0.7) / 1.0)
    d.ellipse([cx - 214, marker - 22, cx - 166, marker + 22], fill=ORANGE)
    chip(d, cx, y0 + 40, "THE DOSE LADDER", font(FONT_B, 32), p=ease(t / 0.5))


# ------------------------------------------------------------------ food and habits

def _food(d, kind, cx, cy, s, p):
    if kind == "egg":
        d.ellipse([cx - s, cy - s * 0.78, cx + s, cy + s * 0.78], fill=lerp(BG, (240, 232, 214), p))
        d.ellipse([cx - s * 0.42, cy - s * 0.34, cx + s * 0.42, cy + s * 0.34], fill=lerp(BG, (236, 168, 60), p))
    elif kind == "chicken":
        d.ellipse([cx - s * 0.8, cy - s * 0.7, cx + s * 0.5, cy + s * 0.7], fill=lerp(BG, (188, 126, 96), p))
        d.line([cx + s * 0.4, cy, cx + s, cy - s * 0.4], fill=lerp(BG, (226, 220, 210), p), width=int(s * 0.34))
    elif kind == "lentils":
        d.pieslice([cx - s, cy - s * 0.9, cx + s, cy + s * 0.9], 0, 180,
                   fill=lerp(BG, (146, 136, 118), p))
        d.ellipse([cx - s, cy - s * 0.55, cx + s, cy + s * 0.35], fill=lerp(BG, (168, 122, 62), p))
        for k in range(5):
            xx = cx - s * 0.5 + k * s * 0.25
            d.ellipse([xx - 6, cy - s * 0.3, xx + 6, cy - s * 0.16], fill=lerp(BG, (198, 158, 96), p))
    elif kind == "yoghurt":
        d.polygon([(cx - s * 0.7, cy - s * 0.4), (cx + s * 0.7, cy - s * 0.4),
                   (cx + s * 0.5, cy + s * 0.7), (cx - s * 0.5, cy + s * 0.7)], fill=lerp(BG, (232, 236, 244), p))
        d.rectangle([cx - s * 0.78, cy - s * 0.52, cx + s * 0.78, cy - s * 0.36], fill=lerp(BG, ORANGE, p))
    elif kind == "fish":
        d.ellipse([cx - s * 0.9, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45], fill=lerp(BG, (128, 158, 186), p))
        d.polygon([(cx + s * 0.4, cy), (cx + s, cy - s * 0.45), (cx + s, cy + s * 0.45)], fill=lerp(BG, (128, 158, 186), p))
    else:
        d.rounded_rectangle([cx - s * 0.7, cy - s * 0.6, cx + s * 0.7, cy + s * 0.6], radius=10,
                            fill=lerp(BG, (232, 224, 200), p))


def d_food_grid(d, box, t, dur):
    """Where protein actually comes from, with grams per serving."""
    x0, y0, x1, y1 = box
    items = [("egg", "6 g"), ("chicken", "31 g"), ("lentils", "18 g"),
             ("yoghurt", "17 g"), ("fish", "28 g"), ("tofu", "16 g")]
    for i, (kind, grams) in enumerate(items):
        col, row = i % 3, i // 3
        cx = x0 + 170 + col * 290
        cy = y0 + 230 + row * 250
        p = ease((t - 0.1 * i) / 0.5)
        _food(d, kind, cx, cy, 62, p)
        label(d, grams, cx, cy + 92, font(FONT_B, 28), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 30, "PROTEIN PER SERVING", font(FONT_B, 30), p=ease(t / 0.5))


def d_per_100kcal(d, box, t, dur):
    """Two foods compared per hundred calories."""
    x0, y0, x1, y1 = box
    rows = [("CHICKEN BREAST", 0.86, ORANGE), ("WHITE BREAD", 0.28, BLUE)]
    for i, (name, v, col) in enumerate(rows):
        y = y0 + 240 + i * 190
        p = ease((t - 0.2 - 0.2 * i) / 0.7)
        label(d, name, x0 + 120, y - 52, font(FONT_B, 28), INK, p)
        d.rounded_rectangle([x0 + 90, y - 20, x1 - 90, y + 34], radius=12, fill=(24, 28, 35))
        d.rounded_rectangle([x0 + 90, y - 20, x0 + 90 + (x1 - x0 - 180) * v * p, y + 34], radius=12, fill=col)
    chip(d, (x0 + x1) / 2, y0 + 40, "PROTEIN PER 100 KCAL", font(FONT_B, 30), p=ease(t / 0.5))


def d_meal_split(d, box, t, dur):
    """The same total split across the day."""
    x0, y0, x1, y1 = box
    cy = y0 + 300
    for i, name in enumerate(("BREAKFAST", "LUNCH", "DINNER")):
        cx = x0 + 160 + i * 300
        p = ease((t - 0.15 * i) / 0.5)
        d.ellipse([cx - 100, cy - 100, cx + 100, cy + 100], outline=lerp(BG, (150, 156, 168), p), width=5)
        d.ellipse([cx - 62, cy - 62, cx + 62, cy + 62], fill=lerp(BG, (34, 38, 46), p))
        label(d, name, cx, cy + 130, font(FONT_B, 24), DIM, p)
        if i:
            d.line([cx - 150, cy, cx - 130, cy], fill=lerp(BG, DIM, p), width=4)
    chip(d, (x0 + x1) / 2, y0 + 30, "SAME TOTAL, ANY SPLIT", font(FONT_B, 30), p=ease(t / 0.5))


def d_scoop(d, box, t, dur):
    """A scoop of powder against a real serving of food."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2 - 60, y0 + 330
    p = ease(t / 0.6)
    d.arc([cx - 130, cy - 120, cx + 130, cy + 120], 0, 180, fill=lerp(BG, (150, 156, 168), p), width=10)
    d.ellipse([cx - 130, cy - 130, cx + 130, cy - 40], fill=lerp(BG, (92, 84, 76), p))
    d.line([cx + 120, cy - 60, cx + 230, cy - 150], fill=lerp(BG, (150, 156, 168), p), width=12)
    chip(d, cx, cy + 120, "24 g PER SCOOP", font(FONT_B, 32), fg=ORANGE, p=ease((t - 0.5) / 0.5))


def d_label_read(d, box, t, dur):
    """Reading the number on the back of the pack."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, cx - 250, y0 + 110, cx + 250, y0 + 500, p, fill=(236, 238, 242), outline=(236, 238, 242))
    rows = [("PROTEIN", "24 g"), ("CARBS", "3 g"), ("FAT", "2 g")]
    for i, (name, val) in enumerate(rows):
        y = y0 + 190 + i * 90
        q = ease((t - 0.4 - i * 0.18) / 0.5)
        col = (20, 22, 26) if i else (200, 80, 20)
        d.text((cx - 200, y), name, font=font(FONT_B, 34), fill=lerp(BG, col, q))
        d.text((cx + 200 - d.textlength(val, font=font(FONT_B, 34)), y), val,
               font=font(FONT_B, 34), fill=lerp(BG, col, q))
        if i == 0 and q > 0:
            d.rounded_rectangle([cx - 215, y - 12, cx + 215, y + 58], radius=12,
                                outline=lerp(BG, ORANGE, q), width=4)
    chip(d, cx, y0 + 40, "READ THE LABEL", font(FONT_B, 30), p=p)


def d_cost_per_gram(d, box, t, dur):
    """Cost against grams: the cheap way to hit a target."""
    x0, y0, x1, y1 = box
    base = y0 + 460
    items = [("POWDER", 0.9, ORANGE), ("EGGS", 0.55, BLUE), ("BEEF", 0.28, (120, 126, 140))]
    for i, (name, v, col) in enumerate(items):
        p = ease((t - 0.15 * i) / 0.6)
        bx = x0 + 200 + i * 270
        h = 320 * v * p
        d.rounded_rectangle([bx - 70, base - h, bx + 70, base], radius=12, fill=col)
        label(d, name, bx, base + 18, font(FONT_B, 26), DIM, p)
    label(d, "GRAMS PER UNIT COST", (x0 + x1) / 2, y0 + 30, font(FONT_B, 30), INK, ease(t / 0.5))


# ------------------------------------------------------------------ evidence

def d_myth_fact_split(d, box, t, dur):
    """Two halves: what people say, and what the data says."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, x0 + 60, y0 + 120, cx - 20, y0 + 500, p, fill=(26, 18, 20), outline=(96, 60, 62))
    card(d, cx + 20, y0 + 120, x1 - 60, y0 + 500, p, fill=(18, 26, 22), outline=(62, 96, 72))
    label(d, "MYTH", cx - 240, y0 + 150, font(FONT_B, 40), RED, p)
    label(d, "FACT", cx + 240, y0 + 150, font(FONT_B, 40), (120, 210, 140), p)
    q = ease((t - 0.7) / 0.5)
    if q > 0:
        d.line([cx - 340, y0 + 260, cx - 130, y0 + 420], fill=lerp(BG, RED, q), width=10)
        d.line([cx - 130, y0 + 260, cx - 340, y0 + 420], fill=lerp(BG, RED, q), width=10)
        for i in range(3):
            d.line([cx + 90, y0 + 300 + i * 60, cx + 380, y0 + 300 + i * 60],
                   fill=lerp(BG, (150, 156, 168), q), width=6)


def d_not_shown(d, box, t, dur):
    """What the study did not measure."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 300
    p = ease(t / 0.6)
    d.arc([cx - 180, cy - 110, cx + 180, cy + 110], 200, 340, fill=lerp(BG, (170, 176, 188), p), width=7)
    d.arc([cx - 180, cy - 110, cx + 180, cy + 110], 20, 160, fill=lerp(BG, (170, 176, 188), p), width=7)
    d.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], outline=lerp(BG, (170, 176, 188), p), width=7)
    q = ease((t - 0.8) / 0.5)
    d.line([cx - 190, cy + 150, cx + 190, cy - 150], fill=lerp(BG, RED, q), width=10)
    chip(d, cx, y0 + 30, "NOT MEASURED HERE", font(FONT_B, 32), fg=RED, p=ease((t - 1.0) / 0.5))


def d_effect_size(d, box, t, dur):
    """How much bigger the response was."""
    x0, y0, x1, y1 = box
    base = y0 + 440
    for i, (name, v, col) in enumerate((("25 g", 0.42, ORANGE), ("100 g", 0.78, BLUE))):
        p = ease((t - 0.15 * i) / 0.6)
        bx = x0 + 250 + i * 240
        h = 300 * v * p
        d.rounded_rectangle([bx - 90, base - h, bx + 90, base], radius=12, fill=col)
        label(d, name, bx, base + 18, font(FONT_B, 28), DIM, p)
    q = ease((t - 0.9) / 0.6)
    if q > 0:
        d.arc([x0 + 160, base - 340, x0 + 520, base - 60], 300, 350, fill=lerp(BG, (150, 156, 168), q), width=5)
        chip(d, x0 + 640, base - 250, "LONGER SIGNAL", font(FONT_B, 28), fg=ORANGE, p=q)
    label(d, "MUSCLE PROTEIN SYNTHESIS", (x0 + x1) / 2, y0 + 30, font(FONT_B, 28), INK, ease(t / 0.5))


def d_citation_card(d, box, t, dur):
    """The paper behind the claim."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, cx - 330, y0 + 130, cx + 330, y0 + 470, p, fill=(22, 26, 33))
    d.line([cx - 280, y0 + 200, cx + 280, y0 + 200], fill=lerp(BG, DIM, p), width=4)
    for i, w in enumerate((520, 440, 300)):
        d.line([cx - 280, y0 + 250 + i * 56, cx - 280 + w, y0 + 250 + i * 56],
               fill=lerp(BG, FAINT if i else DIM, p), width=6)
    chip(d, cx, y0 + 500, "PEER REVIEWED", font(FONT_B, 28), fg=(120, 210, 140), p=ease((t - 0.7) / 0.5))


def d_question_card(d, box, t, dur):
    """An open question with options."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.5)
    d.text((cx - 62, y0 + 40), "?", font=font(FONT_B, 250), fill=lerp(BG, ORANGE, p))
    for i, name in enumerate(("TOO MUCH?", "TOO LITTLE?", "DOES IT MATTER?")):
        q = ease((t - 0.4 - i * 0.18) / 0.5)
        chip(d, cx, y0 + 400 + i * 96, name, font(FONT_B, 30),
             fg=INK if i < 2 else ORANGE, p=q)


def d_question_open(d, box, t, dur):
    """An open question, with nothing written on the card."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.5)
    card(d, x0 + 70, y0 + 20, x1 - 70, y1 - 20, p=p)
    f = font(FONT_B, 300)
    w = d.textlength("?", font=f)
    d.text((cx - w / 2, (y0 + y1) / 2 - 190), "?", font=f, fill=lerp(BG, ORANGE, p))


def d_clock_24h(d, box, t, dur):
    """A full day, and the small window that got measured."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 320
    R = 210
    p = ease(t / 0.6)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=lerp(BG, (120, 126, 140), p), width=6)
    for i in range(24):
        a = -math.pi / 2 + i * math.pi / 12
        r0 = R - 22 if i % 6 else R - 40
        d.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + R * math.cos(a), cy + R * math.sin(a)],
               fill=lerp(BG, (100, 106, 120), p), width=4)
    q = ease((t - 0.7) / 0.8)
    d.arc([cx - R + 30, cy - R + 30, cx + R - 30, cy + R - 30], -90, -90 + 60 * q,
          fill=ORANGE, width=16)
    label(d, "24 H", cx, cy - 20, font(FONT_B, 40), INK, p)
    chip(d, cx, cy + R + 60, "MEASURED 4 H", font(FONT_B, 28), fg=ORANGE, p=ease((t - 1.2) / 0.5))


def d_scale_up(d, box, t, dur):
    """A small effect seen up close."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2 - 40, y0 + 320
    p = ease(t / 0.6)
    for i in range(7):
        d.line([x0 + 120 + i * 110, y0 + 520, x0 + 120 + i * 110, y0 + 480],
               fill=lerp(BG, FAINT, p), width=4)
    pts = [(x0 + 120 + i * 60, y0 + 500 - 40 * math.sin(i * 0.5) - i * 6) for i in range(12)]
    d.line(pts, fill=lerp(BG, (120, 126, 140), p), width=6, joint="curve")
    q = ease((t - 0.5) / 0.6)
    d.ellipse([cx - 110, cy - 110, cx + 110, cy + 110], outline=lerp(BG, ORANGE, q), width=6)
    d.line([cx + 78, cy + 78, cx + 170, cy + 170], fill=lerp(BG, ORANGE, q), width=12)
    chip(d, cx + 210, cy - 60, "ZOOM IN", font(FONT_B, 28), fg=ORANGE, p=q)


# ------------------------------------------------------------------ registry

DIAGRAMS = {
    "amino_pool": d_amino_pool,
    "mps_balance": d_mps_balance,
    "ribosome": d_ribosome,
    "liver_loop": d_liver_loop,
    "fat_vs_muscle": d_fat_vs_muscle,
    "kidney": d_kidney,
    "participants_grid": d_participants_grid,
    "timeline_dots": d_timeline_dots,
    "biopsy": d_biopsy,
    "two_arms": d_two_arms,
    "error_bars": d_error_bars,
    "meta_stack": d_meta_stack,
    "dose_ladder": d_dose_ladder,
    "food_grid": d_food_grid,
    "per_100kcal": d_per_100kcal,
    "meal_split": d_meal_split,
    "scoop": d_scoop,
    "label_read": d_label_read,
    "cost_per_gram": d_cost_per_gram,
    "myth_fact_split": d_myth_fact_split,
    "not_shown": d_not_shown,
    "effect_size": d_effect_size,
    "citation_card": d_citation_card,
    "question_card": d_question_card,
    "question_open": d_question_open,
    "clock_24h": d_clock_24h,
    "scale_up": d_scale_up,
}

FAMILY = {
    "metabolism": ["amino_pool", "mps_balance", "ribosome", "liver_loop", "fat_vs_muscle", "kidney"],
    "study": ["participants_grid", "timeline_dots", "biopsy", "two_arms", "error_bars", "meta_stack", "dose_ladder"],
    "food": ["food_grid", "per_100kcal", "meal_split", "scoop", "label_read", "cost_per_gram"],
    "evidence": ["myth_fact_split", "not_shown", "effect_size", "citation_card", "question_card",
                 "question_open", "clock_24h", "scale_up"],
}


# ------------------------------------------------------------------ hooks

HOOK_DUR = 2.6

HOOK_BOX = (70, 430, 1010, 1120)


def _fit(d, text, max_w, size=120, floor=44):
    while size > floor:
        f = font(FONT_B, size)
        if d.textlength(text, font=f) <= max_w:
            return f
        size -= 6
    return font(FONT_B, floor)


def hook_slam(d, t, dur, text, img=None):
    """A claim card slams in, gets slashed, then stamped."""
    x0, y0, x1, y1 = HOOK_BOX
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    drop = ease(t / 0.45)
    yy = cy - 260 * (1 - drop)
    card(d, cx - 330, yy - 130, cx + 330, yy + 130, 1.0, fill=(20, 23, 29), outline=(96, 102, 116), radius=26)
    f = _fit(d, text, 560, 120, 52)
    tw = d.textlength(text, font=f)
    d.text((cx - tw / 2, yy - f.size * 0.62), text, font=f, fill=INK)
    slash = ease((t - 0.9) / 0.35)
    if slash > 0:
        ex = cx - 300 + 600 * slash
        d.line([cx - 300, yy + 110, ex, yy - 110], fill=RED, width=14)
    # The stamp lands with the slash. It used to arrive 0.6s later, so for that
    # window the card read as struck out with no word on it: "comparing cold and
    # hot is wrong" rather than "this is a myth" (owner, 2026-12-11).
    stamp = ease((t - 0.9) / 0.35)
    if stamp > 0:
        lay = Image.new("RGBA", (520, 200), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle([8, 8, 512, 192], radius=18, outline=(230, 70, 70, 255), width=10)
        sf = font(FONT_B, 96)
        w = ld.textlength("MYTH", font=sf)
        ld.text(((520 - w) / 2, 40), "MYTH", font=sf, fill=(230, 70, 70, 255))
        lay = lay.rotate(12, expand=True, resample=Image.BICUBIC)
        lay = lay.resize((int(lay.width * (0.7 + 0.3 * stamp)), int(lay.height * (0.7 + 0.3 * stamp))))
        img.paste(lay, (int(cx - lay.width / 2 + 150), int(cy - lay.height / 2 + 74)), lay)


def hook_stamp(d, t, dur, text, img=None):
    """The claim, then a heavy stamp landing on it."""
    x0, y0, x1, y1 = HOOK_BOX
    cx, cy = (x0 + x1) / 2, y0 + 250
    p = ease(t / 0.4)
    card(d, cx - 340, cy - 120, cx + 340, cy + 120, p, fill=(20, 23, 29), outline=(96, 102, 116))
    f = _fit(d, text, 580, 110, 50)
    d.text((cx - d.textlength(text, font=f) / 2, cy - f.size * 0.62), text, font=f, fill=lerp(BG, INK, p))
    land = ease((t - 0.8) / 0.3)
    if land > 0:
        s = 1.30 - 0.28 * land
        lay = Image.new("RGBA", (520, 190), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle([6, 6, 514, 184], radius=16, outline=(240, 122, 26, 255), width=10)
        sf = font(FONT_B, 96)
        w = ld.textlength("WRONG", font=sf)
        ld.text(((520 - w) / 2, 38), "WRONG", font=sf, fill=(240, 122, 26, 255))
        lay = lay.rotate(-9, expand=True, resample=Image.BICUBIC)
        lay = lay.resize((int(lay.width * s), int(lay.height * s)))
        # Owner's note, 2026-12-10: the stamp lands on the card, slanted across its
        # width, a little larger than the first version. The card is fully readable
        # in every frame before it lands (it starts at 0.8s), which is what keeps
        # the claim legible and then stamped rather than hidden.
        img.paste(lay, (int(cx - lay.width / 2 + 96), int(cy - lay.height / 2 + 62)), lay)


def hook_question(d, t, dur, text, img=None):
    """A question mark, the claim, then the real question."""
    x0, y0, x1, y1 = HOOK_BOX
    cx = (x0 + x1) / 2
    p = ease(t / 0.4)
    q = font(FONT_B, 240)
    d.text((cx - d.textlength("?", font=q) / 2, y0 + 20), "?", font=q, fill=lerp(BG, ORANGE, p))
    f = _fit(d, text, 780, 88, 44)
    d.text((cx - d.textlength(text, font=f) / 2, y0 + 330), text, font=f, fill=lerp(BG, INK, ease((t - 0.5) / 0.4)))
    chip(d, cx, y0 + 540, "SO WHAT IS THE LIMIT?", font(FONT_B, 30), fg=ORANGE, p=ease((t - 1.3) / 0.5))


def hook_split(d, t, dur, text, img=None):
    """What you heard, against what the data shows."""
    x0, y0, x1, y1 = HOOK_BOX
    cx = (x0 + x1) / 2
    p = ease(t / 0.5)
    off = 40 * ease((t - 0.3) / 0.6)
    card(d, x0 + 20 - off, y0 + 130, cx - 14 - off, y0 + 520, p, fill=(26, 18, 20), outline=(96, 60, 62))
    card(d, cx + 14 + off, y0 + 130, x1 - 20 + off, y0 + 520, p, fill=(18, 26, 22), outline=(62, 96, 72))
    label(d, "YOU HEARD", cx - 230, y0 + 160, font(FONT_B, 30), RED, p)
    label(d, "THE DATA", cx + 230, y0 + 160, font(FONT_B, 30), (120, 210, 140), p)
    f = _fit(d, text, 330, 56, 30)
    lines = text.split()
    row = 0
    buf = ""
    for w in lines:
        trial = (buf + " " + w).strip()
        if d.textlength(trial, font=f) > 320 and buf:
            d.text((cx - 330 - off, y0 + 230 + row * 62), buf, font=f, fill=lerp(BG, INK, ease((t - 0.6) / 0.4)))
            buf, row = w, row + 1
        else:
            buf = trial
    if buf:
        d.text((cx - 330 - off, y0 + 230 + row * 62), buf, font=f, fill=lerp(BG, INK, ease((t - 0.6) / 0.4)))
    for i in range(3):
        q = ease((t - 0.9 - i * 0.2) / 0.4)
        d.line([cx + 40 + off, y0 + 250 + i * 80, cx + 400 + off, y0 + 250 + i * 80],
               fill=lerp(BG, (150, 156, 168), q), width=8)


HOOKS = {
    "slam": hook_slam,
    "stamp": hook_stamp,
    "question": hook_question,
    "split": hook_split,
}

HOOK_NOTE = {
    "slam": "claim card slams in, gets slashed, MYTH stamp lands",
    "stamp": "claim card, then a WRONG stamp lands on it",
    "question": "question mark, the claim, then the real question",
    "split": "you heard / the data, two panels sliding apart",
}


# ------------------------------------------------------------------ batch two: training

def d_staircase(d, box, t, dur):
    """Progressive overload: the same lift, a little more, again and again."""
    x0, y0, x1, y1 = box
    steps = 6
    w = (x1 - x0 - 160) / steps
    base = y0 + 500
    for i in range(steps):
        p = ease((t - 0.12 * i) / 0.45)
        if p <= 0:
            continue
        h = 60 + i * 62
        bx = x0 + 80 + i * w
        d.rectangle([bx, base - h * p, bx + w - 10, base], fill=lerp(BG, (44, 48, 58), p))
        d.line([bx, base - h * p, bx + w - 10, base - h * p], fill=lerp(BG, ORANGE, p), width=6)
    label(d, "PROGRESSIVE OVERLOAD", (x0 + x1) / 2, y0 + 40, font(FONT_B, 32), INK, ease(t / 0.5))


def d_rep_ranges(d, box, t, dur):
    """Three rep zones under one bracket."""
    x0, y0, x1, y1 = box
    zones = [("STRENGTH", "1-5", (206, 92, 92)), ("HYPERTROPHY", "6-12", ORANGE), ("ENDURANCE", "15+", BLUE)]
    w = (x1 - x0 - 160) / 3
    y = y0 + 300
    for i, (name, reps, col) in enumerate(zones):
        p = ease((t - 0.15 * i) / 0.5)
        bx = x0 + 80 + i * w
        d.rounded_rectangle([bx + 8, y - 90, bx + w - 20, y + 90], radius=16,
                            fill=lerp(BG, (28, 32, 40), p), outline=lerp(BG, col, p), width=5)
        label(d, name, bx + (w - 12) / 2, y - 46, font(FONT_B, 26), col, p)
        label(d, reps, bx + (w - 12) / 2, y + 6, font(FONT_B, 44), INK, p)
    d.line([x0 + 90, y - 140, x1 - 100, y - 140], fill=lerp(BG, DIM, ease((t - 0.6) / 0.4)), width=5)
    label(d, "REPS PER SET", (x0 + x1) / 2, y0 + 40, font(FONT_B, 30), DIM, ease(t / 0.5))


def d_rest_train_week(d, box, t, dur):
    """A week of training and rest, as cells."""
    x0, y0, x1, y1 = box
    cw = (x1 - x0 - 200) / 7
    days = ["M", "T", "W", "T", "F", "S", "S"]
    train = {0, 2, 4}
    for i in range(7):
        p = ease((t - 0.1 * i) / 0.45)
        bx = x0 + 100 + i * cw
        col = ORANGE if i in train else (34, 38, 46)
        d.rounded_rectangle([bx + 6, y0 + 220, bx + cw - 14, y0 + 430], radius=14,
                            fill=lerp(BG, col, p), outline=lerp(BG, FAINT, p), width=3)
        label(d, days[i], bx + (cw - 8) / 2, y0 + 450, font(FONT_B, 28), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 60, "3 SESSIONS, 4 REST DAYS", font(FONT_B, 32), p=ease(t / 0.5))


def d_warmup_ramp(d, box, t, dur):
    """The ramp into a working set."""
    x0, y0, x1, y1 = box
    base = y0 + 480
    pts = [(x0 + 80, base), (x0 + 260, base - 90), (x0 + 440, base - 170), (x0 + 620, base - 300), (x1 - 90, base - 330)]
    p = ease(t / 0.9)
    cut = int(len(pts) * p)
    if cut > 1:
        d.line(pts[:cut], fill=ORANGE, width=10, joint="curve")
    for i, (px, py) in enumerate(pts):
        if ease((t - 0.2 * i) / 0.4) > 0:
            d.ellipse([px - 12, py - 12, px + 12, py + 12], fill=INK)
    label(d, "WARM UP, THEN WORK", (x0 + x1) / 2, y0 + 40, font(FONT_B, 30), INK, ease(t / 0.5))


def d_barbell(d, box, t, dur):
    """A loaded bar: the simplest picture of training."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 320
    p = ease(t / 0.6)
    d.rounded_rectangle([cx - 380, cy - 12, cx + 380, cy + 12], radius=10, fill=lerp(BG, (150, 156, 168), p))
    for side in (-1, 1):
        for k, (w, h, col) in enumerate(((54, 190, (44, 48, 58)), (40, 150, (34, 38, 46)))):
            bx = cx + side * (250 + k * 52)
            d.rounded_rectangle([bx - w / 2, cy - h / 2, bx + w / 2, cy + h / 2], radius=12,
                                fill=lerp(BG, col, p), outline=lerp(BG, ORANGE if k == 0 else DIM, p), width=4)
    chip(d, cx, y0 + 40, "LIFT, THEN EAT", font(FONT_B, 32), p=p)


def d_fibre_types(d, box, t, dur):
    """Two fibre types, drawn differently."""
    x0, y0, x1, y1 = box
    for i, (name, col) in enumerate((("TYPE I", (206, 92, 92)), ("TYPE II", ORANGE))):
        cx = (x0 + x1) / 2 + (i - 0.5) * 380
        p = ease((t - 0.15 * i) / 0.5)
        d.rounded_rectangle([cx - 130, y0 + 180, cx + 130, y0 + 520], radius=20,
                            fill=lerp(BG, (24, 28, 35), p), outline=lerp(BG, col, p), width=5)
        for k in range(9):
            yy = y0 + 210 + k * 34
            if i == 0:
                d.line([cx - 100, yy, cx + 100, yy], fill=lerp(BG, col, p), width=5)
            else:
                for j in range(7):
                    xx = cx - 96 + j * 32
                    d.ellipse([xx - 5, yy - 5, xx + 5, yy + 5], fill=lerp(BG, col, p))
        label(d, name, cx, y0 + 540, font(FONT_B, 30), col, p)
    label(d, "SLOW TWITCH AGAINST FAST TWITCH", (x0 + x1) / 2, y0 + 40, font(FONT_B, 26), DIM, ease(t / 0.5))


def d_damage_repair(d, box, t, dur):
    """The dip after training and the repair that follows."""
    x0, y0, x1, y1 = box
    base = y0 + 340
    pts = []
    for i in range(60):
        x = x0 + 90 + (x1 - x0 - 180) * i / 59
        v = math.exp(-((i - 14) / 11.0) ** 2) * 120 - 40 * (i / 59)
        pts.append((x, base + v))
    p = ease(t / 1.1)
    cut = max(2, int(len(pts) * p))
    d.line(pts[:cut], fill=lerp(BG, ORANGE, 1), width=8, joint="curve")
    d.line([x0 + 90, base, x1 - 90, base], fill=lerp(BG, FAINT, p), width=3)
    chip(d, x0 + 250, base - 170, "DAMAGE", font(FONT_B, 26), fg=(206, 92, 92), p=ease((t - 0.4) / 0.4))
    chip(d, x1 - 260, base - 60, "REPAIR", font(FONT_B, 26), fg=(120, 210, 140), p=ease((t - 0.9) / 0.4))


def d_pre_post_window(d, box, t, dur):
    """The window either side of a session."""
    x0, y0, x1, y1 = box
    y = y0 + 320
    p = ease(t / 0.6)
    d.line([x0 + 90, y, x1 - 90, y], fill=lerp(BG, (120, 126, 140), p), width=6)
    d.rounded_rectangle([x0 + 300, y - 60, x1 - 300, y + 60], radius=14, fill=lerp(BG, (36, 40, 50), p),
                        outline=lerp(BG, ORANGE, p), width=5)
    label(d, "SESSION", (x0 + x1) / 2, y - 18, font(FONT_B, 26), ORANGE, p)
    for side, name in ((-1, "BEFORE"), (1, "AFTER")):
        bx = (x0 + x1) / 2 + side * 300
        d.line([bx, y - 110, bx, y + 110], fill=lerp(BG, DIM, p), width=4)
        label(d, name, bx, y + 130, font(FONT_B, 26), DIM, p)
    label(d, "PROTEIN EITHER SIDE", (x0 + x1) / 2, y0 + 40, font(FONT_B, 30), INK, p)


# ------------------------------------------------------------------ batch two: energy

def d_energy_arrows(d, box, t, dur):
    """What goes in and what goes out."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 320
    p = ease(t / 0.6)
    d.rounded_rectangle([cx - 110, cy - 190, cx + 110, cy + 190], radius=90,
                        fill=lerp(BG, (24, 28, 35), p), outline=lerp(BG, (120, 126, 140), p), width=5)
    arrow(d, cx - 400, cy - 90, cx - 130, cy - 90, ease((t - 0.4) / 0.5), fill=ORANGE, width=8)
    arrow(d, cx + 130, cy - 90, cx + 400, cy - 90, ease((t - 0.6) / 0.5), fill=BLUE, width=8)
    label(d, "IN", cx - 300, cy - 170, font(FONT_B, 30), ORANGE, ease((t - 0.5) / 0.4))
    label(d, "OUT", cx + 300, cy - 170, font(FONT_B, 30), BLUE, ease((t - 0.7) / 0.4))
    chip(d, cx, y0 + 40, "ENERGY BALANCE", font(FONT_B, 30), p=p)


def d_tdee_meter(d, box, t, dur):
    """A meter with a marker showing where a day lands."""
    x0, y0, x1, y1 = box
    y = y0 + 330
    p = ease(t / 0.6)
    segs = 10
    w = (x1 - x0 - 200) / segs
    for i in range(segs):
        col = (40, 44, 54) if i < 6 else (56, 40, 40)
        d.rounded_rectangle([x0 + 100 + i * w + 3, y - 34, x0 + 100 + (i + 1) * w - 3, y + 34],
                            radius=8, fill=lerp(BG, col, p))
    marker = x0 + 100 + w * 6.6 * ease((t - 0.6) / 0.9)
    d.polygon([(marker, y - 70), (marker - 16, y - 100), (marker + 16, y - 100)], fill=ORANGE)
    label(d, "MAINTENANCE", x0 + 100 + w * 6, y + 60, font(FONT_B, 24), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 40, "HOW MUCH YOU BURN", font(FONT_B, 30), p=p)


def d_deficit_slider(d, box, t, dur):
    """A slider: how big the gap is."""
    x0, y0, x1, y1 = box
    y = y0 + 320
    p = ease(t / 0.6)
    d.rounded_rectangle([x0 + 100, y - 12, x1 - 100, y + 12], radius=12, fill=lerp(BG, (40, 44, 54), p))
    pos = x0 + 100 + (x1 - x0 - 200) * 0.62 * ease((t - 0.5) / 0.9)
    d.ellipse([pos - 34, y - 34, pos + 34, y + 34], fill=ORANGE)
    label(d, "SMALL GAP", x0 + 150, y + 60, font(FONT_B, 24), DIM, p)
    label(d, "BIG GAP", x1 - 150, y + 60, font(FONT_B, 24), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 40, "THE GAP YOU CHOOSE", font(FONT_B, 30), p=p)


def d_protein_gauge(d, box, t, dur):
    """A thick ring showing a daily target."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 330
    R = 190
    p = ease(t / 0.6)
    d.arc([cx - R, cy - R, cx + R, cy + R], 140, 400, fill=lerp(BG, (34, 38, 46), p), width=34)
    q = ease((t - 0.5) / 1.1)
    d.arc([cx - R, cy - R, cx + R, cy + R], 140, 140 + 260 * 0.72 * q, fill=ORANGE, width=34)
    label(d, "1.6 g/kg", cx, cy - 30, font(FONT_B, 44), INK, p)
    label(d, "OF THE DAY", cx, cy + 30, font(FONT_B, 24), DIM, p)
    chip(d, cx, y0 + 40, "DAILY TARGET", font(FONT_B, 30), p=p)


def d_plate_stack(d, box, t, dur):
    """Portion size, seen from the side."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    base = y0 + 470
    for i in range(6):
        p = ease((t - 0.12 * i) / 0.4)
        yy = base - i * 46
        d.ellipse([cx - 190, yy - 26, cx + 190, yy + 26], fill=lerp(BG, (34, 38, 46), p),
                  outline=lerp(BG, (120, 126, 140), p), width=4)
    chip(d, cx, y0 + 40, "HOW MUCH IS A SERVING", font(FONT_B, 30), p=ease(t / 0.5))


def d_pie_split(d, box, t, dur):
    """One day of protein, cut into meals."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 320
    R = 190
    p = ease(t / 0.6)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=lerp(BG, (24, 28, 35), p),
              outline=lerp(BG, (120, 126, 140), p), width=5)
    q = ease((t - 0.5) / 0.9)
    for i, col in enumerate((ORANGE, (206, 92, 92), BLUE)):
        d.pieslice([cx - R, cy - R, cx + R, cy + R], -90 + i * 120 * q, -90 + (i + 1) * 120 * q,
                   fill=col)
    label(d, "3 MEALS", cx, cy - 20, font(FONT_B, 40), (14, 16, 20), p)


# ------------------------------------------------------------------ batch two: tracking

def d_sleep_bar(d, box, t, dur):
    """Hours asleep, against the hours you wanted."""
    x0, y0, x1, y1 = box
    base = y0 + 460
    for i, h in enumerate((7.5, 6.0, 8.2, 5.5, 7.0)):
        p = ease((t - 0.12 * i) / 0.5)
        bx = x0 + 150 + i * 150
        d.rounded_rectangle([bx - 44, base - 46 * h * p, bx + 44, base], radius=10,
                            fill=(ORANGE if h >= 7 else (60, 66, 78)))
    d.line([x0 + 90, base - 46 * 7, x1 - 90, base - 46 * 7], fill=lerp(BG, (120, 210, 140), ease((t - 0.8) / 0.4)), width=4)
    chip(d, (x0 + x1) / 2, y0 + 40, "SLEEP, FIVE NIGHTS", font(FONT_B, 30), p=ease(t / 0.5))


def d_hydration_drops(d, box, t, dur):
    """Water, one drop at a time."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 340
    for i in range(8):
        col, row = i % 4, i // 4
        dx = cx + (col - 1.5) * 150
        dy = cy - 60 + row * 170
        p = ease((t - 0.12 * i) / 0.45)
        if p <= 0:
            continue
        d.polygon([(dx, dy - 62 * p), (dx - 44 * p, dy + 26 * p), (dx + 44 * p, dy + 26 * p)],
                  fill=lerp(BG, BLUE, p))
        d.ellipse([dx - 44 * p, dy - 18 * p, dx + 44 * p, dy + 70 * p], fill=lerp(BG, BLUE, p))
    chip(d, cx, y0 + 40, "WATER THROUGH THE DAY", font(FONT_B, 30), p=ease(t / 0.5))


def d_tape_measure(d, box, t, dur):
    """A waist tape: the number that is not the whole story."""
    x0, y0, x1, y1 = box
    cy = y0 + 330
    p = ease(t / 0.7)
    for i in range(14):
        xx = x0 + 100 + i * 58
        d.line([xx, cy - 46, xx, cy + 46], fill=lerp(BG, (150, 156, 168), p), width=4)
        if i % 2 == 0:
            d.line([xx, cy - 46, xx, cy + 20], fill=lerp(BG, INK, p), width=5)
    d.rounded_rectangle([x0 + 90, cy - 56, x1 - 90, cy + 56], radius=10,
                        outline=lerp(BG, ORANGE, p), width=5)
    label(d, "CM", x1 - 140, cy - 120, font(FONT_B, 28), ORANGE, p)
    chip(d, (x0 + x1) / 2, y0 + 40, "MEASURE THE TREND", font(FONT_B, 30), p=ease(t / 0.5))


def d_photo_grid(d, box, t, dur):
    """Three check-ins, side by side."""
    x0, y0, x1, y1 = box
    for i in range(3):
        cx = x0 + 210 + i * 300
        p = ease((t - 0.15 * i) / 0.5)
        d.rounded_rectangle([cx - 110, y0 + 170, cx + 110, y0 + 500], radius=16,
                            fill=lerp(BG, (24, 28, 35), p), outline=lerp(BG, FAINT, p), width=4)
        d.ellipse([cx - 34, y0 + 210, cx + 34, y0 + 278], fill=lerp(BG, (150, 156, 168), p))
        w = 60 - i * 10
        d.rounded_rectangle([cx - w, y0 + 290, cx + w, y0 + 470], radius=18,
                            fill=lerp(BG, (150, 156, 168), p))
        label(d, f"WEEK {i * 4 + 1}", cx, y0 + 520, font(FONT_B, 24), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 40, "SAME LIGHT, SAME POSE", font(FONT_B, 28), p=ease(t / 0.5))


def d_trend_noise(d, box, t, dur):
    """Daily noise against the trend underneath."""
    x0, y0, x1, y1 = box
    base = y0 + 470
    p = ease(t / 0.8)
    for i in range(18):
        xx = x0 + 110 + i * 46
        jitter = [18, -22, 26, -14, 8, -26, 22, -8, 14, -18, 6, -12, 20, -24, 10, -6, 16, -20][i]
        yy = base - 120 - i * 9 + jitter
        d.ellipse([xx - 9, yy - 9, xx + 9, yy + 9], fill=lerp(BG, (120, 126, 140), ease((p * 18 - i) / 3)))
    q = ease((t - 0.9) / 0.7)
    if q > 0:
        d.line([x0 + 100, base - 100, x0 + 100 + (x1 - x0 - 200) * q, base - 100 - 150 * q],
               fill=ORANGE, width=8)
    chip(d, (x0 + x1) / 2, y0 + 40, "TREND, NOT ONE DAY", font(FONT_B, 30), p=ease(t / 0.5))


def d_scale_gauge(d, box, t, dur):
    """A dial with a needle and zones."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 420
    R = 200
    p = ease(t / 0.6)
    d.arc([cx - R, cy - R, cx + R, cy + R], 180, 360, fill=lerp(BG, (40, 44, 54), p), width=26)
    d.arc([cx - R, cy - R, cx + R, cy + R], 250, 300, fill=lerp(BG, (120, 210, 140), p), width=26)
    d.arc([cx - R, cy - R, cx + R, cy + R], 200, 245, fill=lerp(BG, (206, 92, 92), p), width=26)
    ang = math.radians(180 + 90 * ease((t - 0.6) / 1.0))
    d.line([cx, cy, cx + (R - 40) * math.cos(ang), cy + (R - 40) * math.sin(ang)],
           fill=INK, width=8)
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=ORANGE)
    chip(d, cx, y0 + 60, "ONE NUMBER IS NOT THE PICTURE", font(FONT_B, 26), p=p)


# ------------------------------------------------------------------ batch two: evidence

def d_funnel_plot(d, box, t, dur):
    """Small studies scatter wide, big ones sit near the truth."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    d.line([cx - 260, y0 + 150, cx + 260, y0 + 150], fill=lerp(BG, DIM, p), width=4)
    d.line([cx, y0 + 150, cx, y0 + 520], fill=lerp(BG, DIM, p), width=4)
    d.line([cx - 260, y0 + 150, cx - 40, y0 + 520], fill=lerp(BG, FAINT, p), width=3)
    d.line([cx + 260, y0 + 150, cx + 40, y0 + 520], fill=lerp(BG, FAINT, p), width=3)
    spots = [(-200, 190), (-150, 240), (-90, 300), (-60, 380), (-20, 440),
             (150, 210), (90, 270), (40, 340), (20, 420), (10, 480), (-120, 340)]
    for i, (dx, dy) in enumerate(spots):
        q = ease((t - 0.3 - i * 0.08) / 0.4)
        if q <= 0:
            continue
        d.ellipse([cx + dx - 12, y0 + dy - 12, cx + dx + 12, y0 + dy + 12], fill=lerp(BG, ORANGE, q))
    label(d, "EFFECT SIZE", cx + 300, y0 + 140, font(FONT_B, 22), DIM, p)


def d_forest_plot(d, box, t, dur):
    """One line per study, and where they land together."""
    x0, y0, x1, y1 = box
    mid = (x0 + x1) / 2
    p = ease(t / 0.5)
    d.line([mid, y0 + 130, mid, y0 + 500], fill=lerp(BG, DIM, p), width=3)
    rows = [(-120, -40), (10, 90), (-60, 60), (40, 140), (-20, 80), (0, 50)]
    for i, (a, b) in enumerate(rows):
        y = y0 + 170 + i * 56
        q = ease((t - 0.2 - i * 0.1) / 0.45)
        if q <= 0:
            continue
        d.line([mid + a, y, mid + b, y], fill=lerp(BG, (150, 156, 168), q), width=6)
        for xx in (a, b):
            d.line([mid + xx, y - 12, mid + xx, y + 12], fill=lerp(BG, (150, 156, 168), q), width=4)
        d.rounded_rectangle([mid + (a + b) / 2 - 12, y - 12, mid + (a + b) / 2 + 12, y + 12],
                            fill=lerp(BG, ORANGE, q))
    label(d, "EACH STUDY", x0 + 150, y0 + 120, font(FONT_B, 22), DIM, p)


def d_evidence_pyramid(d, box, t, dur):
    """From anecdotes up to reviews."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    tiers = [("REVIEWS", 90), ("TRIALS", 120), ("COHORTS", 120), ("ANECDOTES", 120)]
    yy = y0 + 130
    for i, (name, h) in enumerate(tiers):
        w = 150 + i * 130
        q = ease((t - 0.15 * i) / 0.5)
        d.polygon([(cx - w / 2, yy), (cx + w / 2, yy), (cx + w / 2 + 60, yy + h), (cx - w / 2 - 60, yy + h)],
                  fill=lerp(BG, (28 + i * 6, 32 + i * 6, 40 + i * 6), q),
                  outline=lerp(BG, FAINT, q))
        label(d, name, cx, yy + h / 2 - 12, font(FONT_B, 22), INK if i == 0 else DIM, q)
        yy += h


def d_one_vs_many(d, box, t, dur):
    """One study against the whole body of work."""
    x0, y0, x1, y1 = box
    p = ease(t / 0.6)
    d.ellipse([x0 + 130, y0 + 220, x0 + 250, y0 + 340], fill=lerp(BG, ORANGE, p))
    label(d, "ONE STUDY", x0 + 190, y0 + 370, font(FONT_B, 24), ORANGE, p)
    for i in range(12):
        col, row = i % 4, i // 4
        xx = x1 - 420 + col * 90
        yy = y0 + 220 + row * 90
        q = ease((t - 0.4 - i * 0.06) / 0.4)
        d.ellipse([xx - 22, yy - 22, xx + 22, yy + 22], fill=lerp(BG, (150, 156, 168), q))
    label(d, "THE WHOLE PICTURE", x1 - 240, y0 + 500, font(FONT_B, 24), DIM, p)


def d_headline_vs_paper(d, box, t, dur):
    """The headline and the paper it came from."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, x0 + 60, y0 + 150, cx - 20, y0 + 470, p, fill=(26, 20, 20), outline=(120, 70, 70))
    for i, w in enumerate((300, 260, 200)):
        d.line([x0 + 110, y0 + 210 + i * 50, x0 + 110 + w, y0 + 210 + i * 50],
               fill=lerp(BG, (226, 74, 74), p), width=14 if i == 0 else 6)
    label(d, "HEADLINE", cx - 230, y0 + 500, font(FONT_B, 26), (226, 74, 74), p)
    card(d, cx + 20, y0 + 150, x1 - 60, y0 + 470, p, fill=(18, 24, 30), outline=(60, 80, 110))
    for i, w in enumerate((280, 250, 290, 180)):
        d.line([cx + 70, y0 + 200 + i * 40, cx + 70 + w, y0 + 200 + i * 40],
               fill=lerp(BG, FAINT if i else DIM, p), width=6)
    label(d, "THE PAPER", cx + 230, y0 + 500, font(FONT_B, 26), DIM, p)


def d_dice_card(d, box, t, dur):
    """Chance, drawn as dice."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 330
    p = ease(t / 0.6)
    for i, (dx, dy, pips) in enumerate(((-110, -20, ((0.28, 0.28), (0.72, 0.72))),
                                        (70, 60, ((0.28, 0.28), (0.5, 0.5), (0.72, 0.72))))):
        q = ease((t - 0.18 * i) / 0.5)
        if q <= 0:
            continue
        s = 150 * (0.75 + 0.25 * q)
        bx, by = cx + dx - s / 2, cy + dy - s / 2
        d.rounded_rectangle([bx, by, bx + s, by + s], radius=22,
                            fill=lerp(BG, (238, 241, 246), q), outline=lerp(BG, (150, 156, 168), q), width=4)
        for (fx, fy) in pips:
            px, py = bx + s * fx, by + s * fy
            d.ellipse([px - s * 0.09, py - s * 0.09, px + s * 0.09, py + s * 0.09],
                      fill=lerp(BG, (24, 26, 30), q))
    chip(d, cx, y0 + 40, "COULD THIS BE CHANCE?", font(FONT_B, 30), p=p)


# ------------------------------------------------------------------ batch two: food and coaching

def d_traffic_light(d, box, t, dur):
    """Three lights against three rows."""
    x0, y0, x1, y1 = box
    cols = [((206, 92, 92), "HIGH"), ((226, 176, 60), "MEDIUM"), ((120, 210, 140), "LOW")]
    for i, (col, name) in enumerate(cols):
        cx = x0 + 210 + i * 280
        p = ease((t - 0.15 * i) / 0.5)
        d.ellipse([cx - 62, y0 + 180, cx + 62, y0 + 304], fill=lerp(BG, col, p))
        label(d, name, cx, y0 + 330, font(FONT_B, 26), DIM, p)
    chip(d, (x0 + x1) / 2, y0 + 40, "SOMEONE ELSE'S TRAFFIC LIGHT", font(FONT_B, 26), p=ease(t / 0.5))


def d_grocery_basket(d, box, t, dur):
    """A basket of the week, not one meal."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    d.polygon([(cx - 230, y0 + 260), (cx + 230, y0 + 260), (cx + 180, y0 + 500), (cx - 180, y0 + 500)],
              fill=lerp(BG, (26, 30, 37), p), outline=lerp(BG, (150, 156, 168), p))
    d.arc([cx - 150, y0 + 170, cx + 150, y0 + 350], 200, 340, fill=lerp(BG, (150, 156, 168), p), width=8)
    for i, kind in enumerate(("egg", "chicken", "fish")):
        q = ease((t - 0.4 - i * 0.15) / 0.4)
        _food(d, kind, cx - 120 + i * 120, y0 + 300, 44, q)
    chip(d, cx, y0 + 60, "A WEEK OF FOOD", font(FONT_B, 30), p=p)


def d_supplement_shelf(d, box, t, dur):
    """Three bottles, one tick, two crosses."""
    x0, y0, x1, y1 = box
    shelf = y0 + 430
    for i, ok in enumerate((True, False, False)):
        cx = x0 + 230 + i * 270
        p = ease((t - 0.15 * i) / 0.5)
        d.rounded_rectangle([cx - 70, shelf - 220, cx + 70, shelf], radius=14,
                            fill=lerp(BG, (30, 34, 42), p), outline=lerp(BG, FAINT, p), width=4)
        d.rounded_rectangle([cx - 34, shelf - 260, cx + 34, shelf - 214], radius=8,
                            fill=lerp(BG, (60, 66, 78), p))
        col = (120, 210, 140) if ok else (206, 92, 92)
        q = ease((t - 0.7 - i * 0.15) / 0.4)
        if ok:
            d.line([cx - 26, shelf - 120, cx - 4, shelf - 96], fill=lerp(BG, col, q), width=10)
            d.line([cx - 4, shelf - 96, cx + 30, shelf - 150], fill=lerp(BG, col, q), width=10)
        else:
            d.line([cx - 26, shelf - 150, cx + 26, shelf - 96], fill=lerp(BG, col, q), width=10)
            d.line([cx - 26, shelf - 96, cx + 26, shelf - 150], fill=lerp(BG, col, q), width=10)
    d.rectangle([x0 + 80, shelf, x1 - 80, shelf + 18], fill=lerp(BG, (60, 56, 50), p))
    chip(d, (x0 + x1) / 2, y0 + 40, "MOST OF THE SHELF IS NOISE", font(FONT_B, 26), p=ease(t / 0.5))


def d_coach_clipboard(d, box, t, dur):
    """A coach's list."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    card(d, cx - 240, y0 + 140, cx + 240, y0 + 520, p, fill=(226, 228, 234), outline=(226, 228, 234))
    d.rounded_rectangle([cx - 70, y0 + 116, cx + 70, y0 + 164], radius=10, fill=lerp(BG, (150, 156, 168), p))
    for i in range(4):
        q = ease((t - 0.4 - i * 0.18) / 0.4)
        yy = y0 + 210 + i * 74
        d.rounded_rectangle([cx - 190, yy - 16, cx - 158, yy + 16], radius=6,
                            outline=lerp(BG, (60, 64, 74), q), width=3)
        if q > 0.5:
            d.line([cx - 186, yy, cx - 168, yy + 16], fill=(40, 120, 60), width=6)
            d.line([cx - 168, yy + 16, cx - 148, yy - 20], fill=(40, 120, 60), width=6)
        d.line([cx - 130, yy, cx - 130 + [300, 250, 280, 200][i], yy], fill=(70, 74, 84), width=6)


def d_checkin_bubble(d, box, t, dur):
    """A weekly check-in, as a message."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    p = ease(t / 0.6)
    d.rounded_rectangle([cx - 300, y0 + 190, cx + 300, y0 + 430], radius=40,
                        fill=lerp(BG, (26, 30, 37), p), outline=lerp(BG, FAINT, p), width=4)
    d.polygon([(cx - 200, y0 + 430), (cx - 150, y0 + 430), (cx - 210, y0 + 490)], fill=lerp(BG, (26, 30, 37), p))
    for i in range(3):
        q = ease((t - 0.3 - i * 0.12) / 0.4)
        d.ellipse([cx - 60 + i * 60, y0 + 296, cx - 24 + i * 60, y0 + 332], fill=lerp(BG, (150, 156, 168), q))
    chip(d, cx, y0 + 60, "CHECK IN, THEN ADJUST", font(FONT_B, 28), p=p)


BATCH2 = {
    "staircase": d_staircase, "rep_ranges": d_rep_ranges, "rest_train_week": d_rest_train_week,
    "warmup_ramp": d_warmup_ramp, "barbell": d_barbell, "fibre_types": d_fibre_types,
    "damage_repair": d_damage_repair, "pre_post_window": d_pre_post_window,
    "energy_arrows": d_energy_arrows, "tdee_meter": d_tdee_meter, "deficit_slider": d_deficit_slider,
    "protein_gauge": d_protein_gauge, "plate_stack": d_plate_stack, "pie_split": d_pie_split,
    "sleep_bar": d_sleep_bar, "hydration_drops": d_hydration_drops, "tape_measure": d_tape_measure,
    "photo_grid": d_photo_grid, "trend_noise": d_trend_noise, "scale_gauge": d_scale_gauge,
    "funnel_plot": d_funnel_plot, "forest_plot": d_forest_plot, "evidence_pyramid": d_evidence_pyramid,
    "one_vs_many": d_one_vs_many, "headline_vs_paper": d_headline_vs_paper, "dice_card": d_dice_card,
    "traffic_light": d_traffic_light, "grocery_basket": d_grocery_basket,
    "supplement_shelf": d_supplement_shelf, "coach_clipboard": d_coach_clipboard,
    "checkin_bubble": d_checkin_bubble,
}

DIAGRAMS.update(BATCH2)

FAMILY["training"] = ["staircase", "rep_ranges", "rest_train_week", "warmup_ramp", "barbell",
                      "fibre_types", "damage_repair", "pre_post_window"]
FAMILY["energy"] = ["energy_arrows", "tdee_meter", "deficit_slider", "protein_gauge",
                    "plate_stack", "pie_split"]
FAMILY["tracking"] = ["sleep_bar", "hydration_drops", "tape_measure", "photo_grid",
                      "trend_noise", "scale_gauge"]
FAMILY["evidence"] = FAMILY["evidence"] + ["funnel_plot", "forest_plot", "evidence_pyramid",
                                           "one_vs_many", "headline_vs_paper", "dice_card"]
FAMILY["food"] = FAMILY["food"] + ["traffic_light", "grocery_basket", "supplement_shelf"]
FAMILY["coaching"] = ["coach_clipboard", "checkin_bubble"]


# ------------------------------------------------------------------ batch three: the zoom chain
# Three drawings of the same thing at three distances, so a camera can move
# inside the muscle instead of cutting to a new card: the whole muscle, one
# fascicle of fibres, one fibre.

def d_fascicle(d, box, t, dur):
    """One fascicle, closer in: the bundle of fibres packed side by side."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 300
    n = 7
    w = 62
    gap = 12
    left = cx - (n * w + (n - 1) * gap) / 2
    for i in range(n):
        p = ease((t - 0.08 * i) / 0.4)
        if p <= 0:
            continue
        bx = left + i * (w + gap)
        top = cy - 205 + (i % 2) * 10
        bot = cy + 205 - (i % 2) * 6
        col = ORANGE if i == 3 else (96, 102, 114)
        d.rounded_rectangle([bx, top, bx + w, bot], radius=w / 2,
                            fill=lerp(BG, (26, 30, 38), p), outline=lerp(BG, col, p), width=5)
        for k in range(4):
            yy = top + 70 + k * 95
            d.ellipse([bx + w / 2 - 9, yy - 6, bx + w / 2 + 9, yy + 6], fill=lerp(BG, DIM, p))
    chip(d, cx, y0 + 40, "ONE FASCICLE, MANY FIBRES", font(FONT_B, 30), p=ease(t / 0.5))


def d_fiber(d, box, t, dur):
    """One fibre, closer still: striations, mitochondria, a nucleus at the edge."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, y0 + 310
    p = ease(t / 0.45)
    d.rounded_rectangle([cx - 370, cy - 118, cx + 370, cy + 118], radius=112,
                        fill=lerp(BG, (28, 32, 40), p), outline=lerp(BG, (150, 156, 168), p), width=8)
    for i in range(9):
        x = cx - 300 + i * 75
        d.line([x, cy - 94, x, cy + 94], fill=lerp(BG, (104, 110, 122), ease((t - 0.25 - 0.05 * i) / 0.4)), width=5)
    for i in range(5):
        x = cx - 250 + i * 125
        d.ellipse([x - 27, cy - 17, x + 27, cy + 17], fill=lerp(BG, ORANGE, ease((t - 0.6 - 0.08 * i) / 0.4)))
    d.ellipse([cx + 252, cy - 24, cx + 300, cy + 24], fill=lerp(BG, (206, 92, 92), ease((t - 1.0) / 0.4)))
    label(d, "ONE MUSCLE FIBRE", cx, y0 + 40, font(FONT_B, 32), INK, ease(t / 0.5))


DIAGRAMS.update({"fascicle": d_fascicle, "fiber": d_fiber})
FAMILY["metabolism"] = FAMILY["metabolism"] + ["fascicle", "fiber"]


# ------------------------------------------------------------------ batch four: appetite
# Two drawings the staged breakfast episode needed and did not have: the hunger
# score the trials measured, and the two hormones behind it.

def d_hunger_scale(d, box, t, dur):
    """A hundred point hunger scale, with the drop the trial measured."""
    x0, y0, x1, y1 = box
    left, right = x0 + 120, x1 - 120
    y = y0 + 330
    p = ease(t / 0.5)
    d.line([left, y, right, y], fill=lerp(BG, INK, p), width=6)
    for i in range(11):
        x = left + (right - left) * i / 10
        h = 26 if i % 5 == 0 else 14
        d.line([x, y - h, x, y + h], fill=lerp(BG, DIM, p), width=4)
    label(d, "0", left, y + 70, font(FONT_B, 26), DIM, p)
    label(d, "100", right, y + 70, font(FONT_B, 26), DIM, p)
    before = left + (right - left) * 0.56
    after = left + (right - left) * 0.42
    # Two labels, each pinned to its own tick from the outside, so they can never
    # run together at slot size.
    for cx, text, col, start in ((before, "BEFORE", (150, 156, 168), 0.5), (after, "AFTER", ORANGE, 1.0)):
        q = ease((t - start) / 0.5)
        if q <= 0:
            continue
        f = font(FONT_B, 26)
        w = d.textlength(text, font=f)
        # BEFORE sits further right on the scale, so its label goes outward
        # to the right and AFTER's goes outward to the left.
        tx = cx + 12 if text == "BEFORE" else cx - w - 12
        label(d, text, tx + w / 2, y - 150, f, col, q)
    d.line([before, y - 96, before, y - 34], fill=lerp(BG, (150, 156, 168), ease((t - 0.5) / 0.4)), width=5)
    q = ease((t - 1.0) / 0.5)
    if q > 0:
        d.line([after, y - 96, after, y - 34], fill=lerp(BG, ORANGE, q), width=7)
    chip(d, (x0 + x1) / 2, y0 + 60, "HUNGER SCORE, 7 POINTS DOWN", font(FONT_B, 30), p=ease(t / 0.5))


def d_appetite_hormones(d, box, t, dur):
    """Two hormones, moving in opposite directions after a protein meal."""
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    rows = [("GHRELIN", "HUNGER", -1, (206, 92, 92)), ("GLP-1", "FULLNESS", 1, ORANGE)]
    for i, (name, note, direction, col) in enumerate(rows):
        p = ease((t - 0.2 - 0.3 * i) / 0.5)
        if p <= 0:
            continue
        yy = y0 + 250 + i * 200
        d.rounded_rectangle([cx - 400, yy - 60, cx + 400, yy + 60], radius=18,
                            fill=lerp(BG, (26, 30, 38), p), outline=lerp(BG, (96, 102, 114), p), width=4)
        label(d, name, cx - 240, yy - 22, font(FONT_B, 34), INK, p)
        label(d, note, cx - 240, yy + 18, font(FONT_R, 24), DIM, p)
        # A flat line, then an arrow that clearly goes down (fell) or up (rose).
        ax = cx + 330 if direction < 0 else cx + 236
        d.line([cx + 60, yy, ax, yy], fill=lerp(BG, (96, 102, 114), p), width=5)
        reach = 62 * p
        tip_y = yy - direction * reach
        d.line([ax, yy, ax, tip_y], fill=lerp(BG, col, p), width=10)
        head = 26
        d.polygon([(ax - head, tip_y + direction * head), (ax + head, tip_y + direction * head), (ax, tip_y)],
                  fill=lerp(BG, col, p))
    chip(d, cx, y0 + 60, "APPETITE HORMONES AFTER PROTEIN", font(FONT_B, 28), p=ease(t / 0.5))


DIAGRAMS.update({"hunger_scale": d_hunger_scale, "appetite_hormones": d_appetite_hormones})
FAMILY["metabolism"] = FAMILY["metabolism"] + ["hunger_scale", "appetite_hormones"]
