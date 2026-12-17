"""Find the 8 x 12 grid of a 96-well plate inside a spreadsheet or CSV file.

Plate readers put the grid anywhere on the sheet, under a block of settings.
The grid is recognised by its labels: a row holding 1 to 12, with the letters
A to H in the column just before the "1", on the rows below.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Optional

ROWS = "ABCDEFGH"
COLUMNS = range(1, 13)


class PlateFileError(ValueError):
    """The file could not be read as a 96-well plate. The message says why."""


def well_names() -> List[str]:
    return [f"{row}{column}" for row in ROWS for column in COLUMNS]


def read_table(path) -> List[List[str]]:
    """The cells of a CSV, TSV or Excel file as text, row by row."""
    path = Path(path)
    if not path.exists():
        raise PlateFileError(f"{path}: no such file")
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_excel(path)
    if suffix == ".xls":
        raise PlateFileError(
            f"{path.name}: old .xls files are not supported. Open it in Excel and "
            "save it as .xlsx or .csv."
        )
    if suffix in (".csv", ".tsv", ".txt"):
        return _read_text(path)
    raise PlateFileError(f"{path.name}: expected a .csv, .tsv, .txt or .xlsx file")


def _read_excel(path: Path) -> List[List[str]]:
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        return [
            ["" if cell is None else str(cell).strip() for cell in row]
            for row in sheet.iter_rows(values_only=True)
        ]
    finally:
        book.close()


def _read_text(path: Path) -> List[List[str]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    first_lines = "\n".join(text.splitlines()[:30])
    delimiter = max(("\t", ";", ","), key=first_lines.count)
    rows = csv.reader(text.splitlines(), delimiter=delimiter)
    return [[cell.strip() for cell in row] for row in rows]


def _column_number(cell: str) -> Optional[int]:
    try:
        number = float(cell)
    except ValueError:
        return None
    return int(number) if number == int(number) else None


def find_grid(table: List[List[str]], name: str = "file") -> Dict[str, str]:
    """Return {well: cell text} for the first labelled 8 x 12 grid in the table."""
    for r, row in enumerate(table):
        for c, cell in enumerate(row):
            if _column_number(cell) != 1 or c == 0:
                continue
            header = [_column_number(x) for x in row[c : c + 12]]
            if header != list(COLUMNS):
                continue
            below = table[r + 1 : r + 9]
            letters = [line[c - 1].upper() if len(line) >= c else "" for line in below]
            if letters != list(ROWS):
                continue
            grid = {}
            for letter, line in zip(ROWS, below):
                cells = line[c : c + 12] + [""] * 12
                for column in COLUMNS:
                    grid[f"{letter}{column}"] = cells[column - 1]
            return grid
    raise PlateFileError(
        f"{name}: no 96-well grid found. The file needs a row with the numbers "
        "1 to 12 and, under it, eight rows that start with the letters A to H."
    )
