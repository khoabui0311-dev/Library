# DMA-PROTO-01 · DMA protocol primitives (experimental)

Copy [kpa_dma_protocols.py](../../../toolbox/kpa_dma_protocols.py) and install NumPy and SciPy.
KPA original code; it inlines ANA-OLS-01 (`components/workbook/ols.py`) for every straight line.

```python
from kpa_dma_protocols import value_at, hold_analysis, frequency_arrhenius
r = value_at([0, 2, 5, 9], [10, 14, 20, 28], 7, row_ids=['a', 'b', 'c', 'd'],
             method='linear_consecutive', max_step=4)          # 24, from rows c and d
```

* `value_at` — y at a chosen x. `exact_row` needs one measured row at the target;
  `linear_consecutive` interpolates only between two rows adjacent in acquisition order, both
  measured, whose x differ by at most the declared `max_step`. A missing cell, a larger step, no
  bracket (no extrapolation) or a target reached more than once — a measured row at the target
  counts — withholds the value with a reason. `exact_row` returns the one measured row and lists
  other crossings in `also_crossed`.
* `hold_analysis` — isothermal hold / time sweep. The caller chooses the signal (each column has
  its own declared unit), the hold (`start`, `duration`), the reference time, the lookup rule and,
  optionally, evaluation times, a slope interval, a temperature set point and a drift limit. Output:
  per-row M/Mref, retention %, absolute and relative change; values at the chosen times and at the
  end of the hold; an OLS slope over the chosen interval (Pa/s and % of Mref per hour); temperature
  drift; missing rows, repeated times, time reversals and gaps — rows are never reordered.
  Limits are compared as decimals in the declared unit, so start 0.1 + duration 4.1 min includes a
  row at 4.2 min. The slope gives the requested interval (`interval_s`) and the measured part
  (`covered_s`, `covers_interval`), with a warning when they differ.
* `frequency_arrhenius` — Ea from transition temperatures at several frequencies:
  ln(f/Hz) = ln(A/Hz) − Ea/(R·T), OLS on the chosen points, Ea = −R·slope, SE and Student-t 95 %
  interval, residuals. At least three distinct frequencies and unique labels. With `choices` (one
  dict per point: definition, window) the result names every choice that is not the same for all
  points; it does not refuse or change them.
* `unique_ids` — refuses a list in which a sample occurs twice; use it before counting replicates.

Limits: metrics are descriptive; no degradation model, rate law, mechanism, WLF/VFT test or
extrapolation. The Arrhenius interval omits the uncertainty of the transition temperatures and of
their definition and windows. Synthetic closed-form tests only: `tests/test_dma_protocols.py`.
