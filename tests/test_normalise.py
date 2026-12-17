import pytest

from doseqc import example
from doseqc.cli import main
from doseqc.layout import BLANK, CELL_FREE, TREATED, VEHICLE, Well, read_layout
from doseqc.normalise import NormalisationError, normalise
from doseqc.plate import Plate, read_plate


def plate_and_layout(**groups):
    """groups: name=(Well, [readings]); wells are named A1, A2, ... in order."""
    readings, layout, i = {}, {}, 0
    for content, values in groups.values():
        for value in values:
            i += 1
            well = f"{'ABCDEFGH'[(i - 1) // 12]}{(i - 1) % 12 + 1}"
            readings[well], layout[well] = value, content
    return Plate(readings), layout


def codes(result):
    return sorted({w.code for w in result.warnings})


GOOD = dict(
    blank=(Well(BLANK), [0.05, 0.05, 0.05]),
    vehicle=(Well(VEHICLE), [0.85, 0.85, 0.85]),
    low=(Well(TREATED, 1.0), [0.85, 0.77, 0.69]),       # 100, 90, 80 %
    high=(Well(TREATED, 10.0), [0.25, 0.25, 0.25]),     # 25 %
    cf_low=(Well(CELL_FREE, 1.0), [0.05, 0.05]),
    cf_high=(Well(CELL_FREE, 10.0), [0.05, 0.05]),
)


def test_activity_is_percent_of_vehicle_after_blank_subtraction():
    result = normalise(*plate_and_layout(**GOOD))
    assert result.blank_mean == pytest.approx(0.05)
    assert result.signal_window == pytest.approx(0.80)
    low, high = result.doses
    assert (low.concentration, low.n) == (1.0, 3)
    assert low.mean == pytest.approx(90.0)
    assert low.sd == pytest.approx(10.0)
    assert high.mean == pytest.approx(25.0)
    assert result.warnings == []


def test_vehicle_wells_come_out_at_100_percent():
    result = normalise(*plate_and_layout(**GOOD))
    vehicle = [w.activity for w in result.wells if w.role == VEHICLE]
    assert vehicle == pytest.approx([100.0, 100.0, 100.0])


def test_cell_free_wells_replace_the_blank_as_background():
    groups = dict(GOOD, cf_high=(Well(CELL_FREE, 10.0), [0.15, 0.15]))  # coloured compound
    result = normalise(*plate_and_layout(**groups))
    high = result.doses[1]
    assert high.background_source == "cell-free"
    assert high.mean == pytest.approx((0.25 - 0.15) / 0.80 * 100)   # 12.5, not 25
    assert codes(result) == ["DQ007"]


def test_without_cell_free_wells_interference_cannot_be_judged():
    groups = {k: v for k, v in GOOD.items() if not k.startswith("cf")}
    result = normalise(*plate_and_layout(**groups))
    assert codes(result) == ["DQ006"]
    assert all(d.background_source == "blank" for d in result.doses)


@pytest.mark.parametrize(
    "change, code",
    [
        (dict(blank=(Well(BLANK), [])), "DQ001"),
        (dict(vehicle=(Well(VEHICLE), [0.85, 0.85])), "DQ002"),
        (dict(vehicle=(Well(VEHICLE), [0.55, 0.85, 1.15])), "DQ003"),
        (dict(high=(Well(TREATED, 10.0), [0.25, 0.25])), "DQ004"),
        (dict(high=(Well(TREATED, 10.0), [0.05, 0.25, 0.45])), "DQ005"),
        (dict(vehicle=(Well(VEHICLE), [0.20, 0.20, 0.20]),
              low=(Well(TREATED, 1.0), [0.2, 0.2, 0.2]),
              high=(Well(TREATED, 10.0), [0.1, 0.1, 0.1])), "DQ008"),
    ],
)
def test_each_problem_gets_its_warning(change, code):
    result = normalise(*plate_and_layout(**dict(GOOD, **change)))
    assert code in codes(result)


def test_wells_without_a_reading_are_reported():
    plate, layout = plate_and_layout(**GOOD)
    del plate.readings["A7"]
    plate.unreadable.append("A7")
    result = normalise(plate, layout)
    assert "DQ009" in codes(result)
    assert result.doses[0].n == 2


def test_readings_outside_the_layout_are_reported():
    plate, layout = plate_and_layout(**GOOD)
    plate.readings["H12"] = 0.9
    assert "DQ010" in codes(normalise(plate, layout))


def test_a_plate_without_vehicle_wells_cannot_be_normalised():
    groups = dict(GOOD, vehicle=(Well(VEHICLE), []))
    with pytest.raises(NormalisationError, match="no vehicle wells"):
        normalise(*plate_and_layout(**groups))


def test_vehicle_not_above_blank_is_refused():
    groups = dict(GOOD, vehicle=(Well(VEHICLE), [0.04, 0.04, 0.04]))
    with pytest.raises(NormalisationError, match="do not read higher"):
        normalise(*plate_and_layout(**groups))


def test_example_plate_recovers_the_curve_it_was_simulated_from(tmp_path):
    plate_file, layout_file = example.write(tmp_path)
    result = normalise(read_plate(plate_file), read_layout(layout_file))
    assert [d.concentration for d in result.doses] == example.CONCENTRATIONS
    for dose in result.doses:
        true = 100 * (example.BOTTOM + (1 - example.BOTTOM)
                      / (1 + (dose.concentration / example.TRUE_IC50) ** example.HILL))
        assert dose.mean == pytest.approx(true, abs=6)
    # the coloured compound is caught at the top concentration
    assert codes(result) == ["DQ007"]


def test_command_line(tmp_path, capsys):
    assert main(["example", str(tmp_path)]) == 0
    out = tmp_path / "wells.csv"
    code = main(["normalise", str(tmp_path / "example_plate.csv"),
                 str(tmp_path / "example_layout.csv"), "--unit", "uM", "-o", str(out)])
    printed = capsys.readouterr().out
    assert code == 0
    assert "300 uM" in printed and "DQ007" in printed
    assert out.read_text().startswith("well,role,concentration,absorbance")
    assert len(out.read_text().splitlines()) == 1 + 6 + 6 + 8 * 5


def test_command_line_reports_a_bad_file(tmp_path, capsys):
    assert main(["normalise", str(tmp_path / "no.csv"), str(tmp_path / "no.csv")]) == 2
    assert "no such file" in capsys.readouterr().err
