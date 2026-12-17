import math
import random

import pytest

from doseqc import example
from doseqc.cli import main
from doseqc.fit import FitError, fit_curve, fit_points, four_pl
from doseqc.layout import parse_cell
from doseqc.normalise import normalise
from doseqc.plate import Plate

DOSES = [0.1, 0.3, 1, 3, 10, 30, 100, 300]


def simulate(ic50=5.0, hill=1.2, top=100.0, bottom=5.0, doses=DOSES, noise=2.0,
             replicates=3, seed=1):
    rng = random.Random(seed)
    return [(c, four_pl(c, top, bottom, math.log10(ic50), hill) + rng.gauss(0, noise))
            for c in doses for _ in range(replicates)]


def codes(fit):
    return sorted({w.code for w in fit.warnings})


def test_recovers_the_parameters_of_a_clean_curve():
    fit = fit_points(simulate(noise=0.0))
    assert fit.ic50 == pytest.approx(5.0, rel=1e-4)
    assert fit.hill == pytest.approx(1.2, rel=1e-4)
    assert fit.top == pytest.approx(100.0, abs=0.01)
    assert fit.bottom == pytest.approx(5.0, abs=0.01)
    assert fit.r_squared == pytest.approx(1.0)
    assert fit.warnings == []


def test_interval_holds_the_true_ic50_about_95_times_in_100():
    hits = 0
    for seed in range(200):
        fit = fit_points(simulate(noise=3.0, seed=seed))
        hits += fit.ic50_low <= 5.0 <= fit.ic50_high
    assert 180 <= hits <= 198   # 90% to 99% of 200


def test_estimates_are_not_biased():
    logs = [math.log10(fit_points(simulate(noise=3.0, seed=s)).ic50) for s in range(200)]
    assert 10 ** (sum(logs) / len(logs)) == pytest.approx(5.0, rel=0.02)


def test_absolute_and_relative_ic50_differ_when_the_bottom_is_not_zero():
    fit = fit_points(simulate(bottom=30.0, noise=0.0))
    assert fit.ic50 == pytest.approx(5.0, rel=1e-3)             # midpoint of the curve: 65%
    assert fit.absolute_ic50 > fit.ic50                         # 50% of control comes later
    assert fit.curve(fit.absolute_ic50) == pytest.approx(50.0, abs=0.01)


def test_no_absolute_ic50_when_the_curve_stays_above_half():
    fit = fit_points(simulate(bottom=60.0, noise=0.0))
    assert fit.absolute_ic50 is None
    assert "DQ108" in codes(fit)


def test_fixing_top_and_bottom():
    fit = fit_points(simulate(noise=2.0), fix_top=100.0, fix_bottom=0.0)
    assert (fit.top, fit.bottom, fit.fixed) == (100.0, 0.0, ["top", "bottom"])
    assert fit.absolute_ic50 == pytest.approx(fit.ic50)


def test_ic50_beyond_the_tested_range_is_called_an_extrapolation():
    # true IC50 of 500, highest concentration tested 100
    fit = fit_points(simulate(ic50=500.0, doses=[0.3, 1, 3, 10, 30, 100], noise=1.0))
    found = codes(fit)
    assert "DQ108" in found                       # never below 50%
    assert "DQ103" in found or "DQ101" in found   # bottom undefined and/or extrapolated
    assert not fit.trustworthy


def test_missing_top_plateau():
    # every concentration is at or above the IC50
    fit = fit_points(simulate(ic50=1.0, doses=[1, 3, 10, 30, 100, 300], noise=0.5))
    assert "DQ102" in codes(fit)


def test_missing_bottom_plateau():
    fit = fit_points(simulate(ic50=30.0, doses=[0.1, 0.3, 1, 3, 10, 30, 60], noise=0.5))
    assert "DQ103" in codes(fit)
    assert not fit.trustworthy


def test_too_few_points_on_the_slope():
    # a cliff: 100% up to 3, 5% from 10 on
    points = [(c, y) for c, y in zip(DOSES, [100, 100, 100, 100, 5, 5, 5, 5]) for _ in range(3)]
    points = [(c, y + d) for (c, y), d in zip(points, [0.5, -0.5, 0.2] * 8)]
    fit = fit_points(points)
    assert "DQ104" in codes(fit)
    assert not fit.trustworthy


def test_unusual_hill_slope():
    assert "DQ105" in codes(fit_points(simulate(hill=0.3, doses=[10 ** (i / 2 - 4) for i in range(17)],
                                                noise=0.2)))


def test_noisy_data_is_called_a_poor_fit():
    assert "DQ107" in codes(fit_points(simulate(noise=25.0, seed=3)))


def test_an_interval_spanning_more_than_tenfold_is_flagged():
    # two replicates, heavy noise, bottom never reached
    fit = fit_points(simulate(ic50=40.0, doses=[1, 3, 10, 30, 100], noise=12.0,
                              replicates=2, seed=5))
    assert fit.ic50_low is None or fit.ic50_high / fit.ic50_low > 10
    assert "DQ106" in codes(fit)


def test_few_concentrations():
    fit = fit_points(simulate(doses=[0.3, 3, 30, 300], noise=1.0), fix_top=100.0)
    assert "DQ100" in codes(fit)
    with pytest.raises(FitError, match="concentration"):
        fit_points(simulate(doses=[1, 10, 100], noise=1.0))


def test_flat_data_has_no_ic50():
    rng = random.Random(0)
    fit = fit_points([(c, 100 + rng.gauss(0, 2)) for c in DOSES for _ in range(3)])
    assert "DQ108" in codes(fit)


def test_example_plate_end_to_end(tmp_path, capsys):
    plate_file, layout_file = example.write(tmp_path)
    picture = tmp_path / "curve.png"
    code = main(["fit", str(plate_file), str(layout_file), "--unit", "uM",
                 "--plot", str(picture)])
    printed = capsys.readouterr().out
    assert code == 0
    assert "Relative IC50" in printed and "95% interval" in printed
    assert "NOT SUPPORTED" not in printed
    assert picture.stat().st_size > 5000


def test_example_plate_ic50_is_near_the_simulated_truth(tmp_path):
    from doseqc.layout import read_layout
    from doseqc.plate import read_plate

    plate_file, layout_file = example.write(tmp_path)
    fit = fit_curve(normalise(read_plate(plate_file), read_layout(layout_file)))
    assert fit.ic50 == pytest.approx(example.TRUE_IC50, rel=0.25)
    assert fit.warnings == []


def test_without_cell_free_correction_a_coloured_compound_looks_less_potent(tmp_path):
    """The reason this tool exists: same plate, cell-free wells ignored."""
    grid, labels = example.build()
    plate, with_cf, without_cf = Plate({}), {}, {}
    for row in grid:
        for column, text in enumerate(grid[row], 1):
            if not text:
                continue
            well = f"{row}{column}"
            plate.readings[well] = float(text)
            content = parse_cell(labels[row][column - 1])
            with_cf[well] = content
            if content.role != "cell-free":
                without_cf[well] = content
    plate_b = Plate({w: v for w, v in plate.readings.items() if w in without_cf})
    corrected = normalise(plate, with_cf).doses[-1].mean
    uncorrected = normalise(plate_b, without_cf).doses[-1].mean
    assert uncorrected - corrected > 10      # percentage points at the top concentration
