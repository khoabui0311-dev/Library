# Running the tests

One command runs the whole regression (pytest under `tests/` and every Node test script):

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-test.txt
python -m playwright install chromium          # or point CHROMIUM_PATH at an existing Chromium
export CHROMIUM_PATH="$(python -c 'from playwright.sync_api import sync_playwright as s; p=s().start(); print(p.chromium.executable_path); p.stop()')"
tools/run_tests.sh
```

Requires Python 3.13 and Node 22 (other recent versions likely work but are not what CI uses).
`requirements-test.txt` pins only packages the existing tests already import; it does not approve any production dependency.

CI (`.github/workflows/tests.yml`) runs the same script on every pull request, on pushes to `main` and on manual dispatch.
There is no scheduled run. A red check is evidence to report in the task issue, never a reason to skip or weaken a test.

Known failures at bootstrap (`main` 35ff213, Linux, Chromium 1243): `test_studio_canonical::test_browser_dom_http` and
`test_workspace_views::test_two_overlays_drag_and_previews` time out after dragging a legend/series: the expected
next revision never appears. They need a separate CORE task.

First CI runs (GitHub `ubuntu-24.04`, run 50001320904): attempt 1 = 291 passed, 3 failed; attempt 2 = 292 passed, 2 failed.
The two drag failures above reproduce on every run. `test_checkpoint_app::test_browser_checkpoint` failed once
(title edit form did not appear after double-click) and passed on re-run: treat it as flaky, not as fixed.
