# Instructions for AI agents

1. Read MANIFEST.json and CATALOG.md first. Select a specific approved component by ID, never treat ARCHIVED/HOLD as production-ready. Pin the library commit and upstream commit.
2. Check local source blob identity (git rev-parse HEAD:<local path>), license, and all helper imports. Do not copy entire upstream files into a consumer app; the originals here are immutable reference material.
3. For each new component, create README (API and examples), SOURCE.json (upstream path/commit/lines and modifications), implementation, independent tests and limitations. Use synthetic data only in public fixtures.
4. Keep raw values, units, row identities, missing values and acquisition order. Separate view changes from numerical methods. No silent averaging, unsafe eval, silent fallback, or implicit refitting.
5. Tests must report environment, expected/actual, commands and limitations. Status transitions DISCOVERED -> ARCHIVED -> EXTRACTED -> TESTED -> VALIDATED -> READY require evidence and owner approval; HOLD blocks production. A smoke check does not imply scientific validation.
6. Do not publish private materials or unlicensed third-party code. Do not modify downstream application repositories unless separately authorized. No scheduled agent work or release actions without approval.
