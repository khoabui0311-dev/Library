# WP3.7 checkpoint UI — tested isolated integration candidate

Status: TESTED on the earlier graph-only baseline, MERGE BLOCKED by concurrent AnalysisWorkspace integration on main. Do not merge this branch blindly: its workspace_app.py uses Workspace, while main now uses AnalysisWorkspace with import/workbook/fit/result/pick/row endpoints. A graph-only restore would lose workbook bindings and analysis state. Preserve those endpoints and design a complete scientific workspace checkpoint before enabling persistence in the newer application.

Base commit: 0fbb3f46e256927da14d6843a0d9eeb1c3e826f8.

## Run on this branch

From the repository root, with the existing Python scientific dependencies installed:

```bash
python examples/workspace_app.py --templates /private/local/templates.json --checkpoint /private/local/workspace.json
```

Replace the example paths with different files in an existing private local directory. Open http://127.0.0.1:8767/. A missing checkpoint starts the synthetic workspace; an existing checkpoint is validated and restored at startup. Corrupt or unsupported files fail startup rather than silently resetting. Save is explicit. Status is computed from a digest of current graph documents versus the last saved documents. Restore requires all graph views closed and an explicit confirmation; saved graph revisions and data are retained, undo/redo history is not. Browser beforeunload warning is best-effort, not a server shutdown guard or autosave.

## Evidence

```bash
python -m pytest -q tests/test_checkpoint_app.py tests/test_workspace_store.py tests/test_workspace_app.py tests/test_workspace_app_browser.py
node --check examples/workspace-app.mjs
```

26 passed in 24.88 s (4 new, 22 regression), Linux, actual Matplotlib and Chromium using existing Playwright callback harness. Native browser HTTP navigation is not verified. New tests: saved graph presentation and PNG after backend recreation, dirty state, close-and-confirm restore, invalid startup file preservation, stale generation and browser save/edit/restore. Exact changed blobs: workspace_app.py dcd095c92586a72875eda2898a9d15506bf34ddf; workspace_app.html 56be68a785677284b41da7ade33d4b0cfbedf2d3; workspace-app.mjs f7a7bb238961a2f5c78644f6ac7ab12965115c42; tests/test_checkpoint_app.py d55e2867e78901130806a2f2fcedca58f1326343.

## Limitations and merge gate

Single serialized local server, graph-only checkpoints; no autosave, multi-writer protection, cross-session undo, workbook/import/analysis run persistence, full-repository qualification or independent review. Explicit checkpoint path is private and can contain scientific data. Browser warning requires known enabled checkpoint status and is not guaranteed by the browser. The current beforeunload behavior is not a test of tab-close confirmation. Tests ran against the earlier exact baseline, not latest main. Next reconcile with AnalysisWorkspace, include complete workbook and run lineage, validate before commit, rerun new and old regression tests on the merged candidate, and update main manifest only after that succeeds.
