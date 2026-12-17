"""Read the absorbance readings of a 96-well plate."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from .grid import PlateFileError, find_grid, read_table


@dataclass
class Plate:
    readings: Dict[str, float]                           # well -> absorbance
    unreadable: List[str] = field(default_factory=list)  # wells with text such as "OVER"


def _number(text: str) -> float:
    text = text.replace(" ", "")
    if "," in text and "." not in text:  # decimal comma: 0,853
        text = text.replace(",", ".")
    return float(text)


def read_plate(path) -> Plate:
    """Read absorbance readings from a plate-reader export or a typed grid.

    Empty cells are wells that were not read. A cell holding text instead of a
    number ("OVER", "OVRFLW", "#N/A") is reported as unreadable.
    """
    grid = find_grid(read_table(path), Path(path).name)
    plate = Plate(readings={})
    for well, text in grid.items():
        if text == "":
            continue
        try:
            plate.readings[well] = _number(text)
        except ValueError:
            plate.unreadable.append(well)
    if not plate.readings:
        raise PlateFileError(f"{Path(path).name}: the grid holds no numbers")
    return plate
