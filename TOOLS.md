# Tools you can take — start here

**Purpose of this repository:** a toolbox. When you build another app, take a tool from here and drop it into
your code base instead of developing and testing it again. `TOOLS.json` is the machine-readable index;
this page is the short version.

## Take a tool (one command)

```bash
python tools/vendor.py --list                                # what is available
python tools/vendor.py --show ANA-OLS-01                     # API, limits, example
python tools/vendor.py ANA-OLS-01 WB-IMPORT-01 --into <your-repo>/src   # -> <your-repo>/src/kpa_lib/
```

- Copies the tool plus the Library modules it needs into one package (`kpa_lib` by default, change with `--package`),
  with imports rewritten so it works without any path setup.
- `kpa_lib/VENDORED.json` records the Library commit, each file's git blob, third-party requirements
  and each tool's limits; `kpa_lib/provenance/` holds the source/licence records. Commit both with your app.
- Install the listed third-party packages in your app (versions CI uses: `requirements-test.txt`).
- To update: re-run with `--upgrade`. Do not edit vendored files in place; fix upstream here and re-vendor.

## Available tools

| ID | Status | Use it for | Entry point | Needs |
|---|---|---|---|---|
| WB-IMPORT-01 | usable | Numeric CSV/XLSX columns with explicit decimal and units, stable row IDs, source hash | `table_import.csv_snapshot`, `xlsx_snapshot` | numpy, openpyxl (XLSX) |
| ANA-OLS-01 | usable | Straight-line least squares: slope, intercept, SEs, R², residuals, warnings | `ols.fit_xy(x, y)` | numpy, scipy |
| ANA-PEAK-AREA-01 | usable | Baseline-corrected peak position/height/FWHM and signed area on one window | `peak_measure.measure_window(...)` | numpy |
| KPA-NUMERIC-01 | usable | Number parsing, integration, conductivity, Arrhenius, Dunn, RC impedance, energy | `core.*` | numpy |

**usable** = vendoring works, the example in `TOOLS.json` runs in CI in a clean directory, and the tool's tests pass.
It does **not** mean independently validated for every scientific use: read `limits` and `validation` for each tool.

## Adding or promoting a tool

1. Pure function(s) on plain Python/NumPy data in their own module; no UI, graph or workbook binding needed to call them.
2. Imports of other Library modules only by bare module name (the vendor tool rewrites them); module names unique.
3. A `TOOLS.json` entry with a runnable `example` that asserts known answers and prints `ok ...`; a row in the table above.
4. Tests pass in CI (`tools/run_tests.sh`). Then status `usable`. One PR per tool; the owner merges.
