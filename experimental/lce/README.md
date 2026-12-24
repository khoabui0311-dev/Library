# KPA LCE Analysis Studio core (experimental)

Offline analysis of thermal, blocked and electrothermal actuation of LCEs and LCE–vitrimer IPNs. It runs on your
computer, uses no network and changes no source file.

**Experimental:** the tests pass on synthetic data. An independent review of the first version required changes; the corrected version has not been
reviewed again. It has not been run on real instrument files or on Windows. Check results before you publish them.

You choose the reference length, sign, cycles, windows, method and gap limits. The tool calculates, says what it could not
calculate and why, and records every choice.

- [Definitions, units and data contract](docs/SPECIFICATION.md)
- [What is reused from the Library and VitriFit](docs/REUSE-MATRIX.md)
- [Qualification: tests, cross-checks, benchmark, files you should test](docs/QUALIFICATION.md)
- [What the review found and what changed](docs/REVIEW-6487482187.md)
- [Plan for VitriFit integration](docs/HOST-INTEGRATION.md)
- [Checkpoints and how to resume](CHECKPOINT.md)

## First run on Windows

1. Install Python 3.13 from python.org.
2. Download this branch of the Library and keep its folder structure. The tool reads `toolbox\` two folders up.
3. Open the folder `experimental\lce` in File Explorer, type `powershell` in the address bar and press Enter.
4. Type these lines one at a time:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install numpy scipy openpyxl matplotlib
.venv\Scripts\python -m kpa_lce demo C:\LCE\demo --run
```

The install step needs the internet once. After that everything is offline. `openpyxl` is only for Excel files and
`matplotlib` only for previews.

`C:\LCE\demo\results\cycles20` now holds an example with 20 cycles in which cycles 1 and 11 are excluded and the other
numbers are kept. Open `cycles.csv` in Excel. All demo numbers are invented.

## Your own file

1. Copy the closest demo config, for example `cycles20.config.json`, next to your data and edit it in Notepad:
   file name, delimiter, decimal sign, exact column headers, units, specimen, geometry. Set `"synthetic": false`.
   If a header names no unit, add `"unit_basis": "how you know the unit"` to that column. Do the same if it holds a factor, such as `Force (10^-3 N)`:
   set `unit` to what the numbers in the file are in (here `mN`, or `N` if the numbers already are in N). The factor is never applied for you.
2. Look at the file: `.venv\Scripts\python -m kpa_lce inspect C:\LCE\run1\data.csv`
3. Ask for a cycle proposal, with your thresholds in °C and the two row rules (see below):

```powershell
.venv\Scripts\python -m kpa_lce propose C:\LCE\run1\run1.config.json --cold 32 --hot 110 --hot-row peak --cold-end-row first-return --out C:\LCE\run1\run1.cycles.json
```

4. Compare the proposed rows with your curve. Edit the file if a row is wrong. Then confirm, with reasons for exclusions:

```powershell
.venv\Scripts\python -m kpa_lce confirm C:\LCE\run1\run1.cycles.json --by "KB" --exclude "1=conditioning" --exclude "11=grip slipped"
```

5. Analyze, and later check that the result still belongs to the data:

```powershell
.venv\Scripts\python -m kpa_lce analyze C:\LCE\run1\run1.config.json --out C:\LCE\run1\result
.venv\Scripts\python -m kpa_lce check C:\LCE\run1\result --data C:\LCE\run1 --config C:\LCE\run1\run1.config.json
.venv\Scripts\python -m kpa_lce render C:\LCE\run1\result
```

`--hot-row` and `--cold-end-row` are required, because the specimen can follow the temperature late:

| Choice | Row |
|---|---|
| `--hot-row peak` | Last row at the peak temperature |
| `--hot-row hold-end` | Last row above `--hot`, for a test with a hot hold. Without a hold it lies below the peak |
| `--hot-row shortest --hot-window-c 100 125` | Smallest length while the temperature is in this window. `longest` for the largest; `--hot-window-s` for a time window |
| `--cold-end-row first-return` | First row back at `--cold` |
| `--cold-end-row dwell-end` | Last cold row before the next cycle |

Whatever you choose, the result also gives the largest length change and the recovery at the end of the cold dwell, and warns when they differ.
An incomplete cycle keeps its number and is proposed as excluded. `--include "20=heating leg is complete"` in the confirm step brings it back.

## What a result folder contains

| File | Content |
|---|---|
| `cycles.csv` | One line per cycle, excluded cycles included, original numbers |
| `summary.csv` | Every quantity with unit, evidence state, definition and, if missing, the reason |
| `series\*.csv`, `figures.json` | Figure-ready data with row IDs, and what each figure may connect |
| `context.txt` | Short summary for a reader or a language model |
| `result.json` | The full record: file hashes, columns, units, settings, cycle selection, limits |
| `files.json` | Hashes of the files above, used by `check` |

`check` answers `current`, `stale`, `source_missing` or `damaged`.

To compare specimens, analyze each one, then write a file like the demo's `compare.json` and run
`python -m kpa_lce compare compare.json --out comparison.json`. The count n is the number of specimens, never of cycles.
The comparison stops if the values have different definitions, areas or row rules, or if two specimens use one recording. `check` also accepts a comparison file.

Python use without files: [examples/python_api.py](examples/python_api.py).
