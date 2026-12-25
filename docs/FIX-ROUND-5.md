# Fix round 5 · closure of the open numerical points (December 2026)

Base: `main` with the reviewed heads of #67 (`0772bac`), #62 (`6b7188a`) and #68 (`287bad3`) merged unchanged. The runner
#66 (`7ab4bea`) merges without conflict but is not included. LCE (#65) stays separate. All data are synthetic; nothing
here is a validation on measured data. **Independent review of this round is pending.** #68 was accepted
independently at `287bad3` ([review](https://github.com/khoabui0311-dev/Library/pull/68#issuecomment-8063622587)), except for j0 from a curve
with a current plateau; section C is about that exception.

You keep every choice: method, model, free or fixed parameters, window, unit and interpretation. Where a number cannot be
defended, the tool returns none and gives the reason.

## A · DMA protocols (`dma-protocols-2`)

| Point | Before | After |
|---|---|---|
| N1 repeated crossings | a measured row at the target hid other crossings | `linear_consecutive` withholds; `exact_row` returns the row and lists `also_crossed` |
| N2 decimal limits | start 0.1 + duration 4.1 min lost the row at 4.2 min | limits compared as decimals in the declared unit |
| N3 slope range | requested interval reported as if measured | `covered_s`, `covers_interval`, `rows_without_value` and a warning |
| N4 repeated IDs | one sample could count twice | `unique_ids` refuses; Arrhenius labels must be unique |
| N5 tracked `.pyc` | in the repository | removed, `.gitignore` added |
| N6 window per frequency | not stated | `choices=` names definitions or windows that differ; the fit is not refused |

N4 and N6 also need a change in the VitriFit page (see F).

## B · Tensile, TTS, relaxation

- FIXED · `tangent_modulus` lost an end row by binary rounding in 70 of 190 windows on a decimal grid; now 0 of 190 against exact
  fractions. The declared drop, amplitude, closure and peak-strain tolerances had the same fault at their exact limit.
  Engine string `kpa-tensile-mech-2`.
- NO ERROR FOUND · TTS against a closed-form Maxwell material and the relaxation spectrum with two modes, a plateau and other
  units. Both have new known-answer tests.
- UNCHANGED · Dual KWW is exploratory. No identifiability criterion was added.

## C · Transport-limited j0 (`polarizationFit`, `lim: true`)

Reproduced with curves computed in the test from the Nernst equation with limiting currents, not with the module: an instantaneous
interface at 10 Ω got j0 more than 99 % too low, without a warning.

- The fast interface is now fitted with its own R, equilibrium shift and limiting currents (anodic and cathodic apart for
  three electrodes). j0 is reported only when the kinetic fit beats it by the two margins already in use. No threshold,
  model or reference value was added.
- Otherwise j0 is NaN. `j0Fit` and the other values stay, listed in `unconstrained`, as exploratory numbers.
- 270 null draws, equal and unequal limits, both cell types: 0 kept a j0.
- Another 63 curves with R from 1 to 1000 Ω: 32 got a j0 before, 0 now, and R is within 0.6 %.
- 56 kinetic controls kept theirs, most within 25 %. Close to the plateau single values were off by up to 3.0 times (three electrodes) and
  2.4 times (symmetric cell).
- NOT RESOLVED · A reported j0 means only that the data differ from an instantaneous interface *under this limiting-current law*. Whether
  the law fits your cell needs an experiment, for example a rotation or flow series.

## D · Electrochemistry guards

| Tool | After |
|---|---|
| CV-01 | `peakDefinition`: `curve`, `baseline` or `auto`. If `auto` reads peaks in two ways, the result carries a critical warning and `qualified: false`. D is called a lower bound when it is one. Possible causes of a falling k⁰ are listed without ranking. |
| GCD-01 | IR drop below half a voltage step: ESR NaN with an upper limit `ESRmax` (was 0). `Qlo` and `Qhi` bound the charge of a switch between samples. r² is NaN when the current pauses. |
| ECHEM-BASIC-01 | `reversibleVoltage`: 0 to 100 °C and known E_tn only. `cell` refuses currents of both signs. |
| PIEZO-01 | Load changes shorter than 5 averaging windows are noted. Averaged and unaveraged peak are both given, with their basis. |
| MEMBRANE-01 | Area- and length-scaled resistance headers are refused in either order. `fitResidual` is returned, and flagged only above the `maxResidual` you give. |

## E · Plotting copies

The series fits of SCIPLOT-STUDIO-01 now carry `fit_warning` "nearly rank-deficient" at the limit of the other copies (condition
number 1/√ε). Without the warning, coefficients and SE match exact rational least squares to 1e-5.

## F · Re-pinning

[REPIN-2.1.json](REPIN-2.1.json) lists old and new blob, API changes and test results for every file the two apps copy. No app
branch was changed.

- VitriFit: raise your own `PROTOCOL_VERSION` and `MECHANICS_VERSION`, because results can change; call `unique_ids` in the batch report and preview; pass the
  per-frequency windows as `choices`; show `covered_s`.
- Electrochemistry: show ESR NaN with `ESRmax`, the GCD and piezo `notes`, `transportLimit`, `qualified` and `fitResidual`. The app's own
  lower-bound text for D may now appear twice.

## G · Decisions for the owner

1. CV: which peak definition is the default. Until then `auto` stays, and mixed readings are not qualified.
2. MEMBRANE: from which residual a circuit fit is rejected.
3. PIEZO: which transport law and which independent measurement qualify j0; averaged or unaveraged peak as the convention.
4. VitriFit: identifiability of the dual KWW fit.

## Checks

`tests/round5.test.mjs`, `tests/test_round5_mutants.py`, and the test files of DMA, tensile, relaxation and studio. Components and
toolbox copies both run. Each old behaviour, put back, fails its test.
On the old heads (#67 for DMA and tensile, #68 for the rest) the new regressions fail. Local run: 1138 Python tests pass, 1 needs a browser
at `/usr/bin/chromium` (CI has it); all 23 Node files pass. Both apps were tested in scratch copies; results are in the manifest.
