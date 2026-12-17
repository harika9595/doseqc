# doseqc

Quality control for MTT and other 96-well dose-response assays. It reads the
absorbance readings of a plate and a layout that says what is in each well,
converts the readings to percent of the vehicle control, fits the
dose-response curve, and warns when the data cannot support the IC50.

**Status: pre-alpha.** It normalises a plate, fits a four-parameter logistic
curve and reports the IC50 with a 95% interval. The fit has been checked on
simulated plates with a known IC50 only. It has not been compared against
other software or tested on real plates.

## Why another tool

Programs such as [py50](https://github.com/tlint101/py50) and
[ECCpy](https://github.com/teese/eccpy) already fit dose-response curves. This
one is about the step before: whether the numbers going into the fit can be
trusted. In particular it reads cell-free compound wells, because a coloured
compound, or one that reduces MTT by itself, raises the absorbance without
any cells being alive.

MTT measures the reducing activity of the cells' metabolism. The output is
therefore called *activity*, not viability.

## Install

```
pip install -e ".[dev]"
```

## Try it

```
doseqc example
doseqc fit example_plate.csv example_layout.csv --unit uM --report report.html
```

Open `report.html` in a browser. It is one file holding the result, the
curve, every warning, every well, a sentence for your methods section and
what is needed to repeat the analysis. `--plot curve.png` saves the picture
alone.

`doseqc normalise` does the first half only: percent activity per well and
per concentration, without a curve.

The example is made-up data: a simulated compound with a true IC50 of 5 that
is coloured at high concentration.

## The two files

**Plate.** The file your plate reader saves (`.csv` or `.xlsx`), or a grid you
type yourself. The grid is found by its labels: a row with 1 to 12 and, under
it, eight rows starting with A to H. Anything above or below is ignored.

**Layout.** A second grid of the same shape. Each cell holds one of:

| Cell | Meaning |
|---|---|
| `blank` | medium and MTT, no cells |
| `vehicle` | cells with solvent only: 100% |
| `10` | cells with the compound at this concentration |
| `cf 10` | the compound at this concentration **without cells** |
| (empty) | well not used |

Write concentrations as plain numbers and give the unit once with `--unit`.

## The calculation

```
activity % = (A_well - background) / (mean vehicle - mean blank) x 100
```

The background is the mean of the blank wells, or the mean of the cell-free
wells at the same concentration where the plate has them.

## The fit

```
activity = bottom + (top - bottom) / (1 + (concentration / IC50) ^ hill)
```

Every treated well is one point; replicates are not averaged first. Two IC50
values are printed, because papers mix them up:

- **Relative IC50**: the midpoint of the fitted curve, halfway between its
  own top and bottom.
- **Absolute IC50**: the concentration at which the curve crosses 50% of the
  vehicle control. It does not exist when the curve never falls that far.

`--fix-top 100` and `--fix-bottom 0` hold those values instead of fitting
them. The 95% interval is the asymptotic one, computed on log10(IC50). On
simulated plates with three replicates and eight concentrations it held the
true IC50 in about 94% of 400 runs. It is too narrow when the curve is poorly
defined, which is what the warnings below are for.

## Warnings

About the plate:

| Code | Meaning |
|---|---|
| DQ001 | no blank wells |
| DQ002 | fewer than 3 vehicle wells |
| DQ003 | vehicle wells vary by more than 15% (CV) |
| DQ004 | fewer than 3 replicates at a concentration |
| DQ005 | replicates differ by more than 15 percentage points (SD) |
| DQ006 | no cell-free compound wells, so interference cannot be judged |
| DQ007 | the compound without cells reads more than 0.05 above the blank |
| DQ008 | signal window (vehicle minus blank) below 0.2 absorbance units |
| DQ009 | wells in the layout without a reading |
| DQ010 | readings in wells the layout does not mention |

About the curve:

| Code | Meaning |
|---|---|
| DQ100 | fewer than 5 concentrations |
| DQ101 | the IC50 lies outside the tested concentrations: an extrapolation |
| DQ102 | the top of the curve is not defined by the data |
| DQ103 | the bottom of the curve is not defined by the data |
| DQ104 | fewer than 2 concentrations on the sloping part of the curve |
| DQ105 | Hill slope outside 0.5 to 3 |
| DQ106 | the 95% interval spans more than tenfold, or cannot be computed |
| DQ107 | R squared below 0.90 |
| DQ108 | activity never fell below 50%: report "IC50 > highest concentration" |

With DQ101, DQ103, DQ104 or DQ106 the IC50 is printed but marked **not
supported by the data**.

The limits are working conventions, not standards. They will become settings.

## Limits of this version

- One compound per plate.
- One plate per run; no averaging across experiments.
- The interval is asymptotic, not profile-likelihood.
- Edge effects and outliers are not checked.
- The report covers one compound on one plate.

## Your data stays with you

Nothing is sent anywhere. Keep your own plates in a `data/` folder: it is
listed in `.gitignore`, so git will not upload it.

## Licence

MIT.
