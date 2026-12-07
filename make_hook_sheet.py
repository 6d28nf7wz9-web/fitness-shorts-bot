"""Build a contact sheet of hook pairs for review."""

import sys

from PIL import Image

import hook_frame as h

PAIRS = [
    ("clean pipe", "clogged pipe"),
    ("auto tuning thermostat", "overheated broken thermostat"),
    ("fresh smartphone battery", "bloated degraded battery"),
    ("a full cup", "an empty cup"),
    ("watered plant", "dried out plant"),
    ("new tire", "bald tire"),
    ("full tank", "empty tank"),
    ("slow metabolism", "fast metabolism"),
]

BAND = (0, 690, 1080, 1470)
CELL = (540, 390)


def main():
    rows = []
    for index, (first, second) in enumerate(PAIRS):
        png = f"/tmp/hook_pair_{index}.png"
        h.render_hook_png(first, second, png)
        distance = h.pair_distance(Image.open(png))
        print(f"{index}: {first} | {second} -> distance {distance:.3f}")
        rows.append(Image.open(png).convert("RGB").crop(BAND).resize(CELL))

    cols = 2
    sheet = Image.new("RGB", (CELL[0] * cols, CELL[1] * ((len(rows) + 1) // cols)), (255, 255, 255))
    for index, cell in enumerate(rows):
        sheet.paste(cell, ((index % cols) * CELL[0], (index // cols) * CELL[1]))
    sheet.save("/downloads/hook_pairs_sheet.png")
    print("sheet:", sheet.size, "/downloads/hook_pairs_sheet.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
