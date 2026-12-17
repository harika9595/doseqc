# doseqc

Quality control for MTT and other 96-well dose-response assays. It reads the
absorbance readings of a plate and a layout that says what is in each well,
converts the readings to percent of the vehicle control, and warns when the
plate cannot support the result.

**Status: pre-alpha.** This first version normalises a plate and checks its
controls and replicates. It does not fit a curve or calculate an IC50 yet.
Nothing in it has been compared against other software.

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
doseqc normalise example_plate.csv example_layout.csv --unit uM
```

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

## Warnings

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

The limits are working conventions, not standards. They will become settings.

## Limits of this version

- One compound per plate.
- One plate per run; no averaging across experiments.
- No curve fitting, IC50 or confidence interval yet.
- Edge effects and outliers are not checked.

## Your data stays with you

Nothing is sent anywhere. Keep your own plates in a `data/` folder: it is
listed in `.gitignore`, so git will not upload it.

## Licence

MIT.
