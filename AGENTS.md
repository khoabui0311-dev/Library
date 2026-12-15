# Instructions for AI agents

## Mandatory coordination gate — 2026-12-15

Before any implementation, read [ROADMAP.md](ROADMAP.md), the sole active master roadmap, and [open GitHub issues](https://github.com/khoabui0311-dev/Library/issues). This coordination gate supersedes conflicting historical "next task" instructions below or in research roadmaps; scientific, source and license restrictions still apply. CORE = Cập nhật tiến độ repo; SCI = Thiết kế roadmap Electrochemistry. PM = Library Project Management conversation. At launch CORE claims [LIB-C01 #1](https://github.com/khoabui0311-dev/Library/issues/1); SCI claims [LIB-S01 #2](https://github.com/khoabui0311-dev/Library/issues/2). Refresh main, claim with write paths/base/test plan, check other claims, use task branch and PR; never implement directly on main or self-merge. Do not edit another stream's files, root registries or activate blocked tasks without PM coordination. No scheduling or downstream modifications authorized. No eligible task means report blocker. Preserve all historical evidence; reuse canonical components, do not build a parallel graph, registry or solver.


1. Read MANIFEST.json and CATALOG.md first. Select a specific approved component by ID, never treat ARCHIVED/HOLD as production-ready. Pin the library commit and upstream commit.
2. Check local source blob identity (git rev-parse HEAD:<local path>), license, and all helper imports. Do not copy entire upstream files into a consumer app; the originals here are immutable reference material.
3. For each new component, create README (API and examples), SOURCE.json (upstream path/commit/lines and modifications), implementation, independent tests and limitations. Use synthetic data only in public fixtures.
4. Keep raw values, units, row identities, missing values and acquisition order. Separate view changes from numerical methods. No silent averaging, unsafe eval, silent fallback, or implicit refitting.
5. Tests must report environment, expected/actual, commands and limitations. Status transitions DISCOVERED -> ARCHIVED -> EXTRACTED -> TESTED -> VALIDATED -> READY require evidence and owner approval; HOLD blocks production. A smoke check does not imply scientific validation.
6. Do not publish private materials or unlicensed third-party code. Do not modify downstream application repositories unless separately authorized. No scheduled agent work or release actions without approval.

7. Figure Studio owner priority: read [FIGURE-STUDIO-P0](research/FIGURE-STUDIO-P0.md) before publication tasks. Prefer real renderer + artist hitbox overlay, interactive editing and browser evidence over adding static presets. Reuse SP09–SP21, GI-GEOMETRY-01 and GI-PICK-01; do not mark interactive support complete from static image or isolated geometry tests. Preserve scientific data/analysis and route edits by stable ID/revision.

## Mandatory shared graph interaction
Owner requirement: ordinary workbook plots, scientific-analysis plots and Figure Studio must share the same graph document/renderer/interaction engine. Follow docs/SHARED_GRAPH_CONTRACT.md. Do not deliver a static analysis figure or duplicate graph editor when the shared engine can be reused. Distinguish view/style commands from scientific selection/fit commands; zoom/format never refits. GI-RANGE-01 is a tested candidate, not READY. Consumer integration must prove direct graph edits and traceable analysis selection on real workflow fixtures.

## Component and recipe retrieval
Use `python tools/get_component.py --id COMPONENT-ID --verify` for adapted components and `python tools/get_component.py --recipe scientific-workspace --verify` for explicit workflow inventories. See [recipes/README.md](recipes/README.md). Continue to use get_tool.py for archived source-group IDs. A pinned-blob check does not replay historical tests or grant approval. Review dependencies, licenses and method-specific validation before consumer integration.

## Source scope — owner decision, 2026-12-15
For the remaining Library roadmap, reuse the sources researched and indexed on 14–15 December 2026, including the Phong, Thuan and publication archives and existing KPA components. Prioritize integration, validation and recipes rather than expanding the source catalog or introducing new frameworks. Record any unmet capability as a gap; obtain owner approval before widening the research scope. Existing license and scientific validation gates remain mandatory.
