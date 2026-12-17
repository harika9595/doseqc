"""Fit a four-parameter logistic curve to the activity of treated wells, and
check whether the data can support the IC50 that comes out.

    activity = bottom + (top - bottom) / (1 + (concentration / IC50) ** hill)

Every treated well is one point; replicates are not averaged first.

Two IC50 values are reported, because papers mix them up:

    relative IC50   the midpoint of the fitted curve, halfway between its own
                    top and bottom
    absolute IC50   the concentration at which the fitted curve crosses 50%
                    of the vehicle control; it does not exist when the curve
                    never falls that far

The confidence interval is the usual asymptotic one, computed on log10(IC50)
from the covariance of the fit. It is narrower than a profile-likelihood
interval when the curve is poorly defined; the warnings exist to catch those
cases.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from .normalise import Result, Warning_


@dataclass
class FitLimits:
    """Thresholds for the warnings: working conventions, not standards."""

    min_concentrations: int = 5
    plateau_fraction: float = 0.10     # curve within 10% of its span counts as a plateau
    min_points_on_slope: int = 2       # concentrations between 20% and 80% of the span
    hill_range: Tuple[float, float] = (0.5, 3.0)
    max_ci_fold: float = 10.0          # upper limit / lower limit of the IC50 interval
    min_r_squared: float = 0.90


@dataclass
class Fit:
    top: float
    bottom: float
    hill: float
    ic50: float                              # relative IC50
    ic50_low: Optional[float]                # 95% interval; None when it cannot be computed
    ic50_high: Optional[float]
    absolute_ic50: Optional[float]
    r_squared: float
    n_points: int
    n_concentrations: int
    tested_range: Tuple[float, float]
    fixed: List[str] = field(default_factory=list)
    warnings: List[Warning_] = field(default_factory=list)

    def curve(self, concentration: float) -> float:
        return four_pl(concentration, self.top, self.bottom, math.log10(self.ic50), self.hill)

    @property
    def trustworthy(self) -> bool:
        """False when a warning says the IC50 itself is not supported by the data."""
        return not any(w.code in _IC50_UNSUPPORTED for w in self.warnings)


_IC50_UNSUPPORTED = {"DQ101", "DQ103", "DQ104", "DQ106"}


class FitError(ValueError):
    """No curve could be fitted. The message says why."""


def four_pl(concentration, top, bottom, log_ic50, hill):
    return bottom + (top - bottom) / (1 + (concentration / 10 ** log_ic50) ** hill)


def fit_curve(
    result: Result,
    fix_top: Optional[float] = None,
    fix_bottom: Optional[float] = None,
    limits: Optional[FitLimits] = None,
) -> Fit:
    points = [(w.concentration, w.activity) for w in result.wells
              if w.role == "treated" and w.activity is not None]
    return fit_points(points, fix_top, fix_bottom, limits)


def fit_points(
    points: Sequence[Tuple[float, float]],
    fix_top: Optional[float] = None,
    fix_bottom: Optional[float] = None,
    limits: Optional[FitLimits] = None,
) -> Fit:
    import numpy as np
    from scipy.optimize import curve_fit
    from scipy.stats import t as student_t

    limits = limits or FitLimits()
    x = np.array([p[0] for p in points], dtype=float)
    y = np.array([p[1] for p in points], dtype=float)
    concentrations = sorted(set(x.tolist()))
    free = [name for name, fixed in (("top", fix_top), ("bottom", fix_bottom)) if fixed is None]
    free += ["log_ic50", "hill"]
    if len(concentrations) < len(free):
        raise FitError(
            f"Only {len(concentrations)} concentration(s); a curve with {len(free)} free "
            "parameters needs at least that many, and more to be worth trusting."
        )
    if len(x) <= len(free):
        raise FitError(f"Only {len(x)} treated wells; too few to fit {len(free)} parameters.")

    low, high = concentrations[0], concentrations[-1]
    means = {c: float(y[x == c].mean()) for c in concentrations}

    def model(concentration, *values):
        named = dict(zip(free, values))
        return four_pl(
            concentration,
            fix_top if fix_top is not None else named["top"],
            fix_bottom if fix_bottom is not None else named["bottom"],
            named["log_ic50"],
            named["hill"],
        )

    # Starting values from the data; the IC50 starts at the concentration whose
    # mean is closest to halfway between the highest and lowest means.
    y_high, y_low = max(means.values()), min(means.values())
    halfway = (y_high + y_low) / 2
    start_ic50 = min(concentrations, key=lambda c: abs(means[c] - halfway))
    start = {"top": y_high, "bottom": y_low, "log_ic50": math.log10(start_ic50), "hill": 1.0}
    bounds = {
        "top": (-50.0, 300.0),
        "bottom": (-50.0, 300.0),
        "log_ic50": (math.log10(low) - 3, math.log10(high) + 3),
        "hill": (0.05, 20.0),
    }
    try:
        values, covariance = curve_fit(
            model, x, y,
            p0=[start[name] for name in free],
            bounds=([bounds[n][0] for n in free], [bounds[n][1] for n in free]),
            maxfev=20000,
        )
    except (RuntimeError, ValueError) as error:
        raise FitError(f"The fit did not converge: {error}") from None

    named = dict(zip(free, values.tolist()))
    top = fix_top if fix_top is not None else named["top"]
    bottom = fix_bottom if fix_bottom is not None else named["bottom"]
    log_ic50, hill = named["log_ic50"], named["hill"]
    ic50 = 10 ** log_ic50

    residuals = y - model(x, *values)
    total = float(((y - y.mean()) ** 2).sum())
    r_squared = 1 - float((residuals ** 2).sum()) / total if total > 0 else float("nan")

    ic50_low = ic50_high = None
    index = free.index("log_ic50")
    variance = covariance[index][index]
    degrees = len(x) - len(free)
    if degrees > 0 and np.isfinite(variance) and variance >= 0:
        half_width = float(student_t.ppf(0.975, degrees)) * math.sqrt(variance)
        if half_width < 12:   # beyond this the interval is meaningless and overflows
            ic50_low, ic50_high = 10 ** (log_ic50 - half_width), 10 ** (log_ic50 + half_width)

    # Absolute IC50: where the fitted curve crosses 50% of the vehicle control.
    absolute = None
    if top > 50 > bottom:
        absolute = ic50 * ((top - 50) / (50 - bottom)) ** (1 / hill)

    fit = Fit(top, bottom, hill, ic50, ic50_low, ic50_high, absolute, r_squared,
              len(x), len(concentrations), (low, high),
              fixed=[n for n, v in (("top", fix_top), ("bottom", fix_bottom)) if v is not None])
    _check(fit, concentrations, means, limits)
    return fit


def _g(value: float) -> str:
    return f"{value:.3g}"


def _check(fit: Fit, concentrations, means, limits: FitLimits) -> None:
    def warn(code: str, message: str) -> None:
        fit.warnings.append(Warning_(code, message))

    low, high = fit.tested_range
    span = fit.top - fit.bottom
    if fit.n_concentrations < limits.min_concentrations:
        warn("DQ100", f"Only {fit.n_concentrations} concentrations were tested; at least "
                      f"{limits.min_concentrations} are needed to define a curve.")
    if min(means.values()) > 50:
        warn("DQ108", f"Activity never fell below 50% of the control (lowest mean "
                      f"{min(means.values()):.0f}%). Report the result as IC50 > "
                      f"{_g(high)}, not as a number.")
    if span <= 0:
        warn("DQ103", "The fitted curve does not fall with concentration, so there is "
                      "no inhibition to describe with an IC50.")
        return

    if not low <= fit.ic50 <= high:
        side = "below the lowest" if fit.ic50 < low else "above the highest"
        warn("DQ101", f"The IC50 ({_g(fit.ic50)}) lies {side} concentration tested "
                      f"({_g(low)} to {_g(high)}). It is an extrapolation, not a measurement.")
    edge = limits.plateau_fraction * span
    if fit.curve(low) < fit.top - edge and "top" not in fit.fixed:
        warn("DQ102", f"The top of the curve is not defined by the data: at the lowest "
                      f"concentration the curve is already at {fit.curve(low):.0f}%, "
                      f"while the fitted top is {fit.top:.0f}%. Test lower concentrations, "
                      "or fix the top at 100.")
    if fit.curve(high) > fit.bottom + edge and "bottom" not in fit.fixed:
        warn("DQ103", f"The bottom of the curve is not defined by the data: at the highest "
                      f"concentration the curve is still at {fit.curve(high):.0f}%, while "
                      f"the fitted bottom is {fit.bottom:.0f}%. The IC50 depends on where "
                      "the fit guessed the bottom to be.")
    on_slope = [c for c in concentrations
                if fit.bottom + 0.2 * span < fit.curve(c) < fit.top - 0.2 * span]
    if len(on_slope) < limits.min_points_on_slope:
        warn("DQ104", f"Only {len(on_slope)} tested concentration(s) fall on the sloping "
                      "part of the curve (between 20% and 80% of its height). The IC50 "
                      "and the slope are set by too few points; test concentrations "
                      "closer together around the IC50.")
    hill_low, hill_high = limits.hill_range
    if not hill_low <= fit.hill <= hill_high:
        warn("DQ105", f"The Hill slope is {fit.hill:.2f}, outside the usual range "
                      f"{hill_low:g} to {hill_high:g}. A very steep or very shallow curve "
                      "can mean precipitation, a mixed effect or too few points.")
    if fit.ic50_low is None:
        warn("DQ106", "No confidence interval could be computed for the IC50.")
    elif fit.ic50_high / fit.ic50_low > limits.max_ci_fold:
        warn("DQ106", f"The 95% interval of the IC50 spans a factor of "
                      f"{fit.ic50_high / fit.ic50_low:.0f} ({_g(fit.ic50_low)} to "
                      f"{_g(fit.ic50_high)}). The data do not pin the IC50 down.")
    if fit.r_squared < limits.min_r_squared:
        warn("DQ107", f"The curve explains only {fit.r_squared * 100:.0f}% of the variation "
                      f"(R squared {fit.r_squared:.2f}). Look at the plot before using it.")
