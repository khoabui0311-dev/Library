# Checkpoint

Branch `claude/determined-newton-5cw9rq`, based on `a5b8d44fab4405d8740739d12459e3a679ffaa41`. The branch head is the commit that contains this file.

| CP | Status | Commit | Tests | Open |
|---|---|---|---|---|
| 0 Inventory | Done | `040d5114089fed10947ab6fab70aab93e9696a65` | `test_contract.py` | – |
| 1 Specification | Done, sources not opened | `040d5114089fed10947ab6fab70aab93e9696a65` | `test_contract.py` | Publisher sites are blocked here; read the cited originals |
| 2 Thermal actuation | Done | `1b7c1a3590bd737a0b9355c9848c5fcca61abd32` | `test_actuation_cycles.py` | Real ramps |
| 3 Cycles | Done | `1b7c1a3590bd737a0b9355c9848c5fcca61abd32` | `test_actuation_cycles.py` | – |
| 4 Stability, programming | Done | `463f1e58706b072e48c8c09d43c732734b1070a5` | `test_stability_mechanics.py` | – |
| 5 Blocking, work | Done | `463f1e58706b072e48c8c09d43c732734b1070a5` | `test_stability_mechanics.py` | Replace the path integral if #64 is accepted |
| 6 Joule | Done | `463f1e58706b072e48c8c09d43c732734b1070a5` | `test_electro.py` | AC supplies are refused |
| 7 Comparison | Done | `db52e9719b5829254f248744e31a11c527eb1825` | `test_cli_records.py` | Figures are previews; publication figures belong to the host |
| 8 Command line, records | Done | `db52e9719b5829254f248744e31a11c527eb1825` | `test_cli_records.py` | Not run on Windows |
| 9 Qualification, handoff | Self-checks done | This commit | [QUALIFICATION](docs/QUALIFICATION.md) | Independent review; real files |

The modules were built and tested together, then committed by checkpoint. The 107 tests were run on the complete tree, not on each intermediate commit.

## Resume

```bash
git fetch origin claude/determined-newton-5cw9rq && git checkout claude/determined-newton-5cw9rq
python3.13 -m venv /tmp/lce && /tmp/lce/bin/pip install -r requirements-test.txt
cd experimental/lce && /tmp/lce/bin/python -m pytest -q tests
```

## Next independent review

1. Definitions in [SPECIFICATION](docs/SPECIFICATION.md) against the original papers: reference lengths, transition fractions, output work, reference volume.
2. Recalculate `reference/expected.json` by hand or with another tool.
3. The owner's real files, listed in [QUALIFICATION](docs/QUALIFICATION.md).
4. The hot-row decision in [HOST-INTEGRATION](docs/HOST-INTEGRATION.md).
