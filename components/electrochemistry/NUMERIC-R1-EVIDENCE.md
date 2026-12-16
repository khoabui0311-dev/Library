# Phase 2 NUMERIC-R1 — development evidence (Issue #14)

**Status: correction candidate, pending independent review.** Owner authorized
manual implementation of Issue #14 after the reviewer filed the six findings.
This is not an independent verdict, release approval, or Phase 2 closure.

- Baseline commit: `35ff213f7d7b2909668317ab40aca596c0c3831c`
- Baseline tree: `301f9bd042e767bcd48f6a574c7cf86939998c03`
- Baseline core blob: `76cef8994ccde2a466790bb08d866843e661e162`
- Candidate core blob: `c7e6e1f9aa4039b03f14be57efc513ebdc80735b`
- Candidate regression test blob: `9ce5fc46d1d5123832b5330883109f3c9dfcdae0`
- Claim: https://github.com/khoabui0311-dev/Library/issues/14#issuecomment-7772239565
- Branch: `work/lib-phase2-numeric-r1`; only core.py, new regression tests
  and this evidence file may change.

## Reproduced defects and results

The prior review's original script (published verbatim in Issue #14, SHA-256
`ceb3e418df66813253a4a7b7abb1efdd9488eed0e38e25e6a7d25f0c74b5380f`)
was run on the baseline and then reused byte-for-byte on the candidate.

| Finding / original severity | Reproduction (core API) | Expected | Baseline actual | Candidate actual |
|---|---|---|---|---|
| P2-N01 MEDIUM | conductivity(True, geometry='through', thickness_um=100, area_cm2=1) | reject Boolean | 0.01 S/cm | ValidationError |
| P2-N02 MEDIUM | rc_impedance([1,2],5,True,.0001) | reject Boolean | [5.99999961-0.00062832j, 5.99999842-0.00125664j] ohm | ValidationError |
| P2-N03 MEDIUM | conductivity(1e308, geometry='through', thickness_um=1, area_cm2=1e308) | explicit range error (positive ~1e-620 S/cm) | 0.0 S/cm | ValidationError |
| P2-N04 HIGH | propagate_sum([[1e308,0],[0,1e308]]) | sqrt(2)*1e154 | inf | 1.414213562373095e154 (within 1e-12 relative) |
| P2-N05 HIGH | integrate([0,1],[1e308,1e308]) | 1e308, full coverage | Integral(inf,1,0) | Integral(1e308,1,0) |
| P2-N06 HIGH | integrate([-1e308,1e308],[0,0]) | zero/full coverage or explicit range rejection | Integral(nan,nan,0) | ValidationError: coordinate span outside range |

## Correction and boundary

- Reject Python and NumPy Boolean scalar parameters in shared positive guard,
  and in the RC series resistance/frequency checks. Hydrogen inherits the
  positive guard; normal hydrogen and power controls are retained.
- Conductivity still uses the explicit through-plane thickness/(R*A) and
  in-plane gap/(R*width*thickness) geometries in S/cm. The 1e-4 um-to-cm
  conversion participates in a binary exponent/mantissa ratio rather than
  potentially overflowing products. Reject zero/nonfinite output.
- Signed trapezoids retain acquisition order, strict increasing-coordinate
  requirement, missing-interval exclusion, coverage and omitted count.
  Form the average before the area; use accurate summation. A rare
  overflow/subnormal fallback sums exact binary-rational areas using the
  existing float interval widths; reject nonrepresentable total or span rather
  than reporting NaN/inf or a false zero. Coverage that rounds to zero is
  rejected. No interpolation across missing intervals.
- Covariance retains existing symmetry/PSD tolerance and nonnegative clamp.
  Sum accurately; if variance summation overflows, preserve cancellation using
  exact binary-rational sum and, where needed, scale before taking square root.
- RC retains Rs + R/(1+j*2*pi*f*R*C) with capacitive negative imaginary sign.
  Nonfinite or subnormal dimensionless intermediate products and nonfinite or
  zero/nonnegative imaginary outputs are explicitly unsupported and rejected.
  This guard is conservative: some extreme inputs with a representable final
  value can be rejected, rather than silently returning a misleading result.
- No new third-party dependencies (fractions is Python stdlib), method,
  signature, unit conversion convention, data schema, UI, registry,
  manifest or roadmap changes. Floating-point rounding can differ from
  baseline on valid data; bitwise equality is not claimed. Rare exact
  fallbacks are slower for very long extreme arrays; no throughput benchmark
  is claimed. This is not exhaustive extreme-range validation of unrelated
  methods (Dunn, Arrhenius, power or hydrogen formula arithmetic).

## Reproducible tests

Environment: Linux 6.18.64 x86_64/glibc 2.41, Python 3.12.16,
NumPy 2.3.5, SciPy 1.17.0, Matplotlib 3.10.8 Agg, openpyxl 3.1.5,
Pillow 13.0.0, Node v24.24.0, git 2.56.1. Exact baseline source subset
reconstructed and verified against GitHub blob IDs as in Issue #14; a
native whole-tree checkout was blocked by TLS certificate validation.
No TLS bypass or alteration of existing test files.

Run at the repo root:
```bash
export MPLBACKEND=Agg
export PYTHONPATH=components/electrochemistry:components/graph-interaction:components/plotting:components/workbook:tools:examples
python -m unittest -v tests/test_phase2_numeric_r1.py
# Save the two scripts from Issue #14 body and first follow-up comment verbatim:
python reviewer_phase2.py
python reviewer_phase2_qualification.py
python -m unittest -v tests/test_render_bridge.py
node --test tests/geometry.test.mjs tests/curve-picking.test.mjs tests/test_viewport.mjs tests/range-tool.test.mjs tests/test_render_scheduler.mjs
python -m compileall -q components/electrochemistry/core.py tests/test_phase2_numeric_r1.py
```

Actual candidate results (development reruns, not independent review):

- Original 19 reviewer probes: baseline 13 pass/6 fail; candidate 19/19 pass.
- New permanent regression suite: 21/21 test methods pass, with extra
  subtests. Includes independently derived decimal conductivity, normal
  geometry and RC known answers, signed area, partial coverage, subnormal
  midpoint, large cancellation, covariance PSD/uncertainty, Boolean/invalid
  input and shared power/hydrogen controls.
- Existing Matplotlib renderer unittest: 7/7 pass.
- Original qualification probes: 9/9 pass (HTTP + synthetic Git resolver).
- Existing Node tests: 20/20 pass as reported by Node.
- Python compileall: exit 0.
- Existing peak_area.py (exact baseline blob
  `b4d10333703b040fb8fc1d1b6d1a4629d5601fc5`) imported the candidate core.
  Two asserted triangle controls below passed (area 2 in increasing
  coordinates, acquisition area +2/-2, FWHM 1, coverage 1 and unchanged IDs):
```python
from peak_area import measure_window
for x,y,ids,sign in (([0,1,2],[0,2,0],['a','b','c'],1),
                     ([2,1,0],[0,2,0],['c','b','a'],-1)):
    r=measure_window(x,y,ids,baseline={'kind':'zero'},
                     polarity='positive',mode='peak')
    assert r['area']['signed_increasing_x']==2
    assert r['area']['signed_acquisition']==2*sign
    assert r['area']['coverage']==1 and r['peak']['fwhm']==1
    assert r['peak']['row_ids']==['b']
    assert [q['source_row_id'] for q in r['rows']]==ids
```

**Blocked evidence:** The unchanged focused pytest command below was
attempted; exit 1, `No module named pytest`. Previous scratch-only install
attempt also failed. No native browser available, no full checkout, no
full-suite or browser qualification claimed. Existing Python assertions
were not weakened, substituted with a fake pytest, or marked as passing.

```bash
python -m pytest -q tests/test_electrochemistry_core.py tests/test_overlay.py tests/test_render_bridge.py tests/test_renderer_bridge.py tests/test_transactions.py tests/test_zoom_transaction.py tests/test_format_transfer.py tests/test_template_registry.py tests/test_import_fit.py tests/test_workbook_bridge.py tests/test_analysis_selection.py tests/test_demo_api.py
```

Independent reviewer: verify exact published commit/tree and 3 changed files,
replay the six findings and additional cases, run the focused existing suite
in a compatible exact checkout, and assess numerical/compatibility impact.
Other Phase 2 component, dependency, license and integration gates remain
open. No self-review, merge, issue closure, production state transition or
release authorized.
