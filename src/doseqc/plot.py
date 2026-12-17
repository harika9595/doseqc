"""Draw the dose-response curve: every well, the fitted curve and the IC50."""

from __future__ import annotations

from typing import Optional

from .fit import Fit
from .normalise import Result


def plot_curve(result: Result, fit: Optional[Fit], path, unit: str = "", title: str = "") -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    figure, axis = plt.subplots(figsize=(6.4, 4.4), dpi=150)
    treated = [w for w in result.wells if w.role == "treated"]
    axis.scatter([w.concentration for w in treated], [w.activity for w in treated],
                 s=22, color="#4c72b0", alpha=0.75, linewidths=0, label="wells", zorder=3)
    low = min(w.concentration for w in treated)
    high = max(w.concentration for w in treated)

    if fit is not None:
        grid = np.logspace(np.log10(low) - 0.3, np.log10(high) + 0.3, 300)
        axis.plot(grid, [fit.curve(c) for c in grid], color="#222222", linewidth=1.6,
                  label="fitted curve", zorder=2)
        supported = fit.trustworthy and not any(w.code == "DQ108" for w in fit.warnings)
        if low / 2 <= fit.ic50 <= high * 2:
            colour = "#c44e52" if supported else "#999999"
            if fit.ic50_low and fit.ic50_high:
                axis.axvspan(max(fit.ic50_low, grid[0]), min(fit.ic50_high, grid[-1]),
                             color=colour, alpha=0.15, linewidth=0, label="95% interval")
            axis.axvline(fit.ic50, color=colour, linewidth=1.2, linestyle="--",
                         label=f"IC50 {fit.ic50:.3g}{' ' + unit if unit else ''}")
        if not supported:
            axis.text(0.03, 0.05, "IC50 not supported by the data: see warnings",
                      transform=axis.transAxes, color="#c44e52", fontsize=9)

    axis.axhline(50, color="#bbbbbb", linewidth=0.8, zorder=1)
    axis.set_xscale("log")
    axis.set_xlabel(f"Concentration ({unit})" if unit else "Concentration")
    axis.set_ylabel("Activity (% of vehicle control)")
    axis.set_ylim(min(-5, min(w.activity for w in treated) - 5),
                  max(115, max(w.activity for w in treated) + 5))
    if title:
        axis.set_title(title, fontsize=10)
    for side in ("top", "right"):
        axis.spines[side].set_visible(False)
    axis.legend(frameon=False, fontsize=8, loc="upper right")
    figure.tight_layout()
    figure.savefig(path, format="png")   # path may be a file name or an open binary file
    plt.close(figure)
