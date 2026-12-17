"""Write the whole analysis as one HTML file that opens in any browser.

The picture is stored inside the file, so the report can be e-mailed or
archived as a single file. It records the input files, the settings and the
version, so that the analysis can be repeated.
"""

from __future__ import annotations

import base64
import datetime
import html
import io
from pathlib import Path
from typing import List, Optional

from . import __version__
from .fit import Fit
from .normalise import Result, Warning_
from .plot import plot_curve

_STYLE = """
body { font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; color: #222;
       max-width: 860px; margin: 2em auto; padding: 0 1em; line-height: 1.45; }
h1 { font-size: 1.5em; margin-bottom: 0.1em; }
h2 { font-size: 1.1em; margin-top: 1.8em; border-bottom: 1px solid #ddd; padding-bottom: 0.2em; }
p.sub { color: #666; margin-top: 0; }
table { border-collapse: collapse; margin: 0.6em 0; }
th, td { padding: 0.25em 0.8em; text-align: right; border-bottom: 1px solid #eee; }
th { border-bottom: 1px solid #999; font-weight: 600; }
td.l, th.l { text-align: left; }
.result { font-size: 1.15em; padding: 0.7em 1em; border-left: 5px solid #2a7; background: #f3faf6; }
.result.bad { border-left-color: #c44e52; background: #fdf3f3; }
ul.warn { padding-left: 0; list-style: none; }
ul.warn li { margin: 0.4em 0; padding: 0.4em 0.7em; background: #fff8e6; border-left: 4px solid #e0a800; }
code { background: #f2f2f2; padding: 0 0.25em; }
img { max-width: 100%; }
.small { color: #666; font-size: 0.9em; }
"""


def _e(text) -> str:
    return html.escape(str(text))


def _headline(fit: Optional[Fit], fit_problem: str, unit: str) -> str:
    unit = f" {_e(unit)}" if unit else ""
    if fit is None:
        return f'<div class="result bad"><b>No curve was fitted.</b> {_e(fit_problem)}</div>'
    codes = {w.code for w in fit.warnings}
    if "DQ108" in codes:
        return (f'<div class="result bad"><b>IC50 &gt; {fit.tested_range[1]:g}{unit}</b><br>'
                "Activity never fell below 50% of the control.</div>")
    interval = (f"95% interval {fit.ic50_low:.3g} to {fit.ic50_high:.3g}{unit}"
                if fit.ic50_low is not None else "no interval could be computed")
    absolute = (f"{fit.absolute_ic50:.3g}{unit}" if fit.absolute_ic50 is not None
                else "none (the curve does not cross 50% of the control)")
    if fit.trustworthy:
        return (f'<div class="result"><b>Relative IC50 {fit.ic50:.3g}{unit}</b> ({interval})<br>'
                f"Absolute IC50 {absolute}</div>")
    return (f'<div class="result bad"><b>Relative IC50 {fit.ic50:.3g}{unit}: not supported '
            f"by the data</b> ({interval})<br>Absolute IC50 {absolute}<br>"
            "See the warnings before using this number.</div>")


def _methods_sentence(result: Result, fit: Optional[Fit]) -> str:
    cell_free = any(d.background_source == "cell-free" for d in result.doses)
    background = ("the mean absorbance of cell-free wells holding the compound at the same "
                  "concentration, or of blank wells where there were none," if cell_free
                  else "the mean absorbance of blank wells")
    text = (f"Absorbance was corrected by subtracting {background} and expressed as a "
            "percentage of the vehicle control.")
    if fit is not None:
        held = {"top": fit.top, "bottom": fit.bottom}
        fixed = "".join(f", with the {name} fixed at {held[name]:g}%" for name in fit.fixed)
        text += (" A four-parameter logistic curve was fitted to the individual wells by "
                 f"least squares{fixed}; the IC50 is given with its asymptotic 95% "
                 "confidence interval.")
    return text + f" Analysis used doseqc {__version__}."


def build_report(
    result: Result,
    fit: Optional[Fit],
    plate_name: str,
    layout_name: str,
    unit: str = "",
    fit_problem: str = "",
    when: Optional[datetime.datetime] = None,
) -> str:
    when = when or datetime.datetime.now()
    picture = io.BytesIO()
    plot_curve(result, fit, picture, unit, plate_name)
    image = base64.b64encode(picture.getvalue()).decode("ascii")
    warnings: List[Warning_] = result.warnings + (fit.warnings if fit is not None else [])
    unit_text = f" ({_e(unit)})" if unit else ""

    parts = [
        "<!DOCTYPE html>", '<html lang="en"><head><meta charset="utf-8">',
        f"<title>doseqc report: {_e(plate_name)}</title>", f"<style>{_STYLE}</style></head><body>",
        f"<h1>Dose-response report</h1>",
        f'<p class="sub">{_e(plate_name)} &middot; {when:%Y-%m-%d %H:%M} &middot; '
        f"doseqc {__version__}</p>",
        _headline(fit, fit_problem, unit),
        f'<p><img alt="Dose-response curve" src="data:image/png;base64,{image}"></p>',
    ]

    parts.append(f"<h2>Warnings ({len(warnings)})</h2>")
    if warnings:
        parts.append('<ul class="warn">' + "".join(
            f"<li><code>{_e(w.code)}</code> {_e(w.message)}</li>" for w in warnings) + "</ul>")
    else:
        parts.append("<p>None.</p>")

    if fit is not None:
        fixed = lambda name: " (fixed)" if name in fit.fixed else ""
        parts += [
            "<h2>Curve</h2><table>",
            f'<tr><td class="l">Top</td><td>{fit.top:.1f}%{fixed("top")}</td></tr>',
            f'<tr><td class="l">Bottom</td><td>{fit.bottom:.1f}%{fixed("bottom")}</td></tr>',
            f'<tr><td class="l">Hill slope</td><td>{fit.hill:.2f}</td></tr>',
            f'<tr><td class="l">R squared</td><td>{fit.r_squared:.3f}</td></tr>',
            f'<tr><td class="l">Points</td><td>{fit.n_points} wells, '
            f"{fit.n_concentrations} concentrations</td></tr>",
            "</table>",
        ]

    parts += [
        "<h2>Controls</h2><table>",
        f'<tr><td class="l">Blank mean</td><td>{result.blank_mean:.3f}</td></tr>',
        f'<tr><td class="l">Vehicle mean</td><td>{result.vehicle_mean:.3f}</td></tr>',
        f'<tr><td class="l">Signal window</td><td>{result.signal_window:.3f}</td></tr>',
        "</table>",
        "<h2>Activity by concentration</h2><table>",
        f"<tr><th>Concentration{unit_text}</th><th>n</th><th>Activity %</th><th>SD</th>"
        '<th class="l">Background</th></tr>',
    ]
    for dose in result.doses:
        sd = f"{dose.sd:.1f}" if dose.sd is not None else "-"
        parts.append(f"<tr><td>{dose.concentration:g}</td><td>{dose.n}</td>"
                     f"<td>{dose.mean:.1f}</td><td>{sd}</td>"
                     f'<td class="l">{_e(dose.background_source)} ({dose.background:.3f})</td></tr>')
    parts.append("</table>")

    parts += ["<h2>Every well</h2><table>",
              '<tr><th class="l">Well</th><th class="l">Role</th><th>Concentration</th>'
              "<th>Absorbance</th><th>Background</th><th>Activity %</th></tr>"]
    for well in result.wells:
        parts.append(
            f'<tr><td class="l">{well.well}</td><td class="l">{_e(well.role)}</td>'
            f"<td>{'' if well.concentration is None else format(well.concentration, 'g')}</td>"
            f"<td>{well.absorbance:.3f}</td>"
            f"<td>{'' if well.background is None else format(well.background, '.3f')}</td>"
            f"<td>{'' if well.activity is None else format(well.activity, '.1f')}</td></tr>")
    parts.append("</table>")

    parts += [
        "<h2>For the methods section</h2>",
        f"<p>{_e(_methods_sentence(result, fit))}</p>",
        '<p class="small">MTT measures the reducing activity of the cells\' metabolism, '
        "which is why this report says activity, not viability.</p>",
        "<h2>How to repeat this analysis</h2>",
        f'<p class="small">Plate file: <code>{_e(plate_name)}</code><br>'
        f"Layout file: <code>{_e(layout_name)}</code><br>"
        f"Software: doseqc {__version__}</p>",
        "</body></html>",
    ]
    return "\n".join(parts)


def write_report(path, *args, **kwargs) -> None:
    Path(path).write_text(build_report(*args, **kwargs), encoding="utf-8")
