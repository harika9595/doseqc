"""Read the plate layout: what is in each well.

The layout is a second 8 x 12 grid, typed by the user. Each cell holds one of:

    blank       medium and MTT, no cells: the background of the plate
    vehicle     cells with solvent only: 100% activity
    10          cells treated with the compound at this concentration
    cf 10       the compound at this concentration WITHOUT cells
                (cell-free control: shows whether the compound itself absorbs
                or reduces MTT)
    (empty)     the well is not used

Concentrations are plain numbers; the unit is given once, on the command line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from .grid import PlateFileError, find_grid, read_table

BLANK, VEHICLE, TREATED, CELL_FREE = "blank", "vehicle", "treated", "cell-free"

_UNUSED = {"", "-", "empty", "unused", "x"}
_BLANK = {"blank", "blk", "medium", "media"}
_VEHICLE = {"vehicle", "control", "ctrl", "untreated", "dmso", "0"}
_CELL_FREE = re.compile(r"^(?:cf|cell[- ]?free|no[- ]?cells?)\s*[:=]?\s*(.+)$|^(.+?)\s*(?:cf|cell[- ]?free)$")


@dataclass(frozen=True)
class Well:
    role: str
    concentration: Optional[float] = None


def _concentration(text: str, well: str, name: str) -> float:
    cleaned = text.replace(" ", "")
    if "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        value = float(cleaned)
    except ValueError:
        raise PlateFileError(
            f"{name}, well {well}: cannot read '{text}'. Write blank, vehicle, a "
            "concentration as a plain number (10 or 0.5), or 'cf 10' for a "
            "cell-free control. Do not write the unit in the cell."
        ) from None
    if value <= 0:
        raise PlateFileError(
            f"{name}, well {well}: a concentration must be above zero; write "
            "'vehicle' for cells without compound."
        )
    return value


def parse_cell(text: str, well: str = "?", name: str = "layout") -> Optional[Well]:
    lowered = text.strip().lower()
    if lowered in _UNUSED:
        return None
    if lowered in _BLANK:
        return Well(BLANK)
    if lowered in _VEHICLE:
        return Well(VEHICLE)
    match = _CELL_FREE.match(lowered)
    if match:
        return Well(CELL_FREE, _concentration(match.group(1) or match.group(2), well, name))
    return Well(TREATED, _concentration(lowered, well, name))


def read_layout(path) -> Dict[str, Well]:
    name = Path(path).name
    grid = find_grid(read_table(path), name)
    layout = {}
    for well, text in grid.items():
        parsed = parse_cell(text, well, name)
        if parsed is not None:
            layout[well] = parsed
    if not layout:
        raise PlateFileError(f"{name}: every well of the layout is empty")
    return layout
