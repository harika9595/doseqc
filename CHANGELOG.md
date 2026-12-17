# Changelog

## 0.0.1

First version.

- Reads a 96-well grid from a plate-reader export or a typed file (`.csv`,
  `.tsv`, `.txt`, `.xlsx`), wherever the grid sits on the sheet.
- Reads a layout of blank, vehicle, treated and cell-free wells.
- Converts absorbance to percent of the vehicle control, using cell-free
  wells as the background where the plate has them.
- Ten warnings about controls, replicates and compound interference.
- `doseqc example` writes a made-up plate to try.
