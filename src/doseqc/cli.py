"""Command line for doseqc."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__, example
from .fit import Fit, FitError, fit_curve
from .grid import PlateFileError
from .layout import read_layout
from .normalise import Limits, NormalisationError, Result, normalise
from .plate import read_plate


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="doseqc",
        description="Quality control for MTT and other 96-well dose-response assays.",
    )
    parser.add_argument("--version", action="version", version=f"doseqc {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    norm = commands.add_parser(
        "normalise", aliases=["normalize"],
        help="turn absorbance readings into percent of the vehicle control",
    )
    norm.add_argument("plate", help="plate-reader file with the 96-well grid (.csv or .xlsx)")
    norm.add_argument("layout", help="layout file saying what is in each well (.csv or .xlsx)")
    norm.add_argument("-o", "--output", help="write the value of every well to this CSV file")
    norm.add_argument("--unit", default="", help="concentration unit, for example uM")

    fit = commands.add_parser(
        "fit", help="normalise the plate, fit the dose-response curve and report the IC50",
    )
    fit.add_argument("plate", help="plate-reader file with the 96-well grid (.csv or .xlsx)")
    fit.add_argument("layout", help="layout file saying what is in each well (.csv or .xlsx)")
    fit.add_argument("--unit", default="", help="concentration unit, for example uM")
    fit.add_argument("--fix-top", type=float, metavar="PERCENT",
                     help="hold the top of the curve at this value (usually 100)")
    fit.add_argument("--fix-bottom", type=float, metavar="PERCENT",
                     help="hold the bottom of the curve at this value (usually 0)")
    fit.add_argument("--plot", metavar="FILE.png", help="save a picture of the curve")
    fit.add_argument("--report", metavar="FILE.html",
                     help="save the whole analysis as one page that opens in a browser")
    fit.add_argument("-o", "--output", help="write the value of every well to this CSV file")

    demo = commands.add_parser("example", help="write a made-up plate and layout to try")
    demo.add_argument("folder", nargs="?", default=".", help="where to write them")
    return parser


def _table(result: Result, unit: str) -> str:
    unit = f" {unit}" if unit else ""
    lines = [f"{'concentration':>16}  {'n':>2}  {'activity %':>10}  {'SD':>6}  background"]
    for dose in result.doses:
        sd = f"{dose.sd:6.1f}" if dose.sd is not None else "     -"
        lines.append(
            f"{dose.concentration:>{16 - len(unit)}g}{unit}  {dose.n:>2}  "
            f"{dose.mean:>10.1f}  {sd}  {dose.background_source} ({dose.background:.3f})"
        )
    return "\n".join(lines)


def _write_wells(result: Result, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["well", "role", "concentration", "absorbance", "background",
                         "activity_percent"])
        for well in result.wells:
            writer.writerow([
                well.well, well.role,
                "" if well.concentration is None else f"{well.concentration:g}",
                f"{well.absorbance:.4f}",
                "" if well.background is None else f"{well.background:.4f}",
                "" if well.activity is None else f"{well.activity:.2f}",
            ])


def _report_fit(fit: Fit, unit: str) -> None:
    unit = f" {unit}" if unit else ""
    codes = {w.code for w in fit.warnings}
    print("Curve (four-parameter logistic, every well one point)")
    fixed = lambda name: " (fixed)" if name in fit.fixed else ""
    print(f"  Top          {fit.top:.1f}%{fixed('top')}")
    print(f"  Bottom       {fit.bottom:.1f}%{fixed('bottom')}")
    print(f"  Hill slope   {fit.hill:.2f}")
    print(f"  R squared    {fit.r_squared:.3f}   ({fit.n_points} wells, "
          f"{fit.n_concentrations} concentrations)")
    print()
    if "DQ108" in codes:
        print(f"IC50 > {fit.tested_range[1]:g}{unit}  (activity never fell below 50%)")
    else:
        note = "" if fit.trustworthy else "   <- NOT SUPPORTED BY THE DATA, see warnings"
        interval = (f"  (95% interval {fit.ic50_low:.3g} to {fit.ic50_high:.3g})"
                    if fit.ic50_low is not None else "  (no interval)")
        print(f"Relative IC50  {fit.ic50:.3g}{unit}{interval}{note}")
        if fit.absolute_ic50 is None:
            print("Absolute IC50  none: the fitted curve does not cross 50% of the control")
        else:
            print(f"Absolute IC50  {fit.absolute_ic50:.3g}{unit}  "
                  "(where the curve crosses 50% of the control)")
    print()


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "example":
        for path in example.write(args.folder):
            print(f"wrote {path}")
        print("These are made-up numbers. Try:\n"
              f"  doseqc fit {Path(args.folder) / 'example_plate.csv'} "
              f"{Path(args.folder) / 'example_layout.csv'} --unit uM --report report.html")
        return 0

    fit = None
    fit_problem = ""
    try:
        result = normalise(read_plate(args.plate), read_layout(args.layout), Limits())
        if args.command == "fit":
            try:
                fit = fit_curve(result, args.fix_top, args.fix_bottom)
            except FitError as error:
                fit_problem = str(error)
    except (PlateFileError, NormalisationError) as error:
        print(f"doseqc: {error}", file=sys.stderr)
        return 2

    print(f"Blank mean    {result.blank_mean:.3f}")
    print(f"Vehicle mean  {result.vehicle_mean:.3f}")
    print(f"Signal window {result.signal_window:.3f}\n")
    print(_table(result, args.unit))
    print()
    if fit is not None:
        _report_fit(fit, args.unit)
    elif fit_problem:
        print(f"No curve was fitted. {fit_problem}\n")
    warnings = result.warnings + (fit.warnings if fit is not None else [])
    if warnings:
        print(f"{len(warnings)} warning(s):")
        for warning in warnings:
            print(f"  {warning.code}  {warning.message}")
    else:
        print("No warnings.")
    if args.command == "fit" and args.plot:
        from .plot import plot_curve

        plot_curve(result, fit, args.plot, args.unit, Path(args.plate).name)
        print(f"\nWrote {args.plot}")
    if args.command == "fit" and args.report:
        from .report import write_report

        write_report(args.report, result, fit, Path(args.plate).name,
                     Path(args.layout).name, args.unit, fit_problem)
        print(f"\nWrote {args.report}")
    print("\nMTT measures metabolic reducing activity, which is why the column says "
          "activity, not viability.")
    if args.output:
        _write_wells(result, args.output)
        print(f"Wrote {args.output}")
    return 1 if fit_problem else 0


if __name__ == "__main__":
    sys.exit(main())
