# PolyLab research intake — 2026-12-14

12 public upstream repositories pinned by commit and source/license blob identity. DISCOVERED means inspected source or README, not validated or installed. PL-WP codes refer to polymer formulation work packages; PL-WP8 is future experiment design. No private project data or audit reports included.

| ID | Area | Pinned source | License (root) | Action |
|---|---|---|---|---|
| PL01 | polymer-science | [HugoMVale/polykin: Case_1, Case_3…Case_11, Flory_Af, Stockmayer, Miller_1, Miller_2](https://github.com/HugoMVale/polykin/blob/1c23553a6e8723c73d1c6f800749087f6f71007c/src/polykin/stepgrowth/solutions.py) | [MIT](https://github.com/HugoMVale/polykin/blob/1c23553a6e8723c73d1c6f800749087f6f71007c/LICENSE) | REFERENCE |
| PL02 | solver | [mljs/matrix: SingularValueDecomposition](https://github.com/mljs/matrix/blob/da8f1f605ba315613f53de179cdb960b1bef5747/src/dc/svd.js) | [MIT](https://github.com/mljs/matrix/blob/da8f1f605ba315613f53de179cdb960b1bef5747/LICENSE) | DEPENDENCY_CANDIDATE |
| PL03 | chemistry | [bjodah/chempy: Substance, Reaction, balance_stoichiometry (module review required)](https://github.com/bjodah/chempy/blob/862f3a1193ceae9631fc27d10d7b32abb73dcffe/chempy/chemistry.py) | [BSD-style (inspect full license)](https://github.com/bjodah/chempy/blob/862f3a1193ceae9631fc27d10d7b32abb73dcffe/LICENSE) | REFERENCE |
| PL04 | data-io | [mholt/PapaParse: Papa.parse, Papa.unparse](https://github.com/mholt/PapaParse/blob/86676d17883ea5a9d21142449be1a987f22ef80e/papaparse.js) | [MIT](https://github.com/mholt/PapaParse/blob/86676d17883ea5a9d21142449be1a987f22ef80e/LICENSE) | DEPENDENCY_CANDIDATE |
| PL05 | network-topology | [keten-group/topon: graph-first topology generation; connectivity descriptors; LAMMPS export (README discovery)](https://github.com/keten-group/topon/blob/24c2a1783a9e3e64ee2c86199a16d3133689bd2a/README.md) | [MIT](https://github.com/keten-group/topon/blob/24c2a1783a9e3e64ee2c86199a16d3133689bd2a/LICENSE) | REFERENCE |
| PL06 | storage | [npm/write-file-atomic: writeFile, writeFileSync, cleanupOnExit](https://github.com/npm/write-file-atomic/blob/23e111d95367e1d987c1b4d7823791eaaf6b21df/lib/index.js) | [ISC-style](https://github.com/npm/write-file-atomic/blob/23e111d95367e1d987c1b4d7823791eaaf6b21df/LICENSE.md) | DEPENDENCY_CANDIDATE |
| PL07 | storage | [dexie/Dexie.js: IndexedDB schema, transactions and migrations (README discovery)](https://github.com/dexie/Dexie.js/blob/c293506814563ee55b5b2f5075370f271c7af87e/README.md) | [Apache-2.0](https://github.com/dexie/Dexie.js/blob/c293506814563ee55b5b2f5075370f271c7af87e/LICENSE) | DEPENDENCY_CANDIDATE |
| PL08 | chemistry | [chemistry/chemical-libraries: @chemistry/formula; formula parsing and molecular weight (README discovery)](https://github.com/chemistry/chemical-libraries/blob/2c9e490937782cafe884821001eac3e7deb4a7a6/README.md) | [MIT](https://github.com/chemistry/chemical-libraries/blob/2c9e490937782cafe884821001eac3e7deb4a7a6/LICENSE) | DEPENDENCY_CANDIDATE |
| PL09 | chemistry | [cheminfo/openchemlib-js: Molecule, structure/reaction manipulation (README discovery)](https://github.com/cheminfo/openchemlib-js/blob/bed6742a45061b610634e820e52b486b5bb2c301/README.md) | [BSD-style (inspect full license)](https://github.com/cheminfo/openchemlib-js/blob/bed6742a45061b610634e820e52b486b5bb2c301/LICENSE) | DEPENDENCY_CANDIDATE |
| PL10 | polymer-chemistry | [PEJpOhno/SMiPoly: monomer classification and polymer repeat-unit generation (README discovery)](https://github.com/PEJpOhno/SMiPoly/blob/98dc07569b5882b770af3342cc3b20b5e0b56ac9/README.md) | [BSD-3-Clause](https://github.com/PEJpOhno/SMiPoly/blob/98dc07569b5882b770af3342cc3b20b5e0b56ac9/LICENSE) | REFERENCE |
| PL11 | optimization | [experimental-design/bofire: constrained experimental design and Bayesian optimization (README discovery)](https://github.com/experimental-design/bofire/blob/a05bf6d7e549b3a953ea4022297a72d7fe1059d4/README.md) | [BSD-3-Clause](https://github.com/experimental-design/bofire/blob/a05bf6d7e549b3a953ea4022297a72d7fe1059d4/LICENSE) | REFERENCE |
| PL12 | solver | [pemason437-svg/Elemental-Blend-Solver: browser NNLS; elemental blend diagnostics (README discovery)](https://github.com/pemason437-svg/Elemental-Blend-Solver/blob/f0750db2ef6a721949ec6d681cb05dc2e7a54031/README.md) | [MIT](https://github.com/pemason437-svg/Elemental-Blend-Solver/blob/f0750db2ef6a721949ec6d681cb05dc2e7a54031/LICENSE.txt) | REFERENCE |

## Intake contracts and independent validation gates

### PL01 — HugoMVale/polykin

- Independent pre-gel molar-mass oracle; normalize conversion basis and precursor/byproduct mass; respect model domains.
- Required checks: Compare A2+B2, A2+B3, unequal stoichiometry, mixtures, boundary near gel; do not infer post-gel elastic density.
- Retrieve: `python tools/get_tool.py --id PL01`

### PL02 — mljs/matrix

- Rank/conditioning diagnostic and independent dense linear algebra check; do not replace exact constraints with approximate least squares silently.
- Required checks: Mixed-scale rows, permutation invariance, singular/near-singular systems, per-row residuals, positivity and zero denominator.
- Retrieve: `python tools/get_tool.py --id PL02`

### PL03 — bjodah/chempy

- Independent elemental/mass/charge balance; not a polymer functionality or reaction selectivity engine.
- Required checks: Verify water, methanol, ethanol, HCl equivalents; molecular formula and charge conservation; distinguish net chemistry from mechanism.
- Retrieve: `python tools/get_tool.py --id PL03`

### PL04 — mholt/PapaParse

- CSV syntax and streaming only; define own versioned chemical schema, preserve absent/zero/false and all scientific metadata.
- Required checks: Round-trip EW basis, count kind, grade linkage, functionality, multiline Unicode, commas, quotes, spreadsheet formula injection.
- Retrieve: `python tools/get_tool.py --id PL04`

### PL05 — keten-group/topon

- Research network topology, cycles and connectivity; prescribed graph is NOT a reaction-kinetic or equilibrium prediction.
- Required checks: Synthetic graph with known components/cycle rank; finite-size convergence; no claim graph prescription predicts actual gel fraction.
- Retrieve: `python tools/get_tool.py --id PL05`

### PL06 — npm/write-file-atomic

- Reference for temp-write/fsync/rename/cleanup; atomic replacement alone is not exclusive creation, distributed locking or crash durability.
- Required checks: Inject failure at each write stage; recovery; Windows/NTFS, exFAT, power-loss limits; no overwrite of a competing writer.
- Retrieve: `python tools/get_tool.py --id PL06`

### PL07 — dexie/Dexie.js

- Browser storage alternative to single localStorage JSON; offline core only, no cloud services by default.
- Required checks: 10k records, transactional migration, failed quota/write, future schema refuses, rollback, persistence across reload; never destroy original.
- Retrieve: `python tools/get_tool.py --id PL07`

### PL08 — chemistry/chemical-libraries

- Lightweight browser formula parser and molar-mass check; explicit average vs exact isotope mass.
- Required checks: Hydrates, salts, parentheses, charge, isotope handling, malformed formulas; no invented MW for commercial oligomer.
- Retrieve: `python tools/get_tool.py --id PL08`

### PL09 — cheminfo/openchemlib-js

- Offline structural identity and functional-group substructure candidate; user confirms reaction-specific sites.
- Required checks: DETA/TREN/IPDA, blocked amines, terminal/internal alkynes, overlapping diol motifs; never infer commercial grade distribution from ideal structure.
- Retrieve: `python tools/get_tool.py --id PL09`

### PL10 — PEJpOhno/SMiPoly

- Study explicit structural polymerization rules; repeat unit generation is not conversion or network statistics.
- Required checks: Reaction SMARTS review, positives/negatives, leaving group balance, ambiguous multifunctional monomers.
- Retrieve: `python tools/get_tool.py --id PL10`

### PL11 — experimental-design/bofire

- Future experiment design; separate measured response data from theoretical properties, uncertainty and feasibility.
- Required checks: Synthetic constrained mixture domain, repeat experiments, uncertainty calibration, infeasible suggestions rejected.
- Retrieve: `python tools/get_tool.py --id PL11`

### PL12 — pemason437-svg/Elemental-Blend-Solver

- Useful workflow for nonnegative inverse blending and residual diagnostics; not exact stoichiometric solver.
- Required checks: Known feasible/infeasible blends; rank deficiency; residual reporting and uncertainty; no silent approximation.
- Retrieve: `python tools/get_tool.py --id PL12`

## Additional discovery queue (not pinned or approved)

- [fast-check](https://github.com/dubzzz/fast-check): property-based and state-machine tests; deterministic seeds, shrink and replay; upstream retrieval blocked during intake.
- [HiGHS.js](https://github.com/lovasoa/highs-js): independent LP feasibility oracle; pin and verify wrapper/WASM licenses before use; upstream retrieval failed.
- [OpenMix](https://github.com/vijayvkrishnan/openmix): computational formulation architecture; pin and distinguish implemented features from plans; upstream retrieval failed.
- [RDKit.js](https://github.com/rdkit/rdkit-js): structural chemistry alternative; verify repository/path and dependency license; upstream retrieval failed.
- [Chemical Formulation Optimizer](https://github.com/otuncel/Chemical-Formulation-Optimizer): mixture optimization reference; license/commit/source not reviewed.
- [PolyConstruct](https://github.com/OMaraLab/polyconstruct): atomistic topology and coordinate generation reference; not reviewed.

## Reuse policy

Use pinned source links and independently reproduce expected values before adopting. Prefer a versioned upstream dependency for large libraries, not wholesale copying. Review transitive licenses, dependency closure and release compatibility. No benchmark or production approval is claimed.

## Byte-verified local source archive

- PL01: [PolyKin analytical solutions](../sources/polymer-reference/polykin/src/polykin/stepgrowth/solutions.py), [source record](../sources/polymer-reference/polykin/SOURCE.json), [MIT license](../sources/polymer-reference/polykin/LICENSE).
- PL06: [write-file-atomic](../sources/polymer-reference/write-file-atomic/lib/index.js), [source record](../sources/polymer-reference/write-file-atomic/SOURCE.json), [ISC license](../sources/polymer-reference/write-file-atomic/LICENSE.md).

Both source and license blob identities match upstream exactly. These are partial reference archives, not self-contained runnable packages. `python tools/get_tool.py --id PL01 --verify` verifies the original source blob locally. Dependency closure and scientific or filesystem validation remain pending.
