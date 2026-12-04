/* Crea un .xlsx sin librerías. hojas = {nombre: [[celda, ...], ...]} */
function crearExcel(hojas) {
  const tabla = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n; });
  const crc = (b) => { let c = -1; for (const x of b) c = tabla[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
  const xml = (s) => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const celda = (v, s) => v == null || v === '' ? '<c/>' : typeof v === 'number' ? `<c s="${s || 2}"><v>${v}</v></c>` : `<c s="${s}" t="inlineStr"><is><t>${xml(v)}</t></is></c>`;
  const N = Object.keys(hojas), cab = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
  const P = 'http://schemas.openxmlformats.org/', ss = P + 'spreadsheetml/2006/main', rel = P + 'officeDocument/2006/relationships', pk = P + 'package/2006/';
  const A = {
    '[Content_Types].xml': `<Types xmlns="${pk}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${N.map((_, i) => `<Override PartName="/xl/worksheets/s${i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`,
    '_rels/.rels': `<Relationships xmlns="${pk}relationships"><Relationship Id="r" Type="${rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    'xl/workbook.xml': `<workbook xmlns="${ss}" xmlns:r="${rel}"><sheets>${N.map((n, i) => `<sheet name="${xml(n)}" sheetId="${i + 1}" r:id="r${i}"/>`).join('')}</sheets></workbook>`,
    'xl/_rels/workbook.xml.rels': `<Relationships xmlns="${pk}relationships"><Relationship Id="e" Type="${rel}/styles" Target="styles.xml"/>${N.map((_, i) => `<Relationship Id="r${i}" Type="${rel}/worksheet" Target="worksheets/s${i}.xml"/>`).join('')}</Relationships>`,
    'xl/styles.xml': `<styleSheet xmlns="${ss}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFC64A"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf numFmtId="3" applyNumberFormat="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`
  };
  N.forEach((n, i) => {
    const f = hojas[n], ancho = f[0].map((_, c) => Math.min(40, 3 + Math.max(...f.map((r) => String(r[c] ?? '').length))));
    A[`xl/worksheets/s${i}.xml`] = `<worksheet xmlns="${ss}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>${ancho.map((w, c) => `<col min="${c + 1}" max="${c + 1}" width="${w}" customWidth="1"/>`).join('')}</cols><sheetData>${f.map((r, k) => `<row>${r.map((v) => typeof v === 'number' && !Number.isInteger(v) ? `<c><v>${v}</v></c>` : celda(v, k ? 0 : 1)).join('')}</row>`).join('')}</sheetData></worksheet>`;
  });
  const partes = [], indice = [], u = (o, t) => { const b = new DataView(new ArrayBuffer(t.reduce((a, [n]) => a + n, 0))); let p = 0; for (const [n, v] of t) { n === 2 ? b.setUint16(p, v, true) : b.setUint32(p, v, true); p += n; } o.push(b.buffer); return p; };
  let pos = 0, dir = 0;
  for (const [n, t] of Object.entries(A)) {
    const nom = new TextEncoder().encode(n), b = new TextEncoder().encode(cab + t), comun = [[2, 20], [2, 2048], [2, 0], [2, 0], [2, 33], [4, crc(b)], [4, b.length], [4, b.length], [2, nom.length], [2, 0]];
    dir += u(indice, [[4, 0x02014b50], [2, 20], ...comun, [2, 0], [2, 0], [2, 0], [4, 0], [4, pos]]) + nom.length;
    indice.push(nom);
    pos += u(partes, [[4, 0x04034b50], ...comun]) + nom.length + b.length;
    partes.push(nom, b);
  }
  u(indice, [[4, 0x06054b50], [2, 0], [2, 0], [2, Object.keys(A).length], [2, Object.keys(A).length], [4, dir], [4, pos], [2, 0]]);
  return new Blob([...partes, ...indice], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
}
