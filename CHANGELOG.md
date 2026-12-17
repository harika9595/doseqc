# Changelog

## 0.0.3

- `doseqc fit --report report.html` writes the whole analysis as one page
  that opens in a browser: the IC50, the curve, every warning, every well, a
  sentence for the methods section and what is needed to repeat the analysis.
  The picture is stored inside the file.

## 0.0.2

- `doseqc fit`: fits a four-parameter logistic curve to the treated wells and
  reports the relative and absolute IC50 with a 95% interval.
- Nine warnings about the curve (DQ100 to DQ108): IC50 outside the tested
  range, plateaus not reached, too few points on the slope, unusual Hill
  slope, wide interval, poor fit, activity never below 50%.
- `--plot` saves a picture of the wells, the curve and the IC50.
- `--fix-top` and `--fix-bottom` hold those values instead of fitting them.
- Needs numpy, scipy and matplotlib.

## 0.0.1

First version.

- Reads a 96-well grid from a plate-reader export or a typed file (`.csv`,
  `.tsv`, `.txt`, `.xlsx`), wherever the grid sits on the sheet.
- Reads a layout of blank, vehicle, treated and cell-free wells.
- Converts absorbance to percent of the vehicle control, using cell-free
  wells as the background where the plate has them.
- Ten warnings about controls, replicates and compound interference.
- `doseqc example` writes a made-up plate to try.
