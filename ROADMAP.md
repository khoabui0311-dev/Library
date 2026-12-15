# Roadmap

The library is independent of consumer projects. This plan is not authorization to modify any consumer repository or schedule agent work.

| ID | Scope | State | Exit criteria |
|---|---|---|---|
| LIB-00 | Source inventory & permission | PARTIAL | pinned source identity, reviewed license and redistribution rights |
| LIB-01 | Public upstream archive | PARTIAL | exact blob verification; curated snapshot and dependency inventory |
| LIB-02 | Component dependency closure | PLANNED | source symbols, helper deps, portable input/output contracts |
| LIB-03 | Graph geometry & interaction | PARTIAL | independent axis mapping, stable object identity, drag and coordinate tests; browser tests pending |
| LIB-04 | Data I/O & workbook utilities | PLANNED | locale, malformed input, raw row and multi-X/Y preservation |
| LIB-05 | Graph editor & style utilities | PLANNED | renderer adapter, hit tests, format transfer, no implicit solver |
| LIB-06 | Publication utilities | PLANNED | exact export dimensions, annotations, multi-panel and reproducibility |
| LIB-07 | Scientific methods | HOLD | method contracts, independent numerical oracles, validated uncertainty, domain policy |
| LIB-08 | Additional source intake | HOLD | rights, confidentiality, exact source and tests |
| LIB-09 | Versioned release | PLANNED | license, reproducible tests, examples, compatibility, release notes, consumer acceptance |

Prioritize isolated reusable utilities before application-specific UI. Avoid refactoring an entire upstream application into a framework. No automated assignment or CI dispatch is authorized here.

## Owner priority — 2026-12-15

**P0: interactive Figure Studio via Matplotlib renderer + JS hitboxes.** [Implementation and acceptance gates](research/FIGURE-STUDIO-P0.md) take precedence for Figure Studio over further journal presets and bundle enhancements. LIB-03/LIB-05 are the next implementation focus. Start GI-P0-01 and reuse SP09–SP21, GI-GEOMETRY-01 and GI-PICK-01. No consumer integration authorized; current status remains prototype/reference.
