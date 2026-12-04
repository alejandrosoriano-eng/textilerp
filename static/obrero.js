/* Ejecuta motor.py en el navegador con Pyodide, sin bloquear la página. */
const V = 'https://cdn.jsdelivr.net/pyodide/v0.29.1/full/';
importScripts(V + 'pyodide.js');
const aviso = (avance, texto) => postMessage({ avance, texto });
let py;
const listo = (async () => {
  aviso(0.08, 'Preparando el motor. La primera vez tarda cerca de medio minuto.');
  py = await loadPyodide({ indexURL: V });
  await py.loadPackage(['pandas', 'numpy', 'xgboost', 'scikit-learn', 'micropip']);
  aviso(0.6, 'Abriendo el lector de Excel');
  await py.runPythonAsync("import micropip\nawait micropip.install('openpyxl==3.1.5')");
  for (const f of ['predictor_service.py', 'motor.py']) {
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
    const ruta = 'datos.' + d.ext, m = py.pyimport('motor');
    py.FS.writeFile(ruta, new Uint8Array(d.bytes));
    postMessage({ id: d.id, ok: d.accion === 'leer' ? m.leer(ruta, d.dia) : m.calcular(ruta, d.h, d.dia, aviso) });
  } catch (e) {
    const t = String(e.message || e).trim().split('\n').pop();
    postMessage({ id: d.id, error: /^ValueError: /.test(t) ? t.slice(12) : e.type ? 'No se pudo calcular con este archivo. Revisa sus columnas.' : t });
  }
};
