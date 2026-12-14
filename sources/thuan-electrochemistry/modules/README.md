# Thuan V3 — extracted reference modules

14 importable ESM modules extracted from two immutable original HTML files. Six shared modules are identical byte-for-byte, so only one copy is maintained. Attribution: Thuan PHAM. Public reference publication authorized by project owner; production license/reuse and scientific approval are separate. No original equations changed. Only ESM imports and exports added (GCD → Dunn; Memb → Instr).

```js
import { Memb } from './Memb.mjs';
const {tree,error} = Memb.parseCircuit('R-p(R,C)');
if(error) throw Error(error);
const z = Memb.zCircuit(tree, {R1:5,R2:100,C1:1e-4}, 100);
// [real Z, imaginary Z] in ohms; fitCustom expects y = -imaginary Z.
```

[INDEX.json](INDEX.json) gives original ranges, checksums, dependencies, and 25 tool-group mappings. Use individual module imports, not the complete HTML. Node import smoke passed for all 14 in Node 22.16.0. DOM-dependent APIs (Charts.draw, XLSXIO.read) need a browser; not covered by import smoke. Module state ARCHIVED/EXTRACTED, all production HOLD until independent scientific validation and rights scope. Legacy excerpts are not authoritative. No UI, embedded fonts or application state extracted. Numerical routines may still have the original known limitations. Do not treat successful import as validation.
