import datetime

from doseqc import __version__, example
from doseqc.cli import main
from doseqc.fit import fit_points
from doseqc.layout import read_layout
from doseqc.normalise import normalise
from doseqc.plate import read_plate
from doseqc.report import build_report


def analysed(tmp_path):
    plate_file, layout_file = example.write(tmp_path)
    return normalise(read_plate(plate_file), read_layout(layout_file))


def test_report_is_one_self_contained_page(tmp_path):
    result = analysed(tmp_path)
    fit = fit_points([(w.concentration, w.activity) for w in result.wells if w.role == "treated"])
    page = build_report(result, fit, "plate.csv", "layout.csv", "uM",
                        when=datetime.datetime(2026, 12, 17, 11, 0))
    assert page.startswith("<!DOCTYPE html>")
    assert "data:image/png;base64," in page            # picture inside the file
    assert "http://" not in page and "https://" not in page   # nothing loaded from outside
    assert "Relative IC50" in page and "95% interval" in page
    assert "DQ007" in page                              # the plate warning is carried over
    assert "plate.csv" in page and "layout.csv" in page and "2026-12-17 11:00" in page
    assert f"doseqc {__version__}" in page
    assert page.count("<tr>") > 40                      # every well is listed


def test_report_says_so_when_the_ic50_is_not_supported(tmp_path):
    result = analysed(tmp_path)
    low_doses = [(w.concentration, w.activity) for w in result.wells
                 if w.role == "treated" and w.concentration <= 3]
    fit = fit_points(low_doses, fix_top=100.0)
    page = build_report(result, fit, "p.csv", "l.csv", "uM")
    assert "IC50 &gt; 3 uM" in page or "not supported by the data" in page


def test_report_without_a_curve(tmp_path):
    page = build_report(analysed(tmp_path), None, "p.csv", "l.csv", fit_problem="Only 2 concentrations.")
    assert "No curve was fitted" in page and "Only 2 concentrations." in page


def test_methods_sentence_names_what_was_done(tmp_path):
    result = analysed(tmp_path)
    fit = fit_points([(w.concentration, w.activity) for w in result.wells if w.role == "treated"],
                     fix_top=100.0)
    page = build_report(result, fit, "p.csv", "l.csv")
    assert "cell-free wells" in page
    assert "with the top fixed at 100%" in page
    assert "four-parameter logistic" in page


def test_file_names_are_escaped(tmp_path):
    page = build_report(analysed(tmp_path), None, "<b>plate</b>.csv", "l.csv")
    assert "<b>plate</b>" not in page and "&lt;b&gt;plate" in page


def test_command_line_writes_the_report(tmp_path, capsys):
    plate_file, layout_file = example.write(tmp_path)
    out = tmp_path / "report.html"
    assert main(["fit", str(plate_file), str(layout_file), "--unit", "uM",
                 "--report", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert "Wrote" in capsys.readouterr().out
