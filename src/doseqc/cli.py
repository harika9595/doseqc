"""Command line for doseqc."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__, example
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


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "example":
        for path in example.write(args.folder):
            print(f"wrote {path}")
        print("These are made-up numbers. Try:\n"
              f"  doseqc normalise {Path(args.folder) / 'example_plate.csv'} "
              f"{Path(args.folder) / 'example_layout.csv'} --unit uM")
        return 0

    try:
        result = normalise(read_plate(args.plate), read_layout(args.layout), Limits())
    except (PlateFileError, NormalisationError) as error:
        print(f"doseqc: {error}", file=sys.stderr)
        return 2

    print(f"Blank mean    {result.blank_mean:.3f}")
    print(f"Vehicle mean  {result.vehicle_mean:.3f}")
    print(f"Signal window {result.signal_window:.3f}\n")
    print(_table(result, args.unit))
    print()
    if result.warnings:
        print(f"{len(result.warnings)} warning(s):")
        for warning in result.warnings:
            print(f"  {warning.code}  {warning.message}")
    else:
        print("No warnings.")
    print("\nMTT measures metabolic reducing activity, which is why the column says "
          "activity, not viability.")
    if args.output:
        _write_wells(result, args.output)
        print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
