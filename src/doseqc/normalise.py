"""Turn absorbance readings into percentage of the vehicle control, and check
that the plate can support that calculation.

    activity % = (A_well - background) / (mean vehicle - mean blank) x 100

The background is the mean of the blank wells. Where the layout holds
cell-free wells at the same concentration, their mean is used instead, so
that colour or MTT reduction caused by the compound itself is taken out.

MTT measures the reducing activity of the cells' metabolism. The result is
therefore called "activity", not "viability".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, stdev
from typing import Dict, List, Optional

from .layout import BLANK, CELL_FREE, TREATED, VEHICLE, Well
from .plate import Plate


@dataclass
class Limits:
    """Thresholds for the warnings. They are working conventions, not standards;
    change them to match your laboratory's own acceptance criteria."""

    min_replicates: int = 3
    max_vehicle_cv: float = 15.0        # % coefficient of variation of vehicle wells
    max_replicate_sd: float = 15.0      # SD of replicates, in percentage points of activity
    min_signal_window: float = 0.2      # mean vehicle minus mean blank, absorbance units
    max_cell_free_excess: float = 0.05  # cell-free mean above blank mean, absorbance units


@dataclass
class Warning_:
    code: str
    message: str


@dataclass
class WellResult:
    well: str
    role: str
    concentration: Optional[float]
    absorbance: float
    background: Optional[float] = None
    activity: Optional[float] = None  # % of vehicle; treated and vehicle wells only


@dataclass
class DoseSummary:
    concentration: float
    n: int
    mean: float
    sd: Optional[float]               # None with a single replicate
    background: float
    background_source: str            # "blank" or "cell-free"


@dataclass
class Result:
    blank_mean: float
    vehicle_mean: float
    signal_window: float
    wells: List[WellResult]
    doses: List[DoseSummary]
    warnings: List[Warning_] = field(default_factory=list)


class NormalisationError(ValueError):
    """The plate cannot be normalised. The message says what is missing."""


def _cv(values: List[float]) -> Optional[float]:
    if len(values) < 2 or mean(values) == 0:
        return None
    return stdev(values) / abs(mean(values)) * 100


def _fmt(concentration: float) -> str:
    return f"{concentration:g}"


def normalise(plate: Plate, layout: Dict[str, Well], limits: Optional[Limits] = None) -> Result:
    limits = limits or Limits()
    warnings: List[Warning_] = []

    def warn(code: str, message: str) -> None:
        warnings.append(Warning_(code, message))

    by_role: Dict[str, List[str]] = {BLANK: [], VEHICLE: [], TREATED: [], CELL_FREE: []}
    no_reading = []
    for well, content in layout.items():
        if well in plate.readings:
            by_role[content.role].append(well)
        else:
            no_reading.append(well)
    if no_reading:
        unreadable = sorted(set(no_reading) & set(plate.unreadable))
        detail = f" ({', '.join(unreadable)} held text such as OVER)" if unreadable else ""
        warn("DQ009", f"{len(no_reading)} well(s) in the layout have no reading and were "
                      f"left out: {', '.join(sorted(no_reading))}{detail}.")
    not_in_layout = sorted(set(plate.readings) - set(layout))
    if not_in_layout:
        warn("DQ010", f"{len(not_in_layout)} well(s) have a reading but no entry in the "
                      "layout and were ignored.")

    if not by_role[VEHICLE]:
        raise NormalisationError(
            "The layout has no vehicle wells with a reading. Without cells that received "
            "only the solvent there is no 100% to compare against."
        )
    if not by_role[TREATED]:
        raise NormalisationError("The layout has no treated wells with a reading.")

    reading = plate.readings
    if by_role[BLANK]:
        blank_mean = mean(reading[w] for w in by_role[BLANK])
    else:
        blank_mean = 0.0
        warn("DQ001", "No blank wells. The background was taken as zero, so every "
                      "activity value is too high by an unknown amount.")
    vehicle = [reading[w] for w in by_role[VEHICLE]]
    vehicle_mean = mean(vehicle)
    window = vehicle_mean - blank_mean
    if window <= 0:
        raise NormalisationError(
            f"The vehicle wells (mean {vehicle_mean:.3f}) do not read higher than the "
            f"blank wells (mean {blank_mean:.3f}). Check that the layout matches the plate."
        )

    if len(vehicle) < limits.min_replicates:
        warn("DQ002", f"Only {len(vehicle)} vehicle well(s); at least "
                      f"{limits.min_replicates} are needed to judge their spread.")
    vehicle_cv = _cv(vehicle)
    if vehicle_cv is not None and vehicle_cv > limits.max_vehicle_cv:
        warn("DQ003", f"Vehicle wells vary by {vehicle_cv:.1f}% (CV), above the limit of "
                      f"{limits.max_vehicle_cv:g}%. Every activity value rests on their mean.")
    if window < limits.min_signal_window:
        warn("DQ008", f"The signal window (vehicle minus blank) is only {window:.3f} "
                      f"absorbance units, below {limits.min_signal_window:g}. Small "
                      "differences between wells will look large in percent.")

    # Background per concentration: cell-free wells where the plate has them.
    cell_free: Dict[float, List[float]] = {}
    for well in by_role[CELL_FREE]:
        cell_free.setdefault(layout[well].concentration, []).append(reading[well])
    treated: Dict[float, List[str]] = {}
    for well in by_role[TREATED]:
        treated.setdefault(layout[well].concentration, []).append(well)

    if not cell_free:
        warn("DQ006", "No cell-free compound wells. Whether the compound itself absorbs "
                      "at this wavelength or reduces MTT cannot be judged from this plate.")
    else:
        uncovered = sorted(set(treated) - set(cell_free))
        if uncovered:
            warn("DQ006", "No cell-free wells at concentration(s) "
                          f"{', '.join(_fmt(c) for c in uncovered)}; the blank was used as "
                          "their background.")
    for concentration in sorted(cell_free):
        excess = mean(cell_free[concentration]) - blank_mean
        if by_role[BLANK] and excess > limits.max_cell_free_excess:
            warn("DQ007", f"At {_fmt(concentration)}, the compound without cells reads "
                          f"{excess:.3f} above the blank. The compound contributes to the "
                          "signal; the cell-free wells were used as the background here.")

    wells: List[WellResult] = []
    doses: List[DoseSummary] = []
    for well in sorted(by_role[BLANK] + by_role[CELL_FREE], key=_well_order):
        content = layout[well]
        wells.append(WellResult(well, content.role, content.concentration, reading[well]))
    for well in sorted(by_role[VEHICLE], key=_well_order):
        wells.append(WellResult(well, VEHICLE, None, reading[well], blank_mean,
                                (reading[well] - blank_mean) / window * 100))
    for concentration in sorted(treated):
        if concentration in cell_free:
            background, source = mean(cell_free[concentration]), "cell-free"
        else:
            background, source = blank_mean, "blank"
        activities = []
        for well in sorted(treated[concentration], key=_well_order):
            activity = (reading[well] - background) / window * 100
            activities.append(activity)
            wells.append(WellResult(well, TREATED, concentration, reading[well],
                                    background, activity))
        sd = stdev(activities) if len(activities) > 1 else None
        doses.append(DoseSummary(concentration, len(activities), mean(activities), sd,
                                 background, source))
        if len(activities) < limits.min_replicates:
            warn("DQ004", f"Only {len(activities)} replicate(s) at {_fmt(concentration)}; "
                          f"at least {limits.min_replicates} are needed.")
        if sd is not None and sd > limits.max_replicate_sd:
            warn("DQ005", f"Replicates at {_fmt(concentration)} disagree: SD "
                          f"{sd:.1f} percentage points, above the limit of "
                          f"{limits.max_replicate_sd:g}.")

    wells.sort(key=lambda result: _well_order(result.well))
    return Result(blank_mean, vehicle_mean, window, wells, doses, warnings)


def _well_order(well: str):
    return well[0], int(well[1:])
