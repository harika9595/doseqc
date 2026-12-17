import openpyxl
import pytest

from doseqc.grid import PlateFileError, find_grid, read_table
from doseqc.layout import BLANK, CELL_FREE, TREATED, VEHICLE, Well, parse_cell, read_layout
from doseqc.plate import read_plate

GRID = [[""] + [str(c) for c in range(1, 13)]] + [
    [row] + [f"0.{i}{c:02d}" for c in range(1, 13)] for i, row in enumerate("ABCDEFGH", 1)
]


def write_csv(path, rows, delimiter=","):
    path.write_text("\n".join(delimiter.join(row) for row in rows), encoding="utf-8")
    return path


def test_reads_a_plain_grid(tmp_path):
    plate = read_plate(write_csv(tmp_path / "p.csv", GRID))
    assert len(plate.readings) == 96
    assert plate.readings["A1"] == 0.101
    assert plate.readings["H12"] == 0.812


def test_finds_the_grid_under_a_block_of_reader_settings(tmp_path):
    rows = [["Software Version", "3.08"], ["Wavelength", "570"], [],
            ["", "Results"]] + [["", ""] + row for row in GRID] + [["End"]]
    plate = read_plate(write_csv(tmp_path / "p.csv", rows))
    assert plate.readings["C5"] == 0.305


def test_reads_semicolon_files_with_decimal_commas(tmp_path):
    rows = [[cell.replace(".", ",") for cell in row] for row in GRID]
    plate = read_plate(write_csv(tmp_path / "p.csv", rows, delimiter=";"))
    assert plate.readings["B2"] == 0.202


def test_reads_excel(tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Plate 1"])
    sheet.append([None] + list(range(1, 13)))
    for i, row in enumerate("ABCDEFGH", 1):
        sheet.append([row] + [round(i / 10 + c / 1000, 3) for c in range(1, 13)])
    book.save(tmp_path / "p.xlsx")
    plate = read_plate(tmp_path / "p.xlsx")
    assert plate.readings["A1"] == 0.101
    assert plate.readings["H12"] == 0.812


def test_empty_cells_are_skipped_and_text_is_reported(tmp_path):
    rows = [list(row) for row in GRID]
    rows[1][1] = ""        # A1 not read
    rows[2][3] = "OVER"    # B3 overflow
    plate = read_plate(write_csv(tmp_path / "p.csv", rows))
    assert "A1" not in plate.readings and "B3" not in plate.readings
    assert plate.unreadable == ["B3"]


@pytest.mark.parametrize(
    "rows, words",
    [
        ([["well", "value"], ["A1", "0.5"]], "no 96-well grid"),
        ([[""] + [str(c) for c in range(1, 13)]] + [[r] for r in "ABCDEFGH"], "no numbers"),
    ],
)
def test_explains_what_is_wrong_with_a_file(tmp_path, rows, words):
    with pytest.raises(PlateFileError, match=words):
        read_plate(write_csv(tmp_path / "p.csv", rows))


def test_missing_and_unsupported_files(tmp_path):
    with pytest.raises(PlateFileError, match="no such file"):
        read_plate(tmp_path / "nothing.csv")
    (tmp_path / "old.xls").write_bytes(b"x")
    with pytest.raises(PlateFileError, match="save it as .xlsx"):
        read_plate(tmp_path / "old.xls")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", None), ("empty", None), ("-", None),
        ("blank", Well(BLANK)), ("Blank", Well(BLANK)),
        ("vehicle", Well(VEHICLE)), ("Control", Well(VEHICLE)), ("0", Well(VEHICLE)),
        ("10", Well(TREATED, 10.0)), ("0.5", Well(TREATED, 0.5)), ("0,5", Well(TREATED, 0.5)),
        ("cf 10", Well(CELL_FREE, 10.0)), ("CF:0.5", Well(CELL_FREE, 0.5)),
        ("cell-free 30", Well(CELL_FREE, 30.0)), ("10 cf", Well(CELL_FREE, 10.0)),
    ],
)
def test_layout_cells(text, expected):
    assert parse_cell(text) == expected


@pytest.mark.parametrize("text", ["10 uM", "ten", "cf", "-5"])
def test_layout_cells_that_cannot_be_read(text):
    with pytest.raises(PlateFileError):
        parse_cell(text, "B2", "layout.csv")


def test_unit_in_a_cell_is_refused_with_advice():
    with pytest.raises(PlateFileError, match="Do not write the unit"):
        parse_cell("10 uM", "B2", "layout.csv")


def test_reads_a_layout_file(tmp_path):
    rows = [[""] + [str(c) for c in range(1, 13)]] + [[r] + [""] * 12 for r in "ABCDEFGH"]
    rows[2][2], rows[2][3], rows[2][4], rows[2][5] = "vehicle", "blank", "10", "cf 10"
    layout = read_layout(write_csv(tmp_path / "l.csv", rows))
    assert layout == {"B2": Well(VEHICLE), "B3": Well(BLANK), "B4": Well(TREATED, 10.0),
                      "B5": Well(CELL_FREE, 10.0)}
