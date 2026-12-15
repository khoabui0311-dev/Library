# ANA-PROJECT-UI-01 — unified scientific checkpoint integration

Reconciles integration/checkpoint-ui with AnalysisWorkspace on baseline cdc801998c31b0d391adad7042bf2b258b72fb7f. Preserve import, workbook, fit, result, pick and row endpoints. Uses ProjectStore rather than graph-only Store. Never merge the old graph-only checkpoint branch over this baseline.

## Run locally

```bash
python examples/workspace_app.py --templates /private/local/templates.json --checkpoint /private/local/project.json
```

Replace paths with distinct files in an existing private local directory. Open http://127.0.0.1:8767/. Existing scientific checkpoint restores on startup. A missing file starts the synthetic workspace. Unknown/corrupt schema fails rather than falling back to empty data. Save workspace writes the complete current project snapshot; status compares project digest, not only graph revisions. Restore requires all graph views closed and explicit confirmation. No solver replay, view IDs regenerate and history resets. Raw instrument files remain external and must be archived separately.

## Evidence

```bash
python -m pytest -q tests/test_checkpoint_app.py
python -m pytest -q tests/test_project_store.py tests/test_analysis_workspace.py tests/test_workspace_app.py tests/test_workspace_app_browser.py tests/test_workspace_store.py
node --check examples/workspace-app.mjs
```

Five new integration tests passed (11.84 s) and 44 regression tests passed (25.41 s) in separate runs, total 49. Four changed blobs match the tested local files. The actual HTTP workflow imports synthetic CSV, reviews selection, runs known-answer OLS, saves, closes/reopens and restores workbook, frozen result and derived point lineage. Solver is blocked during save/restore test. Browser Save/Restore and existing four-graph UI tested separately with actual Matplotlib using the existing Playwright callback harness, not native HTTP browser navigation.

## Open gates

Import and fitting are currently HTTP API only. Browser checkpoint test uses reference graphs, not an imported workbook workflow. No automatic migration from graph-only checkpoint schema, raw byte archive, persistent undo, autosave, full repository qualification or independent review. Checkpoints may contain private scientific data; never commit them. See PROJECT-UI-SOURCE.json. Keep TESTED, not READY.
