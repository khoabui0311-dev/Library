# Library master roadmap — coordination baseline 2026-12-15

## Owner direction — 2026-12-17 (supersedes the process sections below where they conflict)

**Goal:** this repository is a toolbox. An agent building another app takes a tool, code or module from here and drops it into that code base without redoing development and testing. Start at [TOOLS.md](TOOLS.md): each tool is one self-contained file in `toolbox/` that is copied into the new repository as is. The Library is not an app to run; its tests and CI exist only so copied tools are already verified.

**Lean process** (amended by the owner on 2026-12-24: independent qualification is needed for scientific changes that affect numerical results, units, provenance, comparisons or saved-data integrity; a tool without it may be used experimentally with its status shown, and is not scientifically qualified; a consumer app keeps its own integration tests; see [AGENTS.md](AGENTS.md)):
- One task = one branch = one PR with tests. CI (`.github/workflows/tests.yml`, `tools/run_tests.sh`) is the gate. The owner reviews and merges; agents never self-merge or release.
- The CORE/SCI/PM role split, claims, PM gates and checkpoint comments are no longer required for ordinary changes. An independent review is requested only for scientific method changes, and is recorded as a label in the tool's `validation` field rather than blocking use.
- Priority: small, pure, reusable tools with a `TOOLS.json` entry, a generated single file in `toolbox/` (`python tools/build_toolbox.py`) and a CI-checked example. App-level work (Figure Studio, workspace UI) comes after, assembled from these tools.
- Unchanged: public repo, so synthetic data only; `sources/` immutable; licence and provenance records kept; no new dependency without owner approval; no secrets.

The text below is kept as history and for provenance rules.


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
| LIB-C01 | CORE | CHANGES REQUIRED (PR #3) | Existing reviewed-range browser Peak/Area UI: explicit mode, polarity, baseline endpoints/interior anchors, candidate selection, warnings, frozen result graphs and save/restore; regression proves styling never re-runs analysis; use ANA-PEAK-AREA-01 and ANA-PEAK-WORKSPACE-01; no new numerical engine | M0 |
| LIB-S01 | SCI | EVIDENCE SUBMITTED / CHANGES REQUIRED | Read-only generic analysis contract gap audit + independent known-answer scientific validation of peak/area and existing mixed-run schema; add isolated scientific tests if necessary (new unique tests file only); signed increasing-X vs acquisition vs polarity area, CV conversion limits, stale receipt, uncertainty limitations; handover gaps to CORE, no duplicate solver/registry/UI | M0 |
| LIB-C01-Q | CORE | INCOMPLETE (environment) | Evidence-only qualification of PR #3 exact candidate; omitted regression tests, native browser HTTP if available, report blockers or defects; no code changes | C01 candidate; [#1](https://github.com/khoabui0311-dev/Library/issues/1) |
| LIB-C02-PREP | CORE | DONE (plan accepted, step 1 scoped) | Reuse inventory, gap/contract map, ordered minimal Figure Studio integration plan and acceptance tests; no implementation | C01-Q report; [#4](https://github.com/khoabui0311-dev/Library/issues/4) |
| LIB-C02 | CORE | PARTIAL AUTHORIZATION (A only) | Interactive Figure Studio P0; same renderer/editor, frozen export and panel routing | A candidate permitted independently; integration requires C01/S01 acceptance |
| LIB-C02-A | CORE | TESTED-CANDIDATE / REVIEW (PR #7) | Shared single-graph Artist Builder and frozen PNG/SVG export; [#5](https://github.com/khoabui0311-dev/Library/issues/5) defines exclusive write scope and tests | PREP; no C01/S01 waiver for merge |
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

## PM rolling backlog — 2026-12-15 (latest authorization)

Owner requests pre-authorized ordered work rather than waiting after every PR. The following narrow tasks refine existing roadmap scope; they do not waive scientific, native browser, exact-checkout, integration or license gates. This section supersedes earlier task assignments/statuses where inconsistent. Scheduled roles run hourly (nominal CORE :00, SCI :20, PM :40 Europe/Paris). Manual sessions remain handed over.

| Order | Task | Owner | Status | Exit / dependency |
|---|---|---|---|---|
| C1 | [LIB-C01-R1 #9](https://github.com/khoabui0311-dev/Library/issues/9) | CORE | READY | Frozen result semantic integrity, exclusive result_graph.py + new tests/evidence; independently review before integration |
| C2 | [LIB-C01-R2 #10](https://github.com/khoabui0311-dev/Library/issues/10) | CORE | READY conditional | After R1 submission or documented independent blocker; warning/area labels on separate branch from PR #3, no solver changes |
| S1 | [LIB-S01-R #11](https://github.com/khoabui0311-dev/Library/issues/11) | SCI | READY | Independent read-only scientific/provenance review of PR #7 |
| S2 | [LIB-S02-PREP #12](https://github.com/khoabui0311-dev/Library/issues/12) | SCI | READY conditional | After S1 report or documented environment blocker; read-only EIS/conductivity contracts and independent known-answer plan, no implementation |
| S-review | R1/R2 independent review | SCI | READY conditional | Once candidate submitted, review exact head before further planning; no own-code review, no edits, record on PR |
| P1 | PM evidence review and coordination | PM | READY | Process #6 evidence, #7 and correction PRs; review #8 docs-only toolkit separately; confirm ownership and external qualification path; no merges on missing gates |

Each role chooses the highest eligible task, claims one bounded task per run, checks branch/PR ownership and actual concurrent activity. Submission or a documented blocker allows another independent item on a subsequent run; it does not mark the previous item accepted. If no eligible independent work remains, skip and avoid repeated notifications. No task outside this queue or original roadmap, no implementation of C02-B/C or S02/S03/S04 until existing gates and PM authorization. The current #6 candidate contains evidence-only tests with four reproduced failures (25 pass, 4 strict xfail; --runxfail reproduces failure); #3 requires warning corrections. #7 reports 24 new/41 combined and 15 parity checks from reconstructed subset, not independent acceptance. PR #8 remains docs-only pending review. Exact checkout/native HTTP limitations remain; no new tests claimed by this coordination update. No releases or downstream changes.


## Execution protocol v2 — owner-directed operational improvement, 2026-12-15

This is an execution and prioritization amendment, not a feature/source/license/production authorization. It supersedes stale launch task names and the earlier frequency references. The only active schedules remain CORE :00, SCI :20 and PM :40 hourly, Europe/Paris. Issue comments contain claims and changing evidence; this roadmap is the sole scope/order registry. A READY *work packet* is permission to attempt that bounded task, not a component READY certification. Owner approval remains required for downstream transfer, release, rights and product expansion.

### Execute, do not merely inspect

1. **Targeted preflight:** fetch current main HEAD; current AGENTS and roadmap; the first eligible issue and its latest comments; relevant branch/PR/head and competing claim(s). Read only relevant existing MANIFEST/CATALOG entries, source contract and prior evidence for that packet (full root docs on first run or when changed, use pinned identities to avoid repeated broad audits). Trust neither stale schedule task names nor a remembered branch. PM checks candidate queue, not every historical issue on every run. Do not stop just because a broader inventory has not been reread when targeted authorization, dependencies and exclusivity are established.
2. **Claim or resume:** post a concise IN_PROGRESS claim on the issue with packet, exact base, allowed paths, planned validation, role and run identifier/time; if prior own checkpoint exists, resume exact branch/commit instead of recreating. Confirm no competing manual/automation writer and re-check head/claim after posting; comments and clock offsets are not atomic locks. Uncertain active writers mean WAITING, not takeover. Review uses read-only scope.
3. **Deliver:** prioritize one actionable packet over status narration. Preserve changes to task branch only. Run actual focused tests and available mandatory qualification; collect expected/actual, commands, environment, SHA/tree/blob identity, changed paths, limitations. No invented validation, weakened tests, self-merge, force push, or solver replay from view/export. When work cannot finish, publish a durable CHECKPOINT (branch/commit, changed files, actual commands/results, remaining acceptance steps, next exact action). A draft candidate with incomplete qualification is NOT READY/accepted. No speculative product edits when diagnosis or the authorized scope is unclear.
4. **Blocked path:** try one appropriate, authorized alternative once (connector file/blob retrieval vs unavailable native checkout, existing CI evidence if relevant; verify blob identities and label reconstructed-subset vs exact checkout). Never disable TLS/authentication checks, bypass security, or treat old CI as new. First establish actual capabilities (git access, tools, dependencies and native browser/loopback where relevant). If a known environment blocker persists, retry only after changed environment/ref/evidence, not every hour. Record exact error, what was safely completed and what would unblock it. If blocked before making implementation writes, advance in the same run to the next independent eligible read-only/work packet, with no overlapping writer; otherwise checkpoint and continue next run. Do not manufacture busywork or waive gates. If no eligible work, WAITING with no repeated comments.
5. **Handover:** on the issue/PR record CHECKPOINT, SUBMITTED, CHANGES_REQUIRED, ACCEPT_SCOPE, BLOCKED_ENV, BLOCKED_SCOPE or WAITING with evidence. PM alone decides integration eligibility and updates canonical status/next packet. Candidate acceptance must be by independent role with required exact/native gates; no self-review. Preserve immutable historical evidence. Output one short Vietnamese summary on material progress or a new blocker. Use a single consolidated report when nothing materially changes rather than one per poll.

### Concrete work packets, in priority order (initial queue)

| Role / packet | Start gate and source | Exit deliverable / acceptance |
|---|---|---|
| CORE C1a/C1b — #9 R1 | READY from current main if governance-only delta; branch work/lib-c01-r1; PR #6 exact independent probes read-only; only issue #9 allowed files | First reproduce four reported inconsistencies and define tolerances/row & summary invariants; checkpoint if necessary. Then reject inconsistent resealed area/FWHM/slope/units, preserve valid descending/negative/mixed/undefined FWHM/repeated-X and stale-identity cases, no solver replay. New regressions plus four probes and candidate PR. |
| CORE C2 — #10 R2 | READY conditional after C1 submission or documented independent blocker; new branch from PR #3 exact ad7ca8d; issue #10 allowed files only | Accurate net polarity-adjusted area wording, provenance and OLS warning visibility; repeated-X/constant-Y/mixed signed area and no style-triggered recalculation browser tests. PR targets work/lib-c01. |
| CORE C3 — #1/#3 C01-Q | Conditional only when native exact checkout/browser capability or correction candidate is genuinely available; evidence-only; no code edits | Execute omitted regression and native HTTP workflows, distinct exact identity, test logs and limitations. Combined qualification still required after integration. Do not repeat earlier reconstructed runs as qualification. |
| CORE C4 — #5/#7 C02-A qualification | Conditional only if new capability or exact candidate changes; evidence-only, no new artist code | Exact checkout regression, frozen export parity/PNG/SVG dimensions, no solver replay; report lineage and gate evidence. No C02-B/C implementation. |
| SCI S1 — independent R1 | Priority on #9 candidate submission; read-only at exact PR head | Four original oracles independently reproduced/rejected, valid controls incl direction/polarity/FWHM/OLS and tolerances, no solver replay; actual execution type and verdict. |
| SCI S2 — independent R2 | Priority on #10 candidate submission; read-only | Inspect warnings and signed area wording vs science contracts; repeat-X/constant-Y/mixed-sign cases and actual browser if required; evidence+verdict scoped to head. |
| SCI S3 — #11 independent C02-A runtime | Existing static report delivered INCOMPLETE; eligible only when exact/native or verified subset execution capability newly available, or head changed | Execute already-derived descending area/negative mirror, OLS and export oracles; prove row order, masks, units, identity, no solver replay; inherited R1 gap separately tracked. |
| SCI S4 — #12 S02-PREP | Planning deliverable already submitted, no rerun. Only respond to a new PM question; implementation remains BLOCKED | No additional work unless specific contract clarification requested. |
| PM P1 — #6/#3/#9/#10 | READY for evidence coordination, review new correction candidate first | Reconcile four scientific failures and UI warning gap into #9/#10; verify actual PR head/base, claims, scoped diff, CI/independent evidence; ask for exact missing execution only; no merge until gates. |
| PM P2 — #7/#11 | READY evidence review after S01-R report (not acceptance) | Record inherited vs new defects, owner of qualification, exact remaining tests and rights/lineage gates. |
| PM P3 — #8 | READY docs-only independent scope review | Check four recipes point to frozen source inventory, no dependency adoption/private data or executable claims; explicit verdict, no self-acceptance and no release. |
| PM P4 — execution capability | READY read-only qualification plan; no workflow/config edits or new dependencies | Maintain one concise environment/qualification blocker record: actual error, executable commands, exact candidates, needed authorized environment or CI, accountable role, next action. Escalate once if no authorized route. |

C1a and C1b are checkpoints within one existing issue, not duplicate tasks or branches. C3/C4/S3 are retry conditions, not unconditional new implementation. The existing roadmap gates for C02-B/C, S02–S04, C03, Q01 and T01 remain BLOCKED. PM keeps the highest 3–5 useful work packets scoped per role when real eligible work exists, but must not pad the queue or override scientific/rights gates. A new task needs a concrete goal, exact parent, source IDs/paths, exclusive write paths, independent expected results, acceptance test commands or execution plan, dependency and fallback. Prefer updating existing issue/roadmap to duplicate issue creation.


### Agentic dispatch discipline — task readiness, dependency and capacity

This refines v2, without adding permissions, roles, tasks or release scope. Use issue + PR + checkpoint as the dispatch record; do not create a second registry. A packet is **AUTHORIZED** when within scope; it is **RUNNABLE** only after its predecessors/handoff, exact source and exclusive write boundary are verified and the capabilities needed for the planned step are available. A local partial/static/checkpoint step may be RUNNABLE even if full qualification is BLOCKED_ENV; explicitly label both. No claim of full completion. Never infer runnable from scheduler tick or an issue's historical READY title.

**Dispatch priority:** (1) independent review of a submitted blocking candidate by the assigned reviewer; (2) resume own runnable unfinished packet before starting another; (3) highest eligible dependency-unblocking correction; (4) independent evidence/qualification with real available capability; (5) backlog refinement only for an unresolved, consequential contract with a concrete deliverable. Existing role-specific ordered queue and conditional dependencies remain binding. Do not select easy documentation to inflate throughput or repeat finished reviews. No work outside role. For same queue priority, favor the packet that unlocks more downstream gates and has a measurable exit criterion. PM resolves conflicts explicitly.

**Capacity / handoff:** WIP limit = one active implementation/checkpoint per writer role, one active review per reviewer; no overlapping write paths across roles. A paused or blocked packet is recorded with exact checkpoint and only releases that write scope following an explicit handover/closure; any next independently runnable packet must not overlap it. Maintain at most one immediate primary assignment plus up to two independently eligible next/fallback packets per role in dispatch notes, without deleting long-term roadmap. A single run should produce a useful tested candidate, review, or reproducible checkpoint; if packet is too large, split into sequential checkpoints on same issue/branch. Use existing issue for assignment: role, priority/dependencies, exact parent, allowed paths, source/reference, capability/test plan, acceptance, handoff reviewer, next action. Mandatory checks cannot be waived at dispatch.

**Feedback and escalation:** for first three post-v2 cycles per role, measure useful deliverables (submitted candidate/independent verdict/durable technical checkpoint) / actionable attempts; track BLOCKED_ENV/SCOPE and WAITING separately, first-pass review acceptance and time from claim to submission, exact linked evidence, not number of comments. If two actionable attempts show no technical progress, coordinator records the root cause and changes packet granularity, allowed execution route or dependency order *within existing scope*, or escalates precise owner decision once. Do not attempt unchanged environment failure repeatedly or solve blockers by reducing validation. High-risk decisions (release, rights, security exception, scope expansion, destructive data operation) stay with owner. No quantitative productivity claim before actual run evidence. The immediate work remains existing R1 #9 -> conditional R2 #10; SCI reviews submitted correction head; PM consumes available evidence and resolves qualification conditions.

### Measure outcomes, not scheduled runs

For the next three recorded runs per role, PM/owner coordination assesses delivered candidate/review, durable checkpoint, genuinely new blocker, waiting, and no-progress (read-only polling without actionable evidence). Counts only when linked to actual GitHub artifacts or results; a scheduler status of completed is not task completion. Identify repeated no-progress and remove stale instructions/duplicate preflight; report one concrete corrective action per recurring blocker. Do not change schedules autonomously. No arbitrary deadline or guaranteed completion, no wider permissions or product/release change.

## Working protocol (mandatory)

1. On every "next step" or scheduled run, follow Execution protocol v2 targeted preflight: current main, AGENTS.md, this roadmap, eligible issue/claim/branch/PR and relevant current manifest/catalog/source identities. Read full inventory when changed or needed for a new packet. Identify role. If no eligible packet, WAITING rather than invent a phase.
2. Before editing, claim the matching issue with role, base commit, write paths, planned tests and IN PROGRESS; check for existing claim and overlapping writes. Only one session per role/task; PM resolves race/conflict, comments are not atomic locks. Do not start overlapping work.
3. Create task-specific branch `work/lib-c01` or `work/lib-s01` (unique suffix for retry if needed). No direct implementation commits on main. Keep changes scoped; never overwrite another branch or force push. Before PR, recheck current main and report overlap. Do not merge your own PR; PM reviews/coordinates integration and updates manifest/roadmap serially.
4. Evidence: commit/tree, changed paths, source IDs, upstream license and dependency closure, exact commands, environment, expected/actual, failures, test limitations, regression and browser artifacts where appropriate. Historical test counts are not current full-suite evidence.
5. Handover via task issue: status, commit/PR, component IDs, API/contract impact, dependency requests, test evidence, blockers and next recommended task. No production READY or consumer release without owner approval. Only the three owner-authorized schedules in AGENTS.md are authorized.

## Historical mapping

Old LIB-00/01/08 = frozen source inventory/licensing gates (not a new research queue); LIB-02/04 = existing component/workbook layer + Q01; LIB-03/05/06 = C01/C02/C03; LIB-07 = SCI tasks under method-specific HOLD; LIB-09 = Q01/T01. Historical publication P0 remains the priority within publication work, not permission to bypass the current C01 browser integration. Existing research roadmaps and evidence are retained unchanged.
