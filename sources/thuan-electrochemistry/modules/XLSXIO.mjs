const XLSXIO = (() => {
  'use strict';
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
      t[n] = c >>> 0;
    }
    return t;
  })();
  function crc32(buf) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  async function inflateRaw(u8) {
    if (typeof DecompressionStream === 'undefined') throw new Error('This browser cannot read compressed .xlsx files. Use a recent Chrome, Edge, Firefox or Safari, or export the data as .txt/.csv.');
    const stream = new Blob([u8]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function unzip(buf) {
    const u8 = new Uint8Array(buf);
    const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    let eocd = -1;
    for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) {
      if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error('not a valid .xlsx workbook (an old .xls file? Save it as .xlsx or .txt)');
    const n = dv.getUint16(eocd + 10, true);
    let p = dv.getUint32(eocd + 16, true);
    const td = new TextDecoder();
    const files = {};
    for (let k = 0; k < n; k++) {
      if (dv.getUint32(p, true) !== 0x02014b50) break;
      const method = dv.getUint16(p + 10, true);
      const csize = dv.getUint32(p + 20, true);
      const nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true);
      const lho = dv.getUint32(p + 42, true);
      const name = td.decode(u8.subarray(p + 46, p + 46 + nl));
      files[name] = { method, csize, lho };
      p += 46 + nl + xl + cl;
    }
    async function read(name) {
      const f = files[name] || files[Object.keys(files).find(k => k.toLowerCase() === name.toLowerCase())];
      if (!f) return null;
      const q = f.lho;
      const start = q + 30 + dv.getUint16(q + 26, true) + dv.getUint16(q + 28, true);
      const data = u8.subarray(start, start + f.csize);
      if (f.method === 0) return data;
      if (f.method === 8) return inflateRaw(data);
      throw new Error('unsupported compression inside the workbook');
    }
    return { read, async text(name) { const d = await read(name); return d ? td.decode(d) : null; } };
  }
  const tags = (node, tag) => Array.from(node.getElementsByTagNameNS('*', tag));
  const parseXml = s => new DOMParser().parseFromString(s, 'application/xml');
  function colIndex(ref) {
    let n = 0;
    for (let i = 0; i < ref.length; i++) {
      const c = ref.charCodeAt(i);
      if (c >= 65 && c <= 90) n = n * 26 + (c - 64); else break;
    }
    return n - 1;
  }
  function parseSheet(xml, shared) {
    const doc = parseXml(xml);
    const rows = [];
    let ri = -1;
    for (const r of tags(doc, 'row')) {
      const ra = r.getAttribute('r');
      ri = ra ? parseInt(ra, 10) - 1 : ri + 1;
      const row = [];
      let ci = -1;
      for (const c of Array.from(r.children)) {
        if (c.localName !== 'c') continue;
        const ref = c.getAttribute('r');
        ci = ref ? colIndex(ref) : ci + 1;
        const t = c.getAttribute('t') || 'n';
        let val = null;
        if (t === 'inlineStr') {
          val = tags(c, 't').map(x => x.textContent).join('');
        } else {
          const v = tags(c, 'v')[0];
          if (v) {
            const s = v.textContent;
            if (t === 's') val = shared[+s] ?? null;
            else if (t === 'str' || t === 'e') val = s;
            else if (t === 'b') val = null;
            else { const x = parseFloat(s); val = Number.isFinite(x) ? x : s; }
          }
        }
        row[ci] = val;
      }
      for (let k = 0; k < row.length; k++) if (row[k] === undefined) row[k] = null;
      rows[ri] = row;
    }
    for (let k = 0; k < rows.length; k++) if (!rows[k]) rows[k] = [];
    return rows;
  }
  async function read(buf) {
    const z = await unzip(buf);
    let wbPath = 'xl/workbook.xml';
    const rootRels = await z.text('_rels/.rels');
    if (rootRels) {
      for (const r of tags(parseXml(rootRels), 'Relationship')) {
        if (/officeDocument$/.test(r.getAttribute('Type') || '')) wbPath = r.getAttribute('Target').replace(/^\//, '');
      }
    }
    const wbXml = await z.text(wbPath);
    if (!wbXml) throw new Error('workbook part missing');
    const wbDir = wbPath.includes('/') ? wbPath.slice(0, wbPath.lastIndexOf('/') + 1) : '';
    const rels = {};
    let ssTarget = null;
    const relText = await z.text(wbDir + '_rels/' + wbPath.slice(wbDir.length) + '.rels');
    if (relText) {
      for (const r of tags(parseXml(relText), 'Relationship')) {
        rels[r.getAttribute('Id')] = r.getAttribute('Target');
        if (/sharedStrings$/.test(r.getAttribute('Type') || '')) ssTarget = r.getAttribute('Target');
      }
    }
    const resolve = t => t.startsWith('/') ? t.slice(1) : wbDir + t;
    let shared = [];
    const sst = await z.text(ssTarget ? resolve(ssTarget) : wbDir + 'sharedStrings.xml');
    if (sst) {
      shared = tags(parseXml(sst), 'si').map(si =>
        tags(si, 't').filter(t => t.parentNode.localName !== 'rPh').map(t => t.textContent).join(''));
    }
    const out = [];
    const RNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
    for (const s of tags(parseXml(wbXml), 'sheet')) {
      const rid = s.getAttributeNS(RNS, 'id') || s.getAttribute('r:id');
      const target = rels[rid];
      if (!target) continue;
      const xml = await z.text(resolve(target));
      if (!xml) continue;
      out.push({ name: s.getAttribute('name'), rows: parseSheet(xml, shared) });
    }
    return out;
  }

  /* ---------- writer ---------- */
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  function colName(i) {
    let s = ''; i++;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  }
  function sheetXml(sh) {
    let o = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">';
    if (sh.freeze) o += `<sheetViews><sheetView workbookViewId="0"><pane ySplit="${sh.freeze}" topLeftCell="A${sh.freeze + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>`;
    if (sh.widths && sh.widths.length) o += '<cols>' + sh.widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join('') + '</cols>';
    o += '<sheetData>';
    const parts = [];
    sh.rows.forEach((row, r) => {
      let cells = '';
      const bold = sh.boldRows && sh.boldRows.includes(r) ? ' s="1"' : '';
      (row || []).forEach((v, c) => {
        if (v === null || v === undefined || v === '') return;
        const ref = colName(c) + (r + 1);
        if (typeof v === 'number') { if (Number.isFinite(v)) cells += `<c r="${ref}"${bold}><v>${v}</v></c>`; }
        else cells += `<c r="${ref}" t="inlineStr"${bold}><is><t xml:space="preserve">${esc(v)}</t></is></c>`;
      });
      parts.push(`<row r="${r + 1}">${cells}</row>`);
    });
    return o + parts.join('') + '</sheetData></worksheet>';
  }
  function zip(files, type) {
    const enc = new TextEncoder();
    const parts = [], central = [];
    let offset = 0;
    for (const f of files) {
      const name = enc.encode(f.name);
      const data = typeof f.data === 'string' ? enc.encode(f.data) : f.data;
      const crc = crc32(data);
      const lh = new Uint8Array(30 + name.length);
      const lv = new DataView(lh.buffer);
      lv.setUint32(0, 0x04034b50, true); lv.setUint16(4, 20, true); lv.setUint16(6, 0x0800, true);
      lv.setUint16(8, 0, true); lv.setUint16(10, 0, true); lv.setUint16(12, 0x21, true);
      lv.setUint32(14, crc, true); lv.setUint32(18, data.length, true); lv.setUint32(22, data.length, true);
      lv.setUint16(26, name.length, true); lv.setUint16(28, 0, true);
      lh.set(name, 30);
      parts.push(lh, data);
      const ch = new Uint8Array(46 + name.length);
      const cv = new DataView(ch.buffer);
      cv.setUint32(0, 0x02014b50, true); cv.setUint16(4, 20, true); cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true); cv.setUint16(10, 0, true); cv.setUint16(12, 0, true); cv.setUint16(14, 0x21, true);
      cv.setUint32(16, crc, true); cv.setUint32(20, data.length, true); cv.setUint32(24, data.length, true);
      cv.setUint16(28, name.length, true); cv.setUint32(42, offset, true);
      ch.set(name, 46);
      central.push(ch);
      offset += lh.length + data.length;
    }
    const cdSize = central.reduce((a, c) => a + c.length, 0);
    const end = new Uint8Array(22);
    const ev = new DataView(end.buffer);
    ev.setUint32(0, 0x06054b50, true); ev.setUint16(8, files.length, true); ev.setUint16(10, files.length, true);
    ev.setUint32(12, cdSize, true); ev.setUint32(16, offset, true);
    return new Blob([...parts, ...central, end], { type: type || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }
  function write(sheets) {
    const safe = (n, i) => (String(n).replace(/[\[\]:*?\/\\]/g, '_').slice(0, 31) || ('Sheet' + (i + 1)));
    const ct = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      + sheets.map((s, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')
      + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>';
    const rootRels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>';
    const wb = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
      + sheets.map((s, i) => `<sheet name="${esc(safe(s.name, i))}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('') + '</sheets></workbook>';
    const wbRels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + sheets.map((s, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')
      + `<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`;
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
    const files = [
      { name: '[Content_Types].xml', data: ct },
      { name: '_rels/.rels', data: rootRels },
      { name: 'xl/workbook.xml', data: wb },
      { name: 'xl/_rels/workbook.xml.rels', data: wbRels },
      { name: 'xl/styles.xml', data: styles },
      ...sheets.map((s, i) => ({ name: `xl/worksheets/sheet${i + 1}.xml`, data: sheetXml(s) })),
    ];
    return zip(files);
  }
  /* CSV of one sheet: sep ',' with decimal point, or ';' with decimal comma (French Excel) */
  function csv(sheet, sep) {
    const dec = sep === ';' ? ',' : '.';
    const cell = v => {
      if (v === null || v === undefined) return '';
      if (typeof v === 'number') return Number.isFinite(v) ? String(v).replace('.', dec) : '';
      const t = String(v);
      return /[",;\n\r]/.test(t) || t.includes(sep) ? '"' + t.replace(/"/g, '""') + '"' : t;
    };
    return '\ufeff' + sheet.rows.map(r => (r || []).map(cell).join(sep)).join('\r\n') + '\r\n';
  }
  return { read, write, zip, csv };
})();
export { XLSXIO };
