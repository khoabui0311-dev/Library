# Qualification (CP8, CP9)

## What was run

Linux, Python 3.13.18, NumPy 2.5.5, SciPy 1.18.1.

| Check | Result |
|---|---|
| LCE tests, `python -m pytest tests` in `experimental/lce` | 363 passed, 0 failed, 0 skipped (also with Python 3.11) |
| The 101 tests added for scale factors in headers, on `14a3d6f` | 38 fail there; the other 63 are controls that pass on both |
| The 53 tests added for factors in words, and 3 extended tests, on `3d3c5da` | 32 fail there; the other 24 are 20 names and 4 forms that already asked |
| 1,184 headers with a factor in words | `3d3c5da` accepted 630 as the plain unit; now 1 (`per 10 Force (N)`) |
| 27,720 headers with a factor (77 spellings, 40 positions, 8 quantities) | `14a3d6f` accepted 22,945 as the plain unit; now 340: glued to a word, a leading `E3`, or a lone `x`; see [SPECIFICATION](SPECIFICATION.md) |
| The first 98 tests of `tests/test_review.py` on the reviewed head `a06b047` | All 98 fail there; some only because the option or record field did not exist |
| The reviewer's script on the new code | Every reported case is now right, refused or reported; see [REVIEW-6487482187](REVIEW-6487482187.md) |
| Deliberate errors in the new code: 24 single changes | All 24 made a test fail (two only after tests were added for them) |
| Library toolbox generator, `build_toolbox.py --check` | Up to date |
| Library tests for the toolbox and the reused tools (4 files) | 104 passed |
| Full Library suite, `tools/run_tests.sh`, with the first scale-factor change (`3d3c5da`) | 984 passed, 1 failed: a browser test that needs `/usr/bin/chromium`, which this machine lacks. It fails on `14a3d6f` too |
| `reference/compare_host.py` against VitriFit `4338d906` | Same proposal (with the host's row rules), contraction, drift and constant-load work on 3 synthetic cycles |
| Command line: demo, propose, confirm, analyze, check, show, compare, render, benchmark | Ran on synthetic data |

The scale-factor change did not repeat the 24 deliberate errors, the VitriFit comparison or the benchmark.
From the first version, not repeated: 15 deliberate errors, and the path integral against #64 `signed_work` on 200 random paths.

**Not run:** Windows, the VitriFit suite, any real instrument file. The Library CI does not run the LCE tests.

`reference/analytic_reference.py` derives the expected values by hand from closed forms, uses only the standard library, and is checked not to import the toolkit.
The same agent wrote the toolkit and the reference, so this is a separate calculation but not an independent review.
The reviewer recalculated groups 1 to 13 of the first version. Groups 14 to 18 are new and nobody else has checked them.

## Negative cases covered

| Case | Behaviour |
|---|---|
| Hot and cold denominator swapped | 25 % and 33.3 % are separate named values |
| Wrong unit; header and config disagree, also for g, °F, psi | Refused |
| Header without a clear unit, or with a possible scale factor | Needs a written statement; no factor is applied |
| Pulses in a faster file; two clocks; one signal recorded too slowly | Integrated on the recorded times; the slow case is not counted |
| Late specimen; row changed by hand | Largest change and dwell recovery reported; row marked `manual` |
| Partial first or last cycle; missed threshold | Keeps its number, excluded with the reason |
| Same recording twice; other definition, area or row rule | Comparison refused |
| No geometry, mixed geometry, other configuration | Force or work kept, stress or density unavailable |
| Repeated temperature or time, time reversal | Kept and reported; energy with decreasing time unavailable |
| Gap, empty cell, masked row | No value across it; energy reports its coverage |
| Ambiguous cycle or level, unconfirmed proposal | Refused, or unavailable with the reason |
| NaN, infinity, text, `1e999` | Import refused with the row |
| Partial loop | No area or hysteresis |
| Unequal conditions or an unknown condition | Listed as unmatched, left out of the mean |
| Unknown power, AC RMS, declared load, flagged test | No efficiency |

## Benchmark

`python -m kpa_lce benchmark`, one run per size on a 4-core cloud machine. Synthetic, 100 rows per cycle, 4 columns, thermal analysis with repeatability.
The first size includes loading SciPy.

| Rows | Cycles | Total time | Analyze | Raw file | All outputs | `result.json` | `context.txt` | Summary / raw |
|---|---|---|---|---|---|---|---|---|
| 1,001 | 10 | 0.61 s | 0.57 s | 41 kB | 217 kB | 104 kB | 1.5 kB | 3.6 % |
| 10,001 | 100 | 0.30 s | 0.13 s | 421 kB | 2,056 kB | 945 kB | 4.0 kB | 1.0 % |
| 100,001 | 1,000 | 3.14 s | 1.53 s | 4,312 kB | 20,718 kB | 9,399 kB | 30 kB | 0.7 % |

The energy of 100,001 voltage and current rows from a second file took 0.13 s.

The summary leaves the traces out; it cannot replace them. Its size against the raw file suggests how much shorter a language-model prompt could be. It is an estimate and
does not promise any saving in quota. `result.json` is larger than the raw file for data with many short cycles.

## Real files to test

Keep them out of this public repository. For each, compare with a value you calculated by hand or trust.

1. One DMA thermal ramp export with a few cycles, as exported, including decimal commas if your instrument writes them.
2. A run of about 20 cycles with one that you would exclude.
3. A hold series with unequal hold times and the recorded hold temperatures.
4. One blocked-force test with preload, unloaded rows for the zero, width, thickness, and the state in which they were measured.
5. One constant-load test with a measured force, and one with a dead weight only.
6. One Joule test with voltage, current, temperature and length, ideally from two instruments with a shared trigger. Say for each signal whether the
   instrument samples it or logs its changes.
7. Two or three specimens of the same film, and one failed or jammed test.
8. The whole [Windows start](../README.md) on your own computer, with Excel opening the CSV files.

## Known limits

- One track per analysis; 16 MiB and 1,000,000 cells per file; numeric columns only.
- Trapezoid integration follows your sampling. Coarse rows around a sharp step add error that is not estimated.
- Uncertainty is propagated only for blocking stress, from the values you declare.
- No steepest-slope transition temperature, smoothing, lifetime model or significance test.
- Machine compliance, thermal expansion of the grips, buoyancy and slack are not corrected.
