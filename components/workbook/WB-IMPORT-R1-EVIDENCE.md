# LIB-WB-IMPORT-R1 — receipt lineage correction evidence

Date: 2026-12-16. Owner-authorized isolated correction, tracking [Library #15](https://github.com/khoabui0311-dev/Library/issues/15). EIS independent finding [review](https://github.com/khoabui0311-dev/KPA-Electrochemistry/issues/5#issuecomment-7772091923), [development reproduction](https://github.com/khoabui0311-dev/KPA-Electrochemistry/issues/2#issuecomment-7772043689). Baseline Library main `35ff213f7d7b2909668317ab40aca596c0c3831c`; WB-IMPORT-01 `table_import.py` blob `d2d7f252cb30a3e2eb418625d9bb266e50497141`. Existing CORE R1 PR #13 separate paths/claim relinquished; owner authorized new exclusive branch `work/lib-wb-import-r1`. No production adoption, no changes to source license or manifest/roadmap, no merge/release.

## Defect and bounded correction

`_assemble` placed caller-owned mapping list and its dictionaries directly in the returned historical receipt, then computed `import_sha256`. A subsequent mapping edit could retrospectively change recorded units, labels or selected columns while preserving the previous snapshot and receipt hash. Caller edits after import must not change existing book/receipt semantics. A direct edit of a receipt itself still invalidates its digest; SHA-256 is integrity checking, not authentication or an immutable object type.

Final bounded correction: detach the mapping list and each five-field entry at the common `_assemble` boundary after the original key/index checks, then use that entry for both building columns and the receipt. The successful contract requires exact integer indices and nonempty string metadata; existing snapshot validation rejects other metadata. Avoid broad deepcopy of arbitrary invalid Python metadata. Earlier submitted candidate `4dce2065551a79990c870fdcde0045bb9675aaff` used deepcopy before validation: a Lock in the mapped unit field made both CSV and XLSX raise TypeError instead of the baseline ValueError ('Explicit column metadata required'). That candidate is superseded. No schema, parsing, unit rules, hash formula, bounds, graph/scientific engine, UI or storage changes. No caller-concurrent-mutation/thread atomicity guarantee added. Original raw bytes are still only hashed by this module; archival, EIS canonical role/unit/sign, per-record disposition/physical-line provenance, actual device adapters and rights remain separate open gates.

## Red → green verification

Python 3.12.16 Linux x86_64; NumPy 2.3.5, SciPy 1.17.0, openpyxl 3.1.5, Matplotlib 3.10.8 Agg, Pillow 13.0.0. pytest 9.0.2 installed into a temporary test-only directory (no repo dependency added). Executed a reconstructed dependency-complete targeted subset using authenticated connector, not an exact native full checkout. Checked 10 original file bytes by `git hash-object` against exact upstream blob identities before edits:

| Relative path | Git blob |
|---|---|
| components/workbook/table_import.py | d2d7f252cb30a3e2eb418625d9bb266e50497141 |
| components/workbook/workbook.py | 91b6e99015ecf8a2af470789b13761ebefb3b7c0 |
| components/electrochemistry/core.py | 76cef8994ccde2a466790bb08d866843e661e162 |
| components/workbook/linear_fit.py | 0ec8c5fbb6aa84035b8ef770b7a20061d71e917d |
| components/workbook/analysis_bridge.py | 9d1ac897de2d5a6c9bd04911607a1f96cb53d012 |
| components/graph-interaction/analysis_selection.py | 42f068e58065cc2229885fee360afa25c0126c98 |
| components/graph-interaction/figure_document.py | aee0cdf1254f1e170de9b5799fe9010d90615daf |
| components/graph-interaction/render_bridge.py | 665035d15a115a46b9cf48fd6c756f0a498cb966 |
| tests/test_import_fit.py | c860fff2f4e06d27334f030bfd0ecdad0874f488 |
| tests/test_workbook_bridge.py | df9da8c583529d256988c1391e3d18e951a34a5d |

From reconstructed root (with pytest 9.0.2 available, `MPLBACKEND=Agg`):

```sh
python -m unittest discover -s tests -p test_wb_import_receipt.py -v
python -m pytest -q tests/test_import_fit.py tests/test_workbook_bridge.py
python -m pytest -q tests/test_wb_import_receipt.py tests/test_import_fit.py tests/test_workbook_bridge.py
```

Three-way replay of the exact baseline, superseded candidate and final candidate (same 8 new tests plus 25 unchanged existing tests):

| Version | Receipt isolation (6) | Invalid metadata compatibility (2) | Existing regression (25) | Combined |
|---|---:|---:|---:|---:|
| Original baseline `35ff213` | 0/6 | 2/2 | 25/25 | 27 passed, 6 failed (1.82 s) |
| Superseded candidate `4dce206` | 6/6 | 0/2 | 25/25 | 31 passed, 2 failed (1.64 s) |
| Final candidate | 6/6 | 2/2 | 25/25 | 33 passed (1.53 s) |

Final stdlib unittest replay: 8/8 PASS (0.027 s). Both baseline and old-candidate source bytes independently matched their pinned Git blob hashes; all other source/test inputs are identical across the three reconstructed roots. No previous test modified or weakened. The six receipt tests use literal expected columns, source row IDs/order including duplicate 10 Hz, source SHA-256 and independently serialized canonical JSON digest. Test nested unit edit, append/replacement of mapping list, XLSX bounds mutation, two identical independent imports and editing one returned receipt without changing caller/other receipt or snapshots. The two negative cases require the baseline ValueError for uncopyable invalid metadata. No new runtime deps, no scientific solver replay changes. Existing 25 include CSV/XLSX behavior and original workbook/graph/OLS bridge/render tests. Counts only targeted suites, not native browser/desktop/full repository/release verification.

Independent review required on exact candidate, including original developer/reviewer repro and unchanged expected receipt structure/hashes, no unintended schema/API change. PM owns integration and readiness; defect correction alone does not close WP01B production transfer or EIS adapter gaps.
