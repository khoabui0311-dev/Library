# History of the agent instructions

The text of `AGENTS.md` as it was at `c063f97`, unchanged apart from this heading and relative links. It is kept for provenance. The rules that still apply are in [AGENTS.md](../AGENTS.md); where the two differ, AGENTS.md and the owner direction of 2026-12-17 win.

## Owner direction — 2026-12-17 (supersedes the process sections below where they conflict)

**Goal:** this repository is a toolbox. An agent building another app takes a tool, code or module from here and drops it into that code base without redoing development and testing. Start at [TOOLS.md](../TOOLS.md): each tool is one self-contained file in `toolbox/` that is copied into the new repository as is. The Library is not an app to run; its tests and CI exist only so copied tools are already verified.

**Lean process:**
- One task = one branch = one PR with tests. CI (`.github/workflows/tests.yml`, `tools/run_tests.sh`) is the gate. The owner reviews and merges; agents never self-merge or release.
- The CORE/SCI/PM role split, claims, PM gates and checkpoint comments are no longer required for ordinary changes. An independent review is requested only for scientific method changes, and is recorded as a label in the tool's `validation` field rather than blocking use.
- Priority: small, pure, reusable tools with a `TOOLS.json` entry, a generated single file in `toolbox/` (`python tools/build_toolbox.py`) and a CI-checked example. App-level work (Figure Studio, workspace UI) comes after, assembled from these tools.
- Unchanged: public repo, so synthetic data only; `sources/` immutable; licence and provenance records kept; no new dependency without owner approval; no secrets.

The text below is kept as history and for provenance rules.


## Mandatory coordination gate — 2026-12-15

Before any implementation, read [ROADMAP.md](../ROADMAP.md), the sole active master roadmap, and [open GitHub issues](https://github.com/khoabui0311-dev/Library/issues). This coordination gate supersedes conflicting historical "next task" instructions below or in research roadmaps; scientific, source and license restrictions still apply. CORE = Cập nhật tiến độ repo; SCI = Thiết kế roadmap Electrochemistry. PM = Library Project Management conversation. Choose or resume the highest eligible packet in ROADMAP.md's Execution protocol v2; historic initial assignments are superseded. Current priorities are CORE #9 then #10, SCI independent correction review when submitted, PM candidate/evidence decisions. Consult current issue comments and actual branch heads. Refresh main, claim with write paths/base/test plan, check other claims, use task branch and PR; never implement directly on main or self-merge. Do not edit another stream's files, root registries or activate blocked tasks without PM coordination. Only the three owner-authorized schedules below are permitted; downstream modifications remain prohibited. No eligible task means report blocker. Preserve all historical evidence; reuse canonical components, do not build a parallel graph, registry or solver.


1. Read MANIFEST.json and CATALOG.md first. Select a specific approved component by ID, never treat ARCHIVED/HOLD as production-ready. Pin the library commit and upstream commit.
2. Check local source blob identity (git rev-parse HEAD:<local path>), license, and all helper imports. Do not copy entire upstream files into a consumer app; the originals here are immutable reference material.
3. For each new component, create README (API and examples), SOURCE.json (upstream path/commit/lines and modifications), implementation, independent tests and limitations. Use synthetic data only in public fixtures.
4. Keep raw values, units, row identities, missing values and acquisition order. Separate view changes from numerical methods. No silent averaging, unsafe eval, silent fallback, or implicit refitting.
5. Tests must report environment, expected/actual, commands and limitations. Status transitions DISCOVERED -> ARCHIVED -> EXTRACTED -> TESTED -> VALIDATED -> READY require evidence and owner approval; HOLD blocks production. A smoke check does not imply scientific validation.
6. Do not publish private materials or unlicensed third-party code. Do not modify downstream application repositories unless separately authorized. No additional scheduled agent work or release actions without approval.

7. Figure Studio owner priority: read [FIGURE-STUDIO-P0](../research/FIGURE-STUDIO-P0.md) before publication tasks. Prefer real renderer + artist hitbox overlay, interactive editing and browser evidence over adding static presets. Reuse SP09–SP21, GI-GEOMETRY-01 and GI-PICK-01; do not mark interactive support complete from static image or isolated geometry tests. Preserve scientific data/analysis and route edits by stable ID/revision.

## Owner-authorized scheduled work — 2026-12-15

The owner authorizes three ChatGPT scheduled roles: KPA CORE Worker, KPA SCI Worker, and KPA PM Reviewer, hourly, nominal CORE :00, SCI :20, PM :40 (Europe/Paris). This explicitly supersedes earlier no-scheduling language for these three tasks only. No expansion of source scope, new schedules, downstream writes or releases. Scheduled roles follow the same ROADMAP/issue authorization, branch/PR, evidence and scientific gates as manual roles.

Handover: prior manual tasks are handed to scheduled roles; use current roadmap packet and existing checkpoints after checking claims, branches, PRs and evidence; manual agents should stop implementation while schedules are enabled unless PM coordinates an explicit exclusive handover. Never overwrite another active session. If exclusivity is unclear, stop and report. Check existing branch/PR before any write, preserve valid work, never duplicate task or force-push. Offsets are advisory and not an atomic lock. Follow the roadmap execution v2 targeted preflight, one bounded actionable packet per run, durable checkpoint, and conditional fallback on an independent packet when blocked before writes. Do not equate schedule completion with technical completion. If access, execution, or test evidence is missing, report actual blocker; never claim verification or merge on incomplete evidence. PM alone may coordinate readiness and integrate independently accepted exact candidates under existing gates. Owner approval remains required for release, license decisions and consumer modifications. Stop new work on roadmap completion and report to owner.

## Mandatory shared graph interaction
Owner requirement: ordinary workbook plots, scientific-analysis plots and Figure Studio must share the same graph document/renderer/interaction engine. Follow docs/SHARED_GRAPH_CONTRACT.md. Do not deliver a static analysis figure or duplicate graph editor when the shared engine can be reused. Distinguish view/style commands from scientific selection/fit commands; zoom/format never refits. GI-RANGE-01 is a tested candidate, not READY. Consumer integration must prove direct graph edits and traceable analysis selection on real workflow fixtures.

## Component and recipe retrieval
Use `python tools/get_component.py --id COMPONENT-ID --verify` for adapted components and `python tools/get_component.py --recipe scientific-workspace --verify` for explicit workflow inventories. See [recipes/README.md](../recipes/README.md). Continue to use get_tool.py for archived source-group IDs. A pinned-blob check does not replay historical tests or grant approval. Review dependencies, licenses and method-specific validation before consumer integration.

## Source scope — owner decision, 2026-12-15
For the remaining Library roadmap, reuse the sources researched and indexed on 14–15 December 2026, including the Phong, Thuan and publication archives and existing KPA components. Prioritize integration, validation and recipes rather than expanding the source catalog or introducing new frameworks. Record any unmet capability as a gap; obtain owner approval before widening the research scope. Existing license and scientific validation gates remain mandatory.
