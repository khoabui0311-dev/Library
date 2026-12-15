# Reusable workflow recipes

Agents: use this index for explicit, reviewable component selection. These are engineering recipes, not validated scientific methods or production installation packages.

- `scientific-workspace`: shared graph renderer and interactions, workbook intake, reviewed OLS, result views and project checkpoint.
- `publication-bundle`: publication core, limited journal preflight and reproducible bundle.
- `line-format`: safe style transfer, versioned templates and presentation history.

From a pinned Library checkout:

```bash
python tools/get_component.py --id ANA-PROJECT-UI-01 --verify
python tools/get_component.py --recipe scientific-workspace --verify
python tools/get_component.py --recipe publication-bundle --verify
python tools/get_component.py --recipe line-format --verify
```

The resolver reports the manifest entries, source evidence paths, test paths and an inventory of selected files. With --verify, the working file content must match the Git blob at the checkout HEAD for every listed file. Without --verify, only local hashes are reported. This does not compare current files with all historical test evidence or authenticate upstream provenance. Read the recorded evidence and licensing restrictions, review actual imports, then run appropriate tests. The explicit recipe inventory is not an automatically resolved dependency closure, and listed test files can have additional fixtures/imports. The runtime list is descriptive, not a dependency lockfile.

Use the commands in INDEX.json as starting points. Test execution is separate; never claim a test passed because the resolver found it. No downstream modification or production approval is implied. Use the existing get_tool.py for archived source groups (SPxx, CV-xx, EIS-xx, PUBxx and related reference IDs).

## Evidence

Resolver tests: `python -m pytest -q tests/test_get_component.py` — 9 passed in 0.26 s on Python 3.13.5, using temporary real Git repositories. Source blob 70006eca489cd7eb7f6ee7e91181823e7ccafa47; test blob 06176e0692815bab90d90e4b0612dcf8cc28efe8. Both verified on GitHub. Tests cover pinned blob checks, direct ID, recipe selection, HOLD/unknown IDs, changed and missing files, symlinks, traversal and duplicate manifest IDs. The resolver is tested separately; recipe workflows must be qualified on their exact checkout. No full repository regression, dependency solver, automatic packaging, or independent review in this iteration.
