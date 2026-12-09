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
    "clock_24h": d_clock_24h,
    "scale_up": d_scale_up,
}

FAMILY = {
    "metabolism": ["amino_pool", "mps_balance", "ribosome", "liver_loop", "fat_vs_muscle", "kidney"],
    "study": ["participants_grid", "timeline_dots", "biopsy", "two_arms", "error_bars", "meta_stack", "dose_ladder"],
    "food": ["food_grid", "per_100kcal", "meal_split", "scoop", "label_read", "cost_per_gram"],
    "evidence": ["myth_fact_split", "not_shown", "effect_size", "citation_card", "question_card", "clock_24h", "scale_up"],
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
    stamp = ease((t - 1.5) / 0.35)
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
        s = 1.15 - 0.25 * land
        lay = Image.new("RGBA", (460, 170), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        ld.rounded_rectangle([6, 6, 454, 164], radius=16, outline=(240, 122, 26, 255), width=10)
        sf = font(FONT_B, 84)
        w = ld.textlength("WRONG", font=sf)
        ld.text(((460 - w) / 2, 34), "WRONG", font=sf, fill=(240, 122, 26, 255))
        lay = lay.rotate(-9, expand=True, resample=Image.BICUBIC)
        lay = lay.resize((int(lay.width * s), int(lay.height * s)))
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
