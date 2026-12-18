// The recorded patches inside VERBATIM blocks (tools/kpa_patch.py): unpatch() puts the original lines back, so a
// verbatim test compares the block with sources/ byte for byte; patchIds() lists the patches of a text.
const RE = /^[ \t]*\/\* KPA PATCH (\S+) \{ \*\/\n[\s\S]*?^[ \t]*\/\* \} KPA PATCH \1 was: (.*) \*\/\n/gm;
export function unpatch(s) {
  return s.replace(RE, (_, id, was) => { const a = JSON.parse(was); return a.length ? a.join('\n') + '\n' : ''; });
}
export function patchIds(s) { return [...s.matchAll(RE)].map(m => m[1]); }
