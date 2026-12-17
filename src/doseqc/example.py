"""A made-up plate for trying the tool. Not real data.

Simulated MTT assay: true IC50 5 (in whatever unit), Hill slope 1.2. The
compound is coloured: without cells it adds 0.0004 absorbance per unit of
concentration, which matters at the two highest concentrations.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

from .grid import COLUMNS, ROWS

CONCENTRATIONS = [0.1, 0.3, 1, 3, 10, 30, 100, 300]   # columns 3 to 10
TRUE_IC50, HILL, BOTTOM = 5.0, 1.2, 0.05
BLANK, WINDOW, COLOUR = 0.05, 0.80, 0.0004


def build(seed: int = 7):
    rng = random.Random(seed)
    plate = {row: [""] * 12 for row in ROWS}
    layout = {row: [""] * 12 for row in ROWS}

    def put(row, column, label, value):
        layout[row][column - 1] = label
        plate[row][column - 1] = f"{max(value, 0.0):.3f}"

    for row in "BCDEFG":                      # outer wells are left empty (edge effect)
        put(row, 2, "vehicle", BLANK + WINDOW + rng.gauss(0, 0.03))
        put(row, 11, "blank", BLANK + rng.gauss(0, 0.004))
    for offset, concentration in enumerate(CONCENTRATIONS):
        column = 3 + offset
        fraction = BOTTOM + (1 - BOTTOM) / (1 + (concentration / TRUE_IC50) ** HILL)
        colour = COLOUR * concentration
        for row in "BCD":                     # cells plus compound, in triplicate
            put(row, column, f"{concentration:g}",
                BLANK + WINDOW * fraction + colour + rng.gauss(0, 0.025))
        for row in "EF":                      # compound without cells
            put(row, column, f"cf {concentration:g}", BLANK + colour + rng.gauss(0, 0.004))
    return plate, layout


def write(folder) -> list:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    plate, layout = build()
    written = []
    for name, grid in (("example_plate.csv", plate), ("example_layout.csv", layout)):
        path = folder / name
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow([""] + [str(c) for c in COLUMNS])
            for row in ROWS:
                writer.writerow([row] + grid[row])
        written.append(path)
    return written
