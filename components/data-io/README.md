# data-io
Archived source candidates: SP01, SP02, SP03. See [manifest](../../MANIFEST.json).

## INSTRUMENT-IO-01
`instrument-io.mjs` -> [`toolbox/kpa_instrument_io.mjs`](../../toolbox/kpa_instrument_io.mjs). Reads electrochemistry
instrument files: BioLogic EC-Lab binary `.mpr`, text exports (EC-Lab `.mpt`, Gamry `.DTA`, CH Instruments, Arbin,
Neware, Autolab NOVA, labelled tables, UTF-8 or Windows-1252, decimal commas) and `.xlsx` workbooks; finds time,
potential, current and cycle columns by header and converts to s, V, A; scan rate from the header or the time column;
splits CV files by scan rate and cycling files by discharge current; writes `.xlsx` and CSV with no library.

Ported from Thuan PHAM, electrochemical-analysis V3: the modules Dunn, Instr, Mpr and XLSXIO are copied unchanged
(VERBATIM blocks, checked by the test) and the wrappers follow the app's file reading (`decodeText`, `mprSheets`,
`tabOfSheet`, `instrDatasets`, `readFiles`). Used with the author's permission, confirmed to the repository owner; no
open-source license is asserted.

Tests: `tests/instrument-io.test.mjs` (Node, 110 checks; fix round 1), `tests/test_instrument_io_xlsx.py` (openpyxl and Chromium).
Limits: every test file is synthetic. The `.mpr` reader is checked only against files built to the layout it decodes;
check a real EC-Lab file before relying on it. Reading `.xlsx` needs `DOMParser` (browser, or pass `opts.DOMParser`).
