# Formulation agent toolkit — reference recipes

Status: PROPOSED reference-only workflow recipes; not installable packages, not production-approved, not new scientific methods. Scope: existing pinned PL01–PL12 sources and existing Library components only. No private product data, no additional upstream intake. Use the consumer's independently authorized roadmap, existing engine and storage, and its own exact candidate. These recipes do not authorize any consumer repository write, dependency installation, release, or migration. The existing resolver recipes/INDEX.json is unchanged: use get_tool.py for PL sources and get_component.py for Library components.

## Common entry gate

1. Read consumer repository governance, current issues, exact candidate commit/tree/lockfile, prior independent audit and release restrictions. Do not start from default main if the approved candidate is elsewhere; do not overwrite existing work or implement a feature that already exists.
2. Pin the Library commit and source IDs. Read MANIFEST.json, research/POLYLAB-CATALOG.md, licenses/README.md. ARCHIVED/DISCOVERED/TESTED is not production approval. Verify local archived source blobs where available and review transitive dependencies/licenses; prefer a separately approved compatible versioned dependency rather than copying whole source files.
3. Preserve existing local-first runtime, scientific method semantics, units, identities and immutable snapshots. Do not introduce Python runtime into a TypeScript consumer solely for reuse. Python references can serve offline independent test oracles. No external API or cloud storage by default.
4. Use synthetic fixtures only. Record exact candidate, source IDs, changed paths, command/environment, expected/actual, limits, and independent verdict. No automatic release or self-merge.

## Recipe: formulation-development

Purpose: bounded implementation of authorized defects and enhancements without replacing existing formulation engine.

- PL02 (ml-matrix): solver rank/conditioning and independent residual diagnostics; not permission to change constraints or accept approximate infeasible solutions.
- PL12: nonnegative blend feasibility reference only.
- PL03: elemental/mass balance reference, not reaction functionality inference.
- PL08/PL09: formula/structure and reaction-specific site checks, no automatic inference of commercial-grade MW/EW.
- PL04: CSV syntax and round-trip contract; use existing parser if adequate.
- WB-SNAPSHOT-01 and WB-IMPORT-01: design references for stable IDs, explicit units, raw-byte identity and row preservation; Python numerical workbook components are not direct substitutes for chemical-schema storage or parsing.
- Reuse existing product solver, reaction registry, UI, storage and tests. No wholesale rewrite or dependency migration absent explicit evidence and authorization.
- Acceptance: constraints on multiple mass bases, zero and near-zero quantities, locked amounts, feasible/infeasible and rank-deficient systems, permutation/rescaling, purity/EW basis, independent per-equation residuals, unchanged historical record values. Execute product typecheck/unit/build/E2E as available.

## Recipe: formulation-scientific-review

Purpose: independent evidence and known-answer oracles; reviewer does not fix candidate under review.

- PL01 PolyKin archived analytical solutions: compare pre-gel molar masses only when conversion basis, stoichiometry, model domains and byproduct masses agree. Do not infer elastic density or validate post-gel predictions by extrapolation.
- PL02/PL12: independent residual, feasibility and mixed-scale conditioning probes; no silent least-squares fallback.
- PL03: independent molecular/elemental/mass/charge balance checks.
- PL08/PL09: verify molecular formula, average versus exact isotope mass, and reaction-specific primary/secondary amine functionality (e.g. TREN has 3 primary amine sites and 6 initial N–H hydrogens; reaction equivalents depend on mechanism).
- PL05/PL10: topology/structural references, not kinetic or equilibrium predictors.
- Synthetic known answers: ideal A2+B3 stoichiometric equal-reactivity/no-cycle gel threshold pA=pB=1/sqrt(2); off-stoichiometric pA and pB must be reported separately and constrained to [0,1]; no gel if threshold unreachable. A2+B2 ideal linear pre-gel DPn=1/(1-p) at equal functional-group stoichiometry with bifunctional monomers and standard molecule-counting assumptions. Distinguish theoretical network metrics, empirical values and measurements. Test residual functionality conservation, branch/gel domains, invalid inputs, mass loss/byproducts, repeatability.
- Derive expected answers independently of consumer functions. Compare exact candidates; report ACCEPT (scope only), CHANGES REQUIRED, REJECT or INCOMPLETE with severity/reproducer. No release certification from static review.

## Recipe: chemical-inventory

Purpose: plan an authorized local inventory enhancement; not a new database implementation.

- PL04: CSV syntax/reference, preserve absent/zero/false, Unicode, formula injection protection.
- PL06 archived write-file-atomic: temp-write/fsync/rename/cleanup design reference; atomic replacement alone is not locking or complete durability.
- PL07 Dexie/IndexedDB: migration/transaction candidate only, not automatic dependency adoption. Evaluate existing storage and schema first.
- PL08/PL09: optional identity validation, distinguish chemical identity, commercial grade, lot and individual bottle IDs. Never invent missing supplier/production/opening dates or infer grade composition.
- Required scenarios: multiple bottles of same lot; nullable date and year-only precision; explicit local calendar dates, no UTC date shift; lifecycle date ordering with unknown values; quantity/unit balance, negative stock refusal, concurrent/failed writes; old backup restore, migration rollback, quota error, import/export round-trip, historical formulation unchanged. Preserve audit log and avoid destructive default operations.
- Keep existing local-first storage unless separately approved migration has a recovery and compatibility plan. Document planned UI and minimal field additions before code.

## Recipe: batch-traceability

Purpose: plan an authorized synthesis history enhancement, separate planned formulation, weighing and actual synthesis events.

- WB-SNAPSHOT-01: stable record IDs and immutable snapshot pattern, not a chemical database.
- ANA-PROJECT-STORE-01 and GI-WORKSPACE-STORE-01: frozen result lineage, integrity validation and atomic checkpoint patterns, not direct storage adapters.
- PL06/PL07: failure recovery and transaction reference. PL04: versioned import/export.
- Bind batch ID, formulation revision, material/property snapshot, actual weighed amounts and units, optional lot/bottle identities and explicit synthesis date (separate from creation/modification/finalization timestamps). Dates may be unknown; no invented precision. Separate corrections/new revisions from original events.
- Acceptance: editing current material or formulation cannot change old batch calculations; two batches from same formulation remain separate; date filters and local-date handling; restore/export/import preserve exact records and identifiers; missing/archived bottle references handled explicitly; failed or duplicate transaction cannot silently consume stock twice. Check UI simplicity, keyboard and desktop/browser regressions.
- No inventory quantity consumption or schema migration until its scope and atomicity are approved.

## Retrieval and evidence

From a pinned Library checkout:
```sh
python tools/get_tool.py --id PL01 --verify
python tools/get_tool.py --id PL06 --verify
python tools/get_tool.py --id PL02
python tools/get_tool.py --id PL07
python tools/get_component.py --id WB-SNAPSHOT-01 --verify
python tools/get_component.py --id ANA-PROJECT-STORE-01 --verify
```
For DISCOVERED sources, source links and metadata are reference only; do not treat successful retrieval as executing or validating a dependency. Existing graph/publication candidates (GI-FORMAT-01, GI-TEMPLATE-01, KPA-OVERLAY-01, PUB-CORE-01, PUB-BUNDLE-01) are optional future references, not a requirement for formulation applications.

These are documentation recipes only. No automated test execution or consumer qualification in this documentation change.
