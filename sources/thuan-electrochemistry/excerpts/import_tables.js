// Reference excerpt from electrochemical-analysis V3.html; Instr.parseRows, startOf; decodeText (num is a required source dependency).
// Transcribed from indexed passages; original file bytes unavailable.
function parseRows(rows, sheetName) {
    if (!rows || rows.length < 4) return null;
    if (/^(info|global|statistic|stat|summary|step|cycle|log|test information)/i.test(String(sheetName || '').trim())) return { skip: true };
    let first = -1;
    for (let k = 0; k < Math.min(rows.length, 300); k++) {
      const r = rows[k] || [], r2 = rows[k + 1] || [];
      if (r.filter(c => Number.isFinite(num(c))).length >= 2 && r2.filter(c => Number.isFinite(num(c))).length >= 2) { first = k; break; }
    }
    if (first < 1) return null;
    const header = (rows[first - 1] || []).map(c => (c === null || c === undefined ? '' : String(c).trim()));
    const data = rows.slice(first).filter(r => r && r.filter(c => Number.isFinite(num(c))).length >= 2);
    return { format: null, header, rows: data, units: null, meta: { sr: null, technique: '', start: null } };
}
function startOf(head) {
    let m = head.match(/Acquisition started on\s*:\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2}(?:[.,]\d+)?)/i);
    if (m) return Date.UTC(+m[3], +m[1] - 1, +m[2], +m[4], +m[5], 0) + parseFloat(m[6].replace(',', '.')) * 1000;
    const d = head.match(/^DATE\tLABEL\t(\d{1,2})\/(\d{1,2})\/(\d{4})/m), t = head.match(/^TIME\tLABEL\t(\d{1,2}):(\d{2}):(\d{2})/m);
    if (d && t) return Date.UTC(+d[3], +d[1] - 1, +d[2], +t[1], +t[2], +t[3]);
    return null;
}
async function decodeText(f) {
    const buf = await f.arrayBuffer();
    try { return new TextDecoder('utf-8', { fatal: true }).decode(buf); } catch (e) { return new TextDecoder('windows-1252').decode(buf); }
}
