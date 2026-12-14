# Validation checklist

Current geometry smoke evidence: 30 assertions executed in JavaScript authoring isolate using the same functions and test body published here. Node, browser/DOM, export, and scientific integration not run.

- [x] Exact source file Git blob verification (12 files).
- [x] Linear/log and reversed axes, independent right-axis scale, invalid domain handling.
- [x] Image/data round trip, CSS scale conversion and cropped Matplotlib extent.
- [x] Stable hit identity, priority, hidden object and duplicate-ID handling.
- [x] Drag threshold and axes-fraction anchor calculation.
- [ ] Node execution of `node tests/geometry.test.mjs`.
- [ ] Browser integration: DPR/resize/scroll/zoom and pointer cancellation; render revision coherence.
- [ ] Real Matplotlib tight-bbox overlay parity at multiple DPIs; export physical dimensions.
- [ ] Curve hit testing / source-row snapping / large-array performance.
- [ ] No scientific solver calls on formatting; numerical regression and method validation.
- [ ] Independent review and owner release approval.

Future data I/O tests: decimal locale ambiguity, quoted multiline CSV, Unicode, blanks, acquisition order, unequal independent X/Y and explicit units. Future scientific tests: independent oracles, uncertainty and domain checks; no automatic production use of archived methods.
