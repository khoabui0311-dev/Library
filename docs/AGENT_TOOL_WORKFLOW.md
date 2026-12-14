# Library-first task workflow

Use the pinned Library commit (not an unreviewed moving main). From Library root:

```bash
python tools/get_tool.py --wp WP3
python tools/get_tool.py --id EIS-03 --verify
python tools/get_tool.py --id EIS-03 --bundle ./scratch/eis-reference
python tools/get_tool.py --id SP11 --verify
python tools/find_tool.py "peak"
```

The plan identifies exact source, modules, dependencies, candidate components, requirements and tests. Bundle exports only selected Thuan ESM modules and their internal dependencies, with provenance. It refuses to overwrite an existing directory and verifies hashes. For SciPlot IDs, use the source paths/ranges and existing components; no whole-app bundling. Bundles are reference code, not production release.

## Validation commands

```bash
node --test tests/thuan_modules.test.mjs
python -m pytest -q tests/test_electrochemistry_core.py tests/test_overlay.py tests/test_get_tool.py
```

Node 22.16.0: 22/22 original-module checks. Python 3.13.5/NumPy 2.3.5: 23/23 tests (18 numerical, 2 overlay, 3 resolver against a minimal manifest fixture with actual archived module bytes). XLSX writer also checked with openpyxl for a synthetic table. CLI manual probes confirmed WP filter, EIS dependency closure, module import from exported bundle, invalid ID, existing-directory refusal and hash tamper rejection. Module/code/test Git blob hashes matched the locally exercised files. No GitHub CI, real instrument file matrix, full browser DOM integration, production release, or independent reviewer certification.

## Important boundaries

Reference checks intentionally reproduce original bugs (unit conflict, missing interval integration, variable-current power and invalid FE). Do not use a passing reference behavior test as production acceptance. The independent KPA seeds reject or address those specific cases, but broader workflows still require validation. Record actual method conditions, units, dataset revision, numerical assumptions, warnings, and acceptance evidence. The owner has authorized reference publication, not a blanket commercial license. No third-party production integration or downstream app implementation is approved by this library update.
