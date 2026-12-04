/* Pide los cálculos al servidor de Python (app.py) o, si la página está en un
   hosting estático, ejecuta el mismo código de Python dentro del navegador. */
const Motor = (() => {
  const servidor = 'servidor' in document.documentElement.dataset;
  let obrero, ultimo, n = 0;
  const espera = new Map();

  function iniciar() {
    if (servidor || obrero) return;
    obrero = new Worker('static/obrero.js?v=2');
    obrero.onmessage = ({ data: d }) => {
      const e = espera.get(d.id) || [...espera.values()].pop();
      if (d.texto) { ultimo = d; return e?.avisar(d.avance, d.texto); }
      ultimo = null;
      espera.delete(d.id);
      d.error ? e?.no(new Error(d.error)) : e?.si(JSON.parse(d.ok));
    };
    obrero.onerror = () => caer('No se pudo iniciar el motor de cálculo. Revisa tu conexión a internet e inténtalo otra vez.');
  }
  function caer(texto) {
    obrero?.terminate(); obrero = null;
    espera.forEach((e) => e.no(new Error(texto))); espera.clear();
  }

  async function alServidor(accion, { archivo, h, dia, mapa }, avisar) {
    const f = new FormData();
    f.append('archivo', archivo);
    if (h) f.append('horizonte', h);
    if (dia != null) f.append('dia_primero', dia);
    if (mapa) f.append('mapa', mapa);
    const pasos = ['Leyendo el historial', 'Clasificando cada producto', 'Entrenando XGBoost', 'Proyectando los próximos meses'];
    let k = 0;
    const reloj = setInterval(() => { k = Math.min(k + 0.05, 0.92); avisar(k, pasos[Math.floor(k * 4)]); }, 160);
    try {
      const r = await fetch('api/' + accion, { method: 'POST', body: f }).catch(() => { throw new Error('El servidor no responde. Vuelve a abrir TextilERP.'); });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'No se pudo calcular con este archivo. Revisa sus columnas.');
      return d;
    } finally { clearInterval(reloj); }
  }

  async function pedir(accion, datos, avisar) {
    if (servidor) return alServidor(accion, datos, avisar);
    iniciar();
    const bytes = await datos.archivo.arrayBuffer(), id = ++n;
    return new Promise((si, no) => {
      espera.set(id, { si, no, avisar });
      if (ultimo) avisar(ultimo.avance, ultimo.texto); // el motor ya venía cargando
      obrero.postMessage({ id, accion, bytes, h: datos.h, dia: datos.dia, mapa: datos.mapa }, [bytes]);
    });
  }
  return { iniciar, pedir, servidor };
})();
