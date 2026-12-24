# Checkpoint

Branch `claude/determined-newton-5cw9rq`, based on `a5b8d44fab4405d8740739d12459e3a679ffaa41`. The branch head is the commit that contains this file.

## Correction round after review 6487482187 of `a06b047`

| CP | Status | Commit | Regression tests |
|---|---|---|---|
| 1 Two-file energy | Done | `e86323c` | `test_electro.py`, `test_review.py` |
| 2 Comparison | Done | `f02a7be` | `test_review.py` |
| 3 Header units | Done | `b88d40f` | `test_review.py` |
| 4 Thermal lag | Done | `52ce0d6` | `test_review.py` |
| 5 Cycle numbers | Done, same commit as CP4 because both rewrite the proposal | `52ce0d6` | `test_review.py` |
| 6 Second-tier findings | Done, nine of nine and the P3 notes | `719bcb7`, `edce20b` and the commits above | `test_review.py` |
| 7 Checks and documents | Done | This commit | [QUALIFICATION](docs/QUALIFICATION.md) |

Details and what stays open: [REVIEW-6487482187](docs/REVIEW-6487482187.md). The 209 tests of that round were run on its last commit, `14a3d6f`. During the work the tests that existed at that point
were run before each commit.

**Open:** independent delta review of `a06b047..head`; the cited papers that were not read (see SPECIFICATION); Windows; real files. No merge or release before that.

## Correction after the delta review of `14a3d6f`

N1, scale factors in headers: done in `3d3c5da`. Its delta review found factors written in words (`10 exp -3`, `factor 10`): done in the commit that contains this line, with tests
in `test_review.py`. Open: a delta review of that last change by a session that did not write it.

## First version

| CP | Commit |
|---|---|
| 0–1 Inventory, specification | `040d5114089fed10947ab6fab70aab93e9696a65` |
| 2–3 Thermal actuation, cycles | `1b7c1a3590bd737a0b9355c9848c5fcca61abd32` |
| 4–6 Stability, blocking and work, Joule | `463f1e58706b072e48c8c09d43c732734b1070a5` |
| 7–8 Comparison, command line, records | `db52e9719b5829254f248744e31a11c527eb1825` |
| 9 Qualification, handoff | `a06b047e4ff7cca4bfa2aa3af61fc5c4830daabd` |

## Resume

```bash
git fetch origin claude/determined-newton-5cw9rq && git checkout claude/determined-newton-5cw9rq
python3.13 -m venv /tmp/lce && /tmp/lce/bin/pip install -r requirements-test.txt
cd experimental/lce && /tmp/lce/bin/python -m pytest -q tests
git diff a06b047e4ff7cca4bfa2aa3af61fc5c4830daabd -- .
```
