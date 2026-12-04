/* Ejecuta motor.py en el navegador con Pyodide, sin bloquear la página. */
const V = 'https://cdn.jsdelivr.net/pyodide/v0.29.1/full/';
importScripts(V + 'pyodide.js');
const aviso = (avance, texto) => postMessage({ avance, texto });
let py;
const listo = (async () => {
  aviso(0.08, 'Preparando el motor. La primera vez tarda cerca de medio minuto.');
  py = await loadPyodide({ indexURL: V });
  await py.loadPackage(['pandas', 'numpy', 'xgboost', 'scikit-learn', 'python-calamine', 'sqlite3']);
  for (const f of ['lector.py', 'predictor_service.py', 'motor.py']) {
    const r = await fetch('../' + f, { cache: 'no-cache' });
    if (!r.ok) throw new Error('Falta el archivo ' + f);
    py.FS.writeFile(f, await r.text());
  }
  await py.runPythonAsync('import motor');
})();
listo.catch(() => {});
onmessage = async ({ data: d }) => {
  try {
    await listo.catch(() => { throw new Error('No se pudo descargar el motor de cálculo. Revisa tu conexión y recarga la página.'); });
    const ruta = 'datos', m = py.pyimport('motor'), b = new Uint8Array(d.bytes);
    py.FS.writeFile(ruta, b);
    if (b[0] === 37 && b[1] === 80) { aviso(0.8, 'Abriendo el lector de PDF'); await py.loadPackage('pymupdf'); }
    postMessage({ id: d.id, ok: d.accion === 'leer' ? m.leer(ruta, d.dia, d.mapa) : m.calcular(ruta, d.h, d.dia, d.mapa, aviso) });
  } catch (e) {
    const t = String(e.message || e).trim().split('\n').pop();
    postMessage({ id: d.id, error: /^ValueError: /.test(t) ? t.slice(12) : e.type ? 'No se pudo calcular con este archivo. Revisa sus columnas.' : t });
  }
};
