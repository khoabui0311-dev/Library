# Library master roadmap — coordination baseline 2026-12-15

**Single active implementation roadmap.** Supersedes the previous independent phase/WP queues, not their technical evidence. Research roadmaps and original WP IDs remain historical/source navigation; they do not authorize new implementation. Project owner: Khoa. PM: Library Project Management conversation. Two logical workstreams: CORE (Cập nhật tiến độ repo) and SCI (Thiết kế roadmap Electrochemistry). These are role names, not GitHub user accounts.

## Snapshot and reconciliation

Audited repository metadata and documentation at main `03234fb3b632425b917ee5d929894573a090f8bb` (2026-12-15 11:16:56 UTC). MANIFEST contains 63 source groups, 44 external groups and 34 component entries; release_ready=false. Counts are inventory entries, not validated standalone packages. No code execution or independent scientific review in this governance pass.

- CORE phase 1 source scope closed by owner; phases 2–3 candidate components, shared renderer, interaction, workbook/fit, checkpoint and dual-axis import exist. Phase 4 peak result integration API documented (42 focused tests reported, browser measurement pending). Phase 5 publication toolkit exists; interactive qualification pending. Phase 6 resolver/recipes exist; exact-checkout qualification pending. Phase 7 consumer transfer gated.
- SCI WP3 integrated scientific workspace, peak/area primitive ANA-PEAK-AREA-01 (25 new tests; 72 targeted tests reported). Its next generic result integration is already partially fulfilled by ANA-PEAK-WORKSPACE-01: no parallel registry/renderer/store. Audit remaining generic requirements against current code before proposing extensions.
- Integration branches at snapshot: peak-result-workspace identical; dual-axis-import 11 behind/0 ahead; scientific-checkpoint-ui 29 behind/0 ahead; checkpoint-ui diverged (5 ahead/47 behind, old graph-only UI). Do not merge/delete historical branches automatically. ANA-PROJECT-UI-01 is documented successor to graph-only checkpoint UI; inspect any genuinely missing behavior before reuse.
- Canonical component identities and provenance: [MANIFEST.json](MANIFEST.json), [CATALOG.md](CATALOG.md), per-component SOURCE/README and [recipes](recipes/README.md). [VALIDATION.md](VALIDATION.md) is legacy/general policy, not a current full test tally. No second manifest, catalog or renderer.

## Ownership / write boundaries

| Area | Primary owner | Rule |
|---|---|---|
| Graph document, renderer, interactions, workspace views, publication | CORE | components/graph-interaction, components/publication, existing renderer/examples; one shared engine |
| Workbook import/binding, analysis UI, result graph adapter, project integration | CORE | owns shared UI/integration, including examples/analysis-ui.mjs and workspace_app.*; SCI supplies scientific contracts |
| Scientific primitives (peak_area.py, linear_fit.py numerical method, electrochemistry, materials methods) | SCI | owns numerical contract/oracles; do not edit shared UI or persistence without PM handover |
| Analysis run schema, analysis_workspace.py, project_store.py | CORE integration owner; SCI method contract reviewer | only one active writer; SCI proposes schema changes via handover, not duplicate implementation |
| Manifest/catalog/recipes/root docs | PM-coordinated | append evidence through one authorized integration task at a time; no concurrent edits |
| Consumer repos | none | separate owner authorization needed |

Retain existing canonical architecture and APIs unless a documented defect requires a change. Ordinary workbook plots, scientific plots and Figure Studio share renderer/editor; no implicit fit during zoom/style/export; raw rows, units, acquisition order, masks and revisions preserved. Source research frozen to Dec 14–15 inventory; no new dependencies/frameworks/sources without approval. Use synthetic fixtures only.

## Master task registry

Statuses: READY = eligible for owner stream upon claim; BLOCKED = dependency or PM authorization required; TESTED-CANDIDATE = historical reported evidence, not independent validation; DONE = governance deliverable or independently accepted scope only. GitHub Issues track claims, evidence and review; this table defines scope and dependencies. No release authorization.

| ID | Owner | Status | Deliverable / exit gate | Depends |
|---|---|---|---|---|
| LIB-M0 | PM | DONE (documented baseline) | Snapshot, cross-roadmap reconciliation, ownership, work protocol | — |
| LIB-C01 | CORE | TESTED-CANDIDATE / REVIEW | Existing reviewed-range browser Peak/Area UI: explicit mode, polarity, baseline endpoints/interior anchors, candidate selection, warnings, frozen result graphs and save/restore; regression proves styling never re-runs analysis; use ANA-PEAK-AREA-01 and ANA-PEAK-WORKSPACE-01; no new numerical engine | M0 |
| LIB-S01 | SCI | IN PROGRESS | Read-only generic analysis contract gap audit + independent known-answer scientific validation of peak/area and existing mixed-run schema; add isolated scientific tests if necessary (new unique tests file only); signed increasing-X vs acquisition vs polarity area, CV conversion limits, stale receipt, uncertainty limitations; handover gaps to CORE, no duplicate solver/registry/UI | M0 |
| LIB-C01-Q | CORE | INCOMPLETE (environment) | Evidence-only qualification of PR #3 exact candidate; omitted regression tests, native browser HTTP if available, report blockers or defects; no code changes | C01 candidate; [#1](https://github.com/khoabui0311-dev/Library/issues/1) |
| LIB-C02-PREP | CORE | DONE (plan accepted, step 1 scoped) | Reuse inventory, gap/contract map, ordered minimal Figure Studio integration plan and acceptance tests; no implementation | C01-Q report; [#4](https://github.com/khoabui0311-dev/Library/issues/4) |
| LIB-C02 | CORE | PARTIAL AUTHORIZATION (A only) | Interactive Figure Studio P0; same renderer/editor, frozen export and panel routing | A candidate permitted independently; integration requires C01/S01 acceptance |
| LIB-C02-A | CORE | READY (isolated candidate) | Shared single-graph Artist Builder and frozen PNG/SVG export; [#5](https://github.com/khoabui0311-dev/Library/issues/5) defines exclusive write scope and tests | PREP; no C01/S01 waiver for merge |
| LIB-C02-B | CORE | BLOCKED | Composed figure schema, stable panel identity and compatibility | A review + C01/S01 handover + PM approval |
| LIB-C02-C | CORE | BLOCKED | Panel-scoped interaction, browser workspace and export integration | B acceptance + PM approval |
| LIB-S02 | SCI | BLOCKED | EIS/conductivity method contracts, units and independent oracles; inspect archived TH-REF-V3 and KPA-NUMERIC-01 first; HOLD remains until validation/rights | S01; PM READY |
| LIB-S03 | SCI | BLOCKED | CV/Dunn: branch/cycle scope, scan-rate units, independent oracles, no conflation of I–E area with charge | S02; PM READY |
| LIB-S04 | SCI | BLOCKED | Stress relaxation: existing KPA methods and source scope; explicit time/units, fit window, model limitations, independent oracles | S03; PM READY |
| LIB-C03 | CORE | BLOCKED | Additional scientific interaction gaps (tangent/onset, annotation/inset, numeric range) only after contract review; no duplicate editor | C02; PM READY |
| LIB-Q01 | PM + independent reviewer | BLOCKED | Exact-checkout full regression, native browser workflows, recipe/dependency closure, provenance/license checks, method-specific validation matrix, limitations and compatibility | C01/C02/C03 and selected SCI gates; scope review |
| LIB-T01 | PM | BLOCKED | Owner-approved versioned transfer/release; pinned component IDs, consumer acceptance and separate authorization | Q01 |

Independent workstreams may run C01 and S01 in parallel. C01 does not alter numerical methods; S01 does not alter shared UI, store, registry, manifest or existing implementation. Any necessary cross-boundary change is a handover, not unilateral edit. No agent may promote a BLOCKED task to READY on its own.

## PM checkpoint — 2026-12-15 12:30 UTC

PR #3 at ad7ca8dafe366f89d5e6571f35db19b6d9fde723 is clean/mergeable, six scoped files. CORE reports 7 browser + 63 regression tests passing on reconstructed subset; GitHub has zero check runs/status contexts. No independent execution by PM, no merge. CORE next C01-Q then C02-PREP (read-only). SCI S01 claim recorded; finish audit and read-only review of PR #3 scientific contract, no scope expansion in write paths. C02/S02 implementation remains BLOCKED until PM reviews evidence. Readiness in this table and PM issue comments supersedes initial issue body status and original AGENTS launch assignment; historical claims/evidence remain intact.

## PM decision — 2026-12-15 (following CORE handover)

C01-Q is INCOMPLETE: exact checkout unavailable (GitHub DNS failure), native Chromium loopback blocked; zero new candidate executions. PR #3 remains unmerged; S01 final report not posted. PM accepts C02-PREP as a planning deliverable only. To avoid serial idle time, C02-A #5 is READY for isolated development from latest main, not from PR #3. Exclusive paths per #5; no composition schema, UI or scientific changes. C02-B/C, integration and merge remain gated by C01/S01 acceptance and PM review. CORE claims #5 next; SCI V2 continues #2, explicitly superseding the exhausted predecessor session without repeating verified work. C01 qualification requires an external environment with exact Git checkout and native HTTP browser; no gate bypass. No release authorization.

## Scheduled execution — owner authorization 2026-12-15

Three active ChatGPT schedules: CORE Worker, SCI Worker, PM Reviewer; every three hours, nominal starts 18:00, 19:00, 20:00 Europe/Paris on Dec 15 (flexible timing). Manual implementation sessions hand over existing claims to their corresponding scheduled role; do not run concurrently. CORE resumes C02-A #5; SCI resumes S01 #2; PM reviews exact candidates, coordinates readiness and integration only under existing gates. First scheduled run must verify actual GitHub access and execution availability. No bypass of C01-Q or S01 gates, no additional source, scope, consumer work or release. See AGENTS.md. Scheduling is not proof of actual successful execution.

## Working protocol (mandatory)

1. On every "next step", fetch current main, AGENTS.md, this roadmap, manifest, and open task issues. Identify your role. If no READY task for role, report blocker rather than invent a phase.
2. Before editing, claim the matching issue with role, base commit, write paths, planned tests and IN PROGRESS; check for existing claim and overlapping writes. Only one session per role/task; PM resolves race/conflict, comments are not atomic locks. Do not start overlapping work.
3. Create task-specific branch `work/lib-c01` or `work/lib-s01` (unique suffix for retry if needed). No direct implementation commits on main. Keep changes scoped; never overwrite another branch or force push. Before PR, recheck current main and report overlap. Do not merge your own PR; PM reviews/coordinates integration and updates manifest/roadmap serially.
4. Evidence: commit/tree, changed paths, source IDs, upstream license and dependency closure, exact commands, environment, expected/actual, failures, test limitations, regression and browser artifacts where appropriate. Historical test counts are not current full-suite evidence.
5. Handover via task issue: status, commit/PR, component IDs, API/contract impact, dependency requests, test evidence, blockers and next recommended task. No production READY or consumer release without owner approval. Only the three owner-authorized schedules in AGENTS.md are authorized.

## Historical mapping

Old LIB-00/01/08 = frozen source inventory/licensing gates (not a new research queue); LIB-02/04 = existing component/workbook layer + Q01; LIB-03/05/06 = C01/C02/C03; LIB-07 = SCI tasks under method-specific HOLD; LIB-09 = Q01/T01. Historical publication P0 remains the priority within publication work, not permission to bypass the current C01 browser integration. Existing research roadmaps and evidence are retained unchanged.
