# Plotting tools

- **KPA-OVERLAY-01**: [overlay.py](overlay.py), independent ordered XY overlay with SVG text retained and explicit axis labels. Returns output Path, Figure, Axes; preserves input order and NaN gaps. NumPy + Matplotlib. Two local tests passed; other export formats and GUI not validated.
- **SciPlotStudio**: [original sciplot.py](../../sources/phong-sciplot/original/sciplot/sciplot.py), MIT, by Lê Hoài Phong. Already a standalone Python library. Use its explicit public functions (scatter, line, spectra, cv, nyquist, panel, save). Consult source groups SP18, SP27–29, SP33–36 and the original README. No automatic conversion, aggregation or clipping should be trusted without method-specific review; CV must preserve acquisition order, and Nyquist sign/limits require explicit checks. This turn did not execute the full SciPlot Python module.
- **TH-REF-V3 Charts**: [Charts.mjs](../../sources/thuan-electrochemistry/modules/Charts.mjs), SVG graph renderer; Node tick test passed, DOM rendering pending. Reference only, production HOLD.
- **Graph interaction**: [geometry and curve picking](../graph-interaction/README.md).
- **Publication**: [physical dimensions, mosaic, style/export](../publication/TOOLKIT.md).

Run `python -m pytest -q tests/test_overlay.py`. Use `python tools/get_tool.py --id SP28 --verify` to locate source, and `python tools/get_tool.py --id PLOT-TH-01 --bundle tmp/charts` to extract the Thuan chart reference. Do not copy entire browser apps into consumer code.
