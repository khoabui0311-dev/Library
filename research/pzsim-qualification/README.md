# Numerical qualification of KPA-PZSIM-01

Does the engine solve its own equations, how accurately on the meshes people use, and what can be read from it? All numbers
here are simulated. **Nothing here compares the model with a real recording**, so nothing here says that the model describes a gel.

![Benchmark](benchmark.png)

## Result

| Quantity | Status | Evidence |
|---|---|---|
| Mechanics, 1D | Qualified against closed forms | Terzaghi with 8 / 32 / 128 time steps per doubling: the error falls more than threefold each time, below 0.1 % at 128 |
| Mechanics, 2D and 3D | Checked in uniform compression only | `L/(3μ)` and `p = q/3` undrained (first order in the mesh); `L/E` and `L(1-ν²)/E` drained, to 1e-6 |
| Ions, 1D, 2D, 3D | Qualified without load | A salt profile decays at the exact rate (2 %, and closer on a finer mesh) in `z`, in `r z` and in `x y z` |
| Voltage, 1D, thin layers | Converges to the reference, slowly | `charged` and `neutral`, 40 cells: 32 to 43 % low at the end of a 0.3 s ramp, 1 to 4 % low after 60 s. 1280 cells: 0.5 to 3 % and under 1 % |
| Voltage, 2D, thin layers | Converges to the reference, slowly | 30 × 12 cells: 14 to 18 % low at the end of the ramp. 120 × 48 cells: 2 to 5 % low, within 1 % after 60 s (with 32 mechanics steps) |
| Voltage of an electrode whose capacitance follows the pressure, drained | **Not resolved** | `eutecto`, 1D, end of the ramp: 0.35 mV at 40 cells, 0.12 at 1280, reference 0.002. The engine takes the pressure of the cell centre, not of the wall |
| Voltage, 3D strip | **Exploratory** | 20 to 80 cells along the strip: 0.138, 0.129, 0.131, 0.134 mV at the end of the ramp, not in one direction. The reference has not settled either (0.187, 0.117 mV) |
| Resolved layers, 1D | Only for thin cells | See below |
| Resolved layers, 3D | **Closed** | See below |

No row says "converged": a limit is claimed only where a closed form or the independent solution gives it.

## Equations and boundary conditions

`u` displacement of the network, `p` liquid pressure, `c±` ions, `ψ` potential, `φ` liquid fraction. Lines are those of
[`pzsim.mjs`](../../components/electrochemistry/pzsim.mjs), taken unchanged from the original page (module PzSim).

| | Equation | Discretisation |
|---|---|---|
| Network | `div(C:∇u) − ∇p = 0`; `∂t(div u) = div(k∇p)`, `k = κ/η` | Q1/Q1 elements with pressure stabilisation `h²/(4 H_A)`; backward Euler, 8 steps per doubling of time, fixed in the code; one unit step of load, then superposition in 16 load steps per ramp |
| Liquid | `w = −k∇p`; `∂tφ = −div w` | `w` from the stored pressures at the end of each ion step |
| Ions | `∂t(φc) = −div N`; `N = h c w − φD(∇c + z c∇ψ + cΩ∇p/RT)` | finite volumes, Scharfetter–Gummel flux, backward Euler, Newton |
| Charge, thin layers | `c+ − c− + z_F c_F φ0/φ = 0` | |
| Charge, resolved layers | `−ε∇²ψ = F(c+ − c− + z_F c_F)` | ε is taken from the chosen `L/λ_D`, not from the stated permittivity |

| Boundary | Condition |
|---|---|
| Pressed area | total stress `q(t)`; bonded or frictionless |
| Bottom | fixed (or frictionless) |
| Drained face | `p = 0`; salt leaves with the liquid, both ions at `h` of the co-ion |
| Electrode, thin layer | `j = C dx/dt + (x + E_c)/r_p`, `C = C0(1 + k_C p)` acting on `x − U0`; half of `j` carried by each ion |
| Electrode, resolved | blocking; `ψ` of the metal at the wall |
| Voltage | the floating electrode carries no net current (or that of the voltmeter) |

## The independent reference

[`pzref.py`](pzref.py): Taylor–Hood elements (Q2/Q1) for the network, Q1 for the ions, graded meshes, its own time grid, the
equations linearised for a small load. It shares no code with the engine and was written from the equations above. Runners:
`layer.py` (1D), `disc.py` (2D), `strip.py` (3D). Values and the runs behind them: [`reference.json`](reference.json). The
next coarser run is stored there as `coarser`; it differs by less than 0.3 % in 1D and 0.5 % in 2D. The reference was checked against Terzaghi and against the
closed form of the streaming potential (`tests/test_pzsim_reference.py`).

Written by the same author as the tests of KPA-PZSIM-02. It is independent of the engine, not an independent review.

## What limits the engine

1. **Half a cell at a drained electrode.** The path of the voltage starts at the centre of the last cell, and the pressure
   falls fastest there. The missing part is the pressure of that cell: 11 % of the load at 160 cells, 3 % at 640. This is
   the slow convergence of every ramp voltage.
2. **Porosity at a drained electrode.** It should fall by `q/H_A` at once. The engine moves it with the flow sampled at the
   end of each step and gets 48 % of that at 40 cells and 17 % at 1280: *a finer mesh alone makes it worse*, finer time
   steps improve it. The fixed charge there is wrong by the same share; for the charged example this is about 0.3 mV of 50.
   So a mesh study at a fixed time step can look settled at a value up to 1 % away.
3. **Eight mechanics steps per doubling.** They leave 4 % on the hold voltage of the charged disc. No setting of the page
   changes them, so its "finer mesh and time step" check does not see this. `mechanicsResponse` of KPA-PZSIM-02 does.
4. **Salt and liquid** are kept to the single precision of the stored fields (below 2e-7) and charge to rounding.

## Resolved double layers

The page's model for them has no capacitance, leak, reaction or pressure-dependent term: electrodes are blocking. The Debye
length is widened to `L/ratio`, 20 by default.

| 1 mm charged gel, 1D | λ_D | layer capacitance implied | end of the ramp | after 60 s |
|---|---|---|---|---|
| thin layers, 10 µF/cm² | – | 10 | 54.0 mV | 50.3 mV |
| ratio 20 | 50 µm | 2.6e7 µF/cm² | 0.058 mV | 18.5 mV |
| ratio 200 | 5 µm | 2.6e6 | 5.8 mV | 50.5 mV |
| ratio 10 000 | 0.1 µm | 5.3e4 | 60.0 mV | 50.7 mV |

A widened layer is a different electrode: it stores the charge that would have made the voltage.

**In 3D this stays closed.** For the strip example:

- the true Debye length is 0.16 nm, smaller than an ion of the stated molar volume (0.78 nm): point ions in a continuous
  layer do not describe it;
- a mesh that follows such layers needs about 262 × 63 × 60 cells and 1.3 TB for one factorisation. A ratio of 10 000,
  the first one near the thin-layer limit, still needs 25 GB;
- a ratio that fits in memory gives the voltage loss of the table above;
- there is no established condition for leak or reaction at the resolved wall, nor for the charge of the free gel surface
  next to a pad.

What would open it: an electrode model for the resolved wall (Stern layer and reaction), agreed by its owner; a mesh graded
towards the pads with an iterative solver; a 2D strip benchmark first.

## Parity with the original page

| Original | Here |
|---|---|
| `FIELDS`, `flowAt`, `values`, plan and section views, kymograph, scale of one map or of the run | `section`, `kymograph`, `fieldValues`, `runRange`: values of the solver's cells, no smoothing |
| `SPLIT`, `renderSplit` | `mechanismsOf`, `without`, `splitResult`. The original calls the leftover "the rest"; here it is separated into interaction and what remains without all of them |
| `compareMeasured` | `compareOriginal`, same numbers; `score` for a stated window, weights and alignment |
| – | `pathTerms`, `meanTerms`: exact split of the potential along a path |
| – | `conservation`, `mechanicsResponse`, `refinement`, `cost`, `drainageLayer`, `resolvedLayers3D` |

The tests run the original's own lines on the same data and compare.

**A leave-one-out difference is not a share.** "Convection off" also changes the model: the network still compacts, so
liquid leaves and the ions stay. The path split has no such problem, but in 2D and 3D its terms depend on the path.

## For the reviewer

1. Is the split of `pathTerms` the right definition of streaming, junction and barodiffusion parts? (It is an identity of
   the solver's flux; the choice is what to call each term.)
2. Is it right that half of the electrode current is carried by each ion? The reference copies this from the engine, so the
   comparison cannot test it.
3. Should limits 1 and 2 be corrected in the engine? That changes the numbers of the original page, so it was not done.
4. Is one real recording with known geometry, stiffness and permeability available? Without it absolute 2D and 3D voltages
   stay exploratory.

## Run it again

```
python layer.py;  python disc.py charged 2 32;  python strip.py 1 4
node engine_runs.mjs charged 2d 32 15x6 30x12 60x24     # one JSON line per run
node engine_checks.mjs pnp;  node engine_checks.mjs wall
python collect.py <folder of the .jsonl files>;  python plots.py
```
