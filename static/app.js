'use strict';
(async () => {
/* ---------- utilidades ---------- */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const n = (v) => v == null ? 's/d' : Math.round(v).toLocaleString('en-US');
const pct = (v) => v == null ? 's/d' : v.toFixed(1) + ' %';
const suma = (a) => a.reduce((x, y) => x + (y || 0), 0);
const M = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const May = (s) => s[0].toUpperCase() + s.slice(1), mes = (f) => M[f.slice(5) - 1], anio = (f) => f.slice(0, 4), conAnio = (f) => `${mes(f)} de ${anio(f)}`;
const tramo = (a, z) => a === z ? `en ${mes(a)}` : anio(a) === anio(z) ? `de ${mes(a)} a ${mes(z)}` : `de ${conAnio(a)} a ${conAnio(z)}`;
const lista = (a) => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' y ' + a.at(-1);
const TINTES = ['#c4184a', '#1d2c6b', '#1f6b4a', '#6a2c86', '#8a3d00', '#2b0f1c'];
const MODELO = { 'ML Global (XGBoost)': 'XGBoost', 'Naïve Simple': 'Repetir el último mes', 'Promedio Móvil (3M)': 'Promedio de 3 meses', 'Naïve Estacional (t-12)': 'Mismo mes del año anterior' };
/* patrón: singular, plural, explicación, color, borde, consejo */
const PATRON = {
  'Suave (Regular)': ['regular', 'regulares', 'Pronóstico más confiable.', '#1d2c6b', '#1d2c6b', 'Se vende de forma regular, así que el pronóstico es más confiable.'],
  'Errática': ['errático', 'erráticos', 'Sus cantidades cambian mucho.', '#c4184a', '#c4184a', 'Sus ventas cambian mucho de un mes a otro. Confirma con tus clientes antes de comprar tela.'],
  'Intermitente': ['intermitente', 'intermitentes', 'Con meses sin ventas.', '#ffc64a', '#2b0f1c', 'Tiene meses sin ventas. Produce solo con pedidos confirmados.'],
  'Irregular (Lumpy)': ['irregular', 'irregulares', 'Con pocas ventas y muy distintas entre sí.', '#ffffff', '#2b0f1c', 'Se vende pocas veces y en cantidades muy distintas. Produce solo con pedidos confirmados.']
};
const VARIABLE = { Mes: 'Mes del año', Trimestre: 'Trimestre', Mes_sin: 'Temporada (seno)', Mes_cos: 'Temporada (coseno)', Empresa_Cod: 'Empresa', SKU_Cod: 'Producto', Familia_Cod: 'Familia de producto', MA3: 'Promedio de 3 meses', MA6: 'Promedio de 6 meses', STD6: 'Variación en 6 meses', Ratio_Estacional: 'Fuerza de la temporada', Antiguedad: 'Tiempo en el mercado' };
const variable = (v) => VARIABLE[v] || v.replace(/^Lag(\d+)$/, (_, k) => `Venta de hace ${k} ${k === '1' ? 'mes' : 'meses'}`);

/* ---------- datos ---------- */
let D, archivo = '', E, emp = '', prod, busca = '';
function usar(d, nombre) {
  D = d; archivo = nombre; emp = ''; busca = '';
  const venta = (e) => suma(D.skus.filter((s) => s.emp === e).map((s) => suma(s.hist)));
  E = [...new Set(D.skus.map((s) => s.emp))].sort((a, b) => venta(b) - venta(a));
  prod = [...D.skus].sort((a, b) => suma(b.fut) - suma(a.fut))[0];
}
const tinte = (e) => TINTES[E.indexOf(e) % TINTES.length];
const elegidos = () => D.skus.filter((s) => !emp || s.emp === emp);
const deEmpresa = (e) => D.skus.filter((s) => s.emp === e);
const enMes = (ss, i) => suma(ss.map((s) => i < D.meses.length ? s.hist[i] : s.fut[i - D.meses.length]));
const rango = () => tramo(D.futuro[0], D.futuro.at(-1));
const ejemplo = async () => usar(await (await fetch('static/ejemplo.json')).json(), '');
const guardado = () => { try { return JSON.parse(localStorage.textilerp); } catch { return null; } };

/* ---------- control deslizante (menú, filtros y opciones) ---------- */
const desliza = (ops, valor, etiqueta, clase = '') => `<div class="desliza filtro ${clase}" role="group" aria-label="${etiqueta}">${ops.map(([v, t]) => `<button type="button" value="${esc(v)}" aria-pressed="${String(v) === String(valor)}">${esc(t)}</button>`).join('')}<i></i></div>`;
const filtroEmp = (clase) => E.length > 1 ? desliza([['', E.length > 2 ? 'Todas' : 'Ambas'], ...E.map((e) => [e, e])], emp, 'Empresa', clase) : '';
function acomodar() {
  $$('.desliza').forEach((d) => {
    const b = $('[aria-current],[aria-pressed=true]', d), i = $('i', d);
    i.style.width = (b ? b.offsetWidth : 0) + 'px';
    if (b) i.style.transform = `translate(${b.offsetLeft}px,${b.offsetTop}px)`;
  });
}

/* ---------- pantallas: html() dibuja, lista() conecta, filtrar() aplica la empresa ---------- */
const V = {
  resumen: {
    html() {
      const todos = [...D.meses, ...D.futuro], ult = anio(D.meses.at(-1)), desde = todos.findIndex((f) => +anio(f) >= ult - 2);
      const visto = todos.map((f, i) => [f, i]).slice(desde), anios = [...new Set(visto.map(([f]) => anio(f)))];
      const tope = Math.max(1, ...visto.map(([, i]) => enMes(D.skus, i))), p = 10 ** Math.floor(Math.log10(tope));
      const paso = [0.5, 1, 2, 2.5, 5].map((k) => k * p).find((k) => tope / k < 4.5), px = this.px = 285 / tope;
      const ejes = [1, 2, 3, 4].filter((k) => k * paso <= tope).map((k) => `<hr style="bottom:${40 + k * paso * px}px"><small aria-hidden="true" style="bottom:${18 + k * paso * px}px">${n(k * paso)}</small>`);
      const columna = ([f, i]) => `<button type="button" class="mes" data-i="${i}" tabindex="-1">${[...E].reverse().map((e) => `<span class="${i < D.meses.length ? 'tela' : 'hilos'}" data-e="${esc(e)}" style="--c:${tinte(e)};--d:${i - desde};height:0"></span>`).join('')}</button>`;
      return `<div class="maiz"><section class="ancho hero"><div class="alto"><div><h1></h1><p id="cambio"></p></div>${filtroEmp()}</div>
      <div class="lectura" aria-live="polite"></div>
      <div class="telar">${ejes.join('')}<div class="anios">${anios.map((a) => { const g = visto.filter(([f]) => anio(f) === a); return `<div class="anio ${a < ult ? 'antes' : ''}" style="--n:${g.length}"><div>${g.map(columna).join('')}</div><b>${a}</b></div>`; }).join('')}</div></div></section></div>
      <section class="ancho sec"><h2>Qué preparar cada mes</h2><div class="rejilla" id="meses"></div><p style="margin-top:44px"><a class="boton rojo" href="#productos">Ver pronóstico por producto</a></p></section>`;
    },
    lista() {
      const t = $('.telar');
      this.sel = D.meses.length;
      const ver = t.onpointerover = t.onclick = (e) => { const b = e.target.closest('.mes'); if (b && +b.dataset.i !== this.sel) this.leer(+b.dataset.i); };
      t.addEventListener('focusin', ver);
      t.onkeydown = (e) => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key], b = d && $(`.mes[data-i="${this.sel + d}"]`); if (b?.offsetWidth) { e.preventDefault(); b.focus(); } };
      t.offsetHeight; // fija la altura cero para que las columnas se tejan al entrar
      this.filtrar();
      setTimeout(() => $$('.mes span').forEach((s) => s.style.setProperty('--d', 0)), 1300);
    },
    leer(i) {
      this.sel = i;
      const f = [...D.meses, ...D.futuro][i];
      $$('.mes').forEach((b) => { const s = +b.dataset.i === i; b.setAttribute('aria-pressed', s); b.tabIndex = s ? 0 : -1; });
      $('.lectura').innerHTML = `<strong>${May(mes(f))} ${anio(f)}${i < D.meses.length ? '' : ', pronóstico'}</strong>` + E.filter((e) => !emp || e === emp).map((e) => `<span><i style="--c:${tinte(e)}"></i>${esc(e)} <b>${n(enMes(deEmpresa(e), i))}</b></span>`).join('');
    },
    filtrar() {
      const ss = elegidos(), total = suma(ss.map((s) => suma(s.fut))), L = D.meses.length;
      const antes = D.futuro.map((f) => D.meses.indexOf(anio(f) - 1 + f.slice(4))), base = antes.every((i) => i >= 0) ? suma(antes.map((i) => enMes(ss, i))) : 0;
      const dif = base ? 100 * (total / base - 1) : 0;
      $('h1').textContent = `Se venderán ${n(total)} unidades ${rango()}`;
      $('#cambio').textContent = `Pronóstico para ${anio(D.futuro[0])}` + (base ? `, ${pct(Math.abs(dif))} ${dif < 0 ? 'menos' : 'más'} que en el mismo periodo del año anterior.` : '.');
      $$('.mes').forEach((b) => {
        const i = +b.dataset.i, f = [...D.meses, ...D.futuro][i];
        $$('span', b).forEach((s) => { const e = s.dataset.e; s.style.height = (emp && e !== emp ? 0 : enMes(deEmpresa(e), i) * this.px) + 'px'; });
        b.setAttribute('aria-label', `${conAnio(f)}${i < L ? '' : ', pronóstico'}: ${n(enMes(ss, i))} unidades`);
      });
      this.leer(this.sel);
      $('#meses').innerHTML = D.futuro.map((f, i) => {
        const top = [...ss].sort((a, b) => b.fut[i] - a.fut[i]).slice(0, 3).filter((s) => s.fut[i]).map((s) => esc(s.desc.toLowerCase()));
        const pico = D.futuro.length > 1 ? E.filter((e) => { const x = D.futuro.map((_, j) => enMes(deEmpresa(e), L + j)); return (!emp || e === emp) && x.indexOf(Math.max(...x)) === i; }) : [];
        return `<article><h3>${May(mes(f))}</h3><strong class="cifra">${n(enMes(ss, L + i))}</strong><p>${top.length ? `Lo que más saldrá: ${lista(top)}.` : 'No se esperan ventas.'}${pico.length ? ` Es el mes más fuerte de ${esc(lista(pico))}.` : ''}</p></article>`;
      }).join('');
    }
  },

  productos: {
    html: () => `<div class="maiz"><div class="ancho hero" style="padding-bottom:34px"><div class="alto"><div><h1>Cuánto preparar de cada producto</h1><p>Unidades previstas ${rango()}.</p></div><div class="fila"><button type="button" class="boton" id="excel">Descargar Excel</button><button type="button" class="boton" id="pdf">Guardar PDF</button></div></div></div></div>
      <div class="ancho dos"><section class="ficha" aria-live="polite"></section><section class="lista"><div class="fila"><label><span>Buscar producto</span><input type="search" placeholder="Nombre o SKU" value="${esc(busca)}"></label>${filtroEmp('claro')}</div>
      <div class="titulos"><span>Producto</span>${V.productos.cols().map((f) => `<span class="num m">${May(mes(f).slice(0, 3))}</span>`).join('')}<span class="num t">Total</span></div><div class="rollo"></div></section></div>`,
    cols: () => D.futuro.length <= 4 ? D.futuro : [],
    lista() {
      const r = $('.rollo');
      $('#excel').onclick = excel;
      $('#pdf').onclick = () => print();
      $('input[type=search]').oninput = (e) => { busca = e.target.value; this.filtrar(); };
      r.onclick = (e) => {
        const b = e.target.closest('.prod'); if (!b) return;
        prod = D.skus[b.dataset.k];
        $$('.prod').forEach((x) => x.setAttribute('aria-pressed', x === b));
        this.ficha();
        if (innerWidth <= 900) $('.ficha').scrollIntoView({ behavior: 'smooth' });
      };
      this.filtrar(); this.ficha();
      const b = $('.prod[aria-pressed=true]');
      if (b) r.scrollTop = b.offsetTop - r.offsetTop - 130;
    },
    filtrar() {
      const q = busca.trim().toLowerCase(), r = elegidos().filter((s) => (s.desc + ' ' + s.sku).toLowerCase().includes(q)).sort((a, b) => suma(b.fut) - suma(a.fut));
      $('.rollo').innerHTML = r.map((s) => `<button type="button" class="prod" data-k="${D.skus.indexOf(s)}" aria-pressed="${s === prod}"><i style="--c:${tinte(s.emp)}"></i><span><b>${esc(s.desc)}</b><small>${esc(s.sku)}</small></span>${this.cols().map((_, i) => `<span class="num m">${n(s.fut[i])}</span>`).join('')}<span class="num t">${n(suma(s.fut))}</span></button>`).join('') || `<p style="padding:24px 16px">Ningún producto coincide. Prueba con otro nombre${emp ? ' o elige otra empresa' : ''}.</p>`;
    },
    ficha() {
      const f = $('.ficha'), hist = prod.hist.slice(-12), v = [...hist, ...prod.fut], x = [...D.meses.slice(-12), ...D.futuro], tope = Math.max(1, ...v), h = hist.length;
      if (!f.firstChild) f.innerHTML = `<h2></h2><p id="de"></p><p class="total"><strong class="cifra"></strong><span>unidades previstas</span></p><div class="barras">${v.map((_, i) => `<span class="${i < h ? 'tela' : 'hilos'}" style="height:0"></span>`).join('')}</div><div class="pie"><span>Desde ${conAnio(x[0])}</span><span>Pronóstico</span></div><dl class="porMes"></dl><p id="consejo"></p>`;
      f.offsetHeight;
      $('h2', f).textContent = prod.desc;
      $('#de').textContent = prod.emp + ', ' + prod.sku;
      $('.cifra', f).textContent = n(suma(prod.fut));
      $$('.barras span', f).forEach((b, i) => { b.style.cssText = `--c:${tinte(prod.emp)};height:${(v[i] || 0) / tope * 100}%`; b.title = `${May(conAnio(x[i]))}${i < h ? '' : ', pronóstico'}: ${n(v[i])}`; });
      $('.porMes').innerHTML = D.futuro.map((m, i) => `<div><dt>${May(mes(m))}</dt><dd>${n(prod.fut[i])}</dd></div>`).join('');
      $('#consejo').textContent = PATRON[prod.patron][5];
    }
  },

  precision: {
    html() {
      const g = D.metricas[''], x = g[0], campo = x.MASE == null ? 'WAPE (%)' : 'MASE', r = [...g].sort((a, b) => a[campo] - b[campo]), tope = Math.max(...r.map((m) => m[campo])) || 1;
      const s = D.split, plazo = tramo(s.test_inicio, s.test_fin) + (anio(s.test_inicio) === anio(s.test_fin) ? ' de ' + anio(s.test_fin) : '');
      const grupos = Object.entries(PATRON).map(([p, t]) => [t, D.skus.filter((k) => k.patron === p)]).filter(([, k]) => k.length), reg = D.skus.filter((k) => k.patron.startsWith('Suave')).length;
      const pares = D.skus.flatMap((k) => k.prueba || []), prueba = [...new Set(pares.map((p) => p[0]))].map((f) => { const q = pares.filter((p) => p[0] === f); return [f, suma(q.map((p) => p[1])), suma(q.map((p) => p[2]))]; }), alto = Math.max(1, ...prueba.flatMap((d) => d.slice(1)));
      const cols = Object.keys(x).filter((c) => c !== 'Modelo' && g.every((m) => m[c] != null));
      const fiar = (w) => w < 25 ? 'Puedes usarlo como base para comprar.' : w < 40 ? 'Revísalo con el planificador antes de comprar.' : 'No compres solo con este pronóstico.';
      const tabla = (titulo, cab, filas) => `<details><summary>${titulo}</summary><div class="tabla"><table><tr>${cab.map((c, i) => `<th${i > cab.num ? ' class="num"' : ''}>${c}</th>`).join('')}</tr>${filas.map((f) => `<tr>${f.map((c, i) => `<td${i > cab.num ? ' class="num"' : ''}>${esc(c)}</td>`).join('')}</tr>`).join('')}</table></div></details>`;
      const cab = (num, ...c) => Object.assign(c, { num });
      return `<div class="maiz"><section class="ancho hero" style="padding-bottom:52px"><h1 style="max-width:18em">${r[0] === x ? 'XGBoost se equivoca menos que los otros tres métodos' : `${MODELO[r[0].Modelo]} se equivoca menos que XGBoost`}</h1>
      <p style="margin:14px 0 30px;max-width:62ch">${campo === 'MASE' ? 'Error escalado (MASE)' : 'Error sobre lo vendido (WAPE)'} al pronosticar ${plazo} sin ver las ventas reales. Menos es mejor.</p>
      ${r.map((m) => `<div class="metodo"><b>${MODELO[m.Modelo]}</b><span><i class="tela" style="--c:${TINTES[m === x ? 0 : 1]};width:${80 * m[campo] / tope}%"></i><strong class="cifra">${m[campo].toFixed(campo === 'MASE' ? 2 : 1)}</strong></span></div>`).join('')}</section></div>
      <section class="ancho sec"><h2>Cuánto confiar en cada empresa</h2><div class="rejilla">${E.map((e) => { const w = D.metricas[e][0]['WAPE (%)']; return `<article><h3>${esc(e)}</h3><strong class="cifra">${w > 100 ? 'Más de 100' : Math.round(w)} de cada 100</strong><p>unidades vendidas es lo que se desvía el pronóstico (WAPE de ${pct(w)}). ${fiar(w)}</p></article>`; }).join('')}</div></section>
      ${prueba.length ? `<section class="ancho sec"><h2>Lo que se vendió y lo que se había previsto</h2><div class="rejilla ${prueba.length > 4 ? 'chica' : ''}">${prueba.map(([f, a, b]) => `<article><div class="par" aria-hidden="true"><span class="tela" style="--c:${TINTES[1]};height:${100 * a / alto}%"></span><span class="hilos" style="--c:${TINTES[0]};height:${100 * b / alto}%"></span></div><h3>${May(mes(f))}</h3><p>Vendido: <b>${n(a)}</b><br>Previsto: <b>${n(b)}</b></p></article>`).join('')}</div></section>` : ''}
      <section class="ancho sec"><h2>${reg} de ${D.skus.length} productos se venden de forma regular</h2><div class="colcha">${grupos.flatMap(([t, ss]) => ss.map((k) => `<button type="button" data-k="${D.skus.indexOf(k)}" title="${esc(k.desc)}" aria-label="${esc(k.desc)}, ${t[0]}" style="--c:${t[3]};--b:${t[4]}"></button>`)).join('')}</div>
      <p class="ley">${grupos.map(([t, k]) => `<span><strong>${k.length} ${t[k.length > 1 ? 1 : 0]}.</strong> ${t[2]}</span>`).join('')}</p></section>
      <section class="ancho sec">${cols.length > 1 ? tabla('Todas las métricas', cab(0, 'Método', ...cols), g.map((m) => [MODELO[m.Modelo], ...cols.map((c) => m[c])])) : ''}
      ${D.importancia ? tabla('En qué se fija el modelo', cab(0, 'Dato', 'Peso'), D.importancia.map(([v, p]) => [variable(v), pct(100 * p)])) : ''}
      ${D.atipicos.length ? tabla(`Ventas fuera de lo normal (${D.atipicos.length})`, cab(1, 'Producto', 'Mes', 'Vendió', 'Lo habitual'), D.atipicos.map((a) => [a.Descripcion === 'Sin descripción' ? a.SKU : `${a.Descripcion} (${a.SKU})`, conAnio(a.Fecha), n(a.Demanda), n(a.Mediana_SKU)])) : ''}</section>`;
    },
    lista() { $('.colcha').onclick = (e) => { const b = e.target.closest('button'); if (b) { prod = D.skus[b.dataset.k]; emp = ''; busca = ''; location.hash = 'productos'; } }; }
  },

  cargar: {
    html: () => `<div class="maiz carga"><div class="ancho">${PASO[carga.paso]()}</div></div>`,
    lista() {
      Motor.iniciar(); // se adelanta mientras la persona busca su archivo
      const s = $('.suelta'), c = $('#calcular');
      if (s) {
        $('input', s).onchange = (e) => e.target.files[0] && leer(e.target.files[0]);
        s.ondragover = (e) => { e.preventDefault(); s.classList.add('encima'); };
        s.ondragleave = () => s.classList.remove('encima');
        s.ondrop = (e) => { e.preventDefault(); s.classList.remove('encima'); if (e.dataTransfer.files[0]) leer(e.dataTransfer.files[0]); };
        $('#plantilla').onclick = () => bajar('plantilla_ventas.xlsx', crearExcel({ Ventas: [['Empresa', 'SKU', 'Fecha', 'Demanda', 'Descripcion'], ['Mi empresa', 'POL-01', '2025-01-01', 120, 'Polo básico'], ['Mi empresa', 'POL-01', '2025-02-01', 135, 'Polo básico']] }));
        $('#probar').onclick = async () => leer(new File([await (await fetch('static/ventas_ejemplo.xlsx')).blob()], 'ventas_ejemplo.xlsx'));
      }
      if (c) c.onclick = calcular;
      const f = $('#columnas');
      if (f) f.onsubmit = (e) => { e.preventDefault(); leer(carga.archivo, undefined, JSON.stringify(Object.fromEntries([...new FormData(f)].map(([k, v]) => [k, v === '' ? null : +v])))); };
      $$('[data-otro]').forEach((b) => { b.onclick = () => paso('elegir'); });
    }
  }
};

/* ---------- cargar ventas ---------- */
const carga = { paso: 'elegir', h: 3 };
const tejido = (clase) => `<div class="tejido" aria-hidden="true">${Array.from({ length: 18 }, (_, i) => `<i class="${clase}" style="--c:${['#c4184a', '#c4184a', '#1d2c6b', '#c4184a', '#2b0f1c', '#1d2c6b'][i % 6]}"></i>`).join('')}</div>`;
const columnas = (r) => `<form id="columnas"><div class="rejilla">${[['Fecha', 'Fecha'], ['Demanda', 'Cantidad vendida'], ['SKU', 'Producto'], ['Empresa', 'Empresa']].map(([k, t]) => `<label><b>${t}</b><select name="${k}">${k === 'SKU' || k === 'Empresa' || r.mapa[k] == null ? `<option value="">${k === 'SKU' || k === 'Empresa' ? 'No hay' : 'Elige una columna'}</option>` : ''}${r.columnas.map((c, i) => `<option value="${i}"${r.mapa[k] === i ? ' selected' : ''}>${esc(c.nombre)}${c.ejemplo ? ` (${esc(c.ejemplo)})` : ''}</option>`).join('')}</select></label>`).join('')}</div><button class="boton">Usar estas columnas</button></form>`;
const PASO = {
  elegir: () => `<h1>Trae tus ventas y te decimos cuánto producir</h1>${carga.error ? `<p class="ojo" role="alert">${esc(carga.error)}</p>` : ''}
    <label class="suelta"><input type="file"><svg aria-hidden="true" width="64" height="64" viewBox="0 0 64 64" fill="none" stroke="#a3123a" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path d="M32 44V10M18 24l14-14 14 14M8 44v10h48V44"/></svg><b>Arrastra tu archivo aquí</b><span>o toca para elegirlo. Excel, CSV, PDF, Word, SQL, JSON y otros.</span></label>
    <p>Solo necesita una tabla con fechas y cantidades vendidas, en el orden que sea.${Motor.servidor ? '' : ' Se procesa en este equipo y no se envía a ningún servidor.'}</p>
    <p class="fila" style="margin-top:22px"><button type="button" class="boton" id="plantilla">Descargar plantilla</button><button type="button" class="boton" id="probar">Probar con un archivo de ejemplo</button></p>`,
  revisar() {
    const r = carga.datos, avisos = [];
    if (r.pregunta) return `<h1>¿Qué columna es cada dato?</h1><div class="hoja"><p class="ojo">${esc(r.pregunta)}</p>${columnas(r)}</div><p class="fila"><button type="button" class="boton" data-otro>Elegir otro archivo</button></p>`;
    const de = (k, uno, varios) => { if (k) avisos.push(k === 1 ? uno : n(k) + ' ' + varios); };
    de(r.filas_descartadas, 'Una fila no se usará porque le falta la empresa, el SKU o una fecha válida.', 'filas no se usarán porque les falta la empresa, el SKU o una fecha válida.');
    de(r.cantidades_invalidas, 'Una cantidad no es un número y se contará como cero.', 'cantidades no son números y se contarán como cero.');
    de(r.meses_completados_cero, 'Un mes sin registro se contará como venta cero.', 'meses sin registro se contarán como venta cero.');
    if (r.meses < 24) avisos.push('Con menos de 24 meses de historia el pronóstico es poco confiable.');
    const [a, b] = (r.fecha_ambigua || '').split(/\D/), dia = (d, m) => `${+d} de ${M[m - 1]}`;
    return `<h1>¿Leímos bien tus ventas?</h1><div class="hoja">${avisos.length ? `<p class="ojo">${avisos.join('<br>')}</p>` : ''}
    <div class="rejilla">${r.empresas.map((e, i) => `<div><b>${esc(e.nombre)}</b><strong class="cifra" style="--c:${TINTES[i % 6]}">${n(e.unidades)}</strong>unidades en ${e.skus} ${e.skus === 1 ? 'producto' : 'productos'}</div>`).join('')}
    <div><b>Historia</b><strong class="cifra">${r.meses} meses</strong>de ${conAnio(r.fecha_inicio)} a ${conAnio(r.fecha_fin)}</div></div>
    <div class="fila" style="gap:28px 56px">${r.fecha_ambigua ? `<fieldset id="dia"><legend>La fecha ${esc(r.fecha_ambigua)} es</legend>${desliza([[true, dia(a, b)], [false, dia(b, a)]], r.dia_primero, 'Orden de la fecha')}</fieldset>` : ''}
    <fieldset id="h"><legend>Meses a pronosticar</legend>${desliza([1, 2, 3, 4, 6, 12].map((k) => [k, k]), carga.h, 'Meses a pronosticar')}</fieldset></div>
    ${r.columnas.length ? `<details class="cols"${r.duda ? ' open' : ''}><summary>${r.duda ? 'Revisa las columnas que usamos' : 'Columnas que usamos'}</summary>${columnas(r)}</details>` : ''}</div>
    <p class="fila"><button type="button" class="boton azul" id="calcular">Calcular pronóstico</button><button type="button" class="boton" data-otro>Elegir otro archivo</button></p>`;
  },
  tejer: () => `<h1>${carga.titulo}</h1>${tejido('')}<p id="paso" role="status">Empezando</p>`,
  listo: () => `<h1>Tu pronóstico está listo</h1>${tejido('si')}<p id="paso" role="status">Se calcularon ${D.skus.length} productos.</p><p class="fila" style="margin-top:22px"><a class="boton azul" href="#resumen">Ver el pronóstico</a><button type="button" class="boton" data-otro>Cargar otro archivo</button></p>`
};
function paso(p, extra) {
  Object.assign(carga, { error: '' }, extra, { paso: p });
  if (ruta() === 'cargar') pintar(p === 'listo' ? 0 : p === 'elegir' ? -1 : 1);
}
const avance = (p, t) => { $$('.tejido i').forEach((i, k) => i.classList.toggle('si', k < p * 18)); const x = $('#paso'); if (x) x.textContent = t; };
async function leer(f, dia, mapa) {
  paso('tejer', { archivo: f, dia, mapa, titulo: 'Leyendo tu archivo' });
  try { paso('revisar', { datos: await Motor.pedir('leer', { archivo: f, dia, mapa }, avance) }); } catch (e) { paso('elegir', { error: e.message }); }
}
async function calcular() {
  paso('tejer', { titulo: 'Tejiendo tu pronóstico' });
  try {
    const { archivo: f, h, dia, mapa } = carga;
    usar(await Motor.pedir('calcular', { archivo: f, h, dia, mapa }, avance), f.name);
    try { localStorage.textilerp = JSON.stringify({ D, archivo }); } catch { /* sin espacio: solo se pierde al recargar */ }
    if (ruta() === 'cargar') return paso('listo');
    carga.paso = 'elegir'; pintar(0); avisar('Tu pronóstico está listo');
  } catch (e) { paso('elegir', { error: e.message }); }
}

/* ---------- descargas ---------- */
function bajar(nombre, blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = nombre; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }
let reloj;
function avisar(t) { const a = $('#aviso'); a.textContent = t; a.classList.add('si'); clearTimeout(reloj); reloj = setTimeout(() => a.classList.remove('si'), 2800); }
const orden = () => [...D.skus].sort((a, b) => E.indexOf(a.emp) - E.indexOf(b.emp) || suma(b.fut) - suma(a.fut));
function excel() {
  const ss = orden(), g = D.metricas[''], cols = Object.keys(g[0]);
  const hojas = {
    Pronostico: [['Empresa', 'SKU', 'Producto', ...D.futuro, 'Total'], ...ss.map((s) => [s.emp, s.sku, s.desc, ...s.fut, suma(s.fut)])],
    Metodos: [cols, ...g.map((m) => cols.map((c) => m[c]))],
    Patrones: [['Empresa', 'SKU', 'Producto', 'Patrón', 'ADI', 'CV2'], ...ss.map((s) => [s.emp, s.sku, s.desc, s.patron, s.adi, s.cv2])]
  };
  if (ss[0].prueba) hojas.Prueba = [['Empresa', 'SKU', 'Producto', 'Mes', 'Vendido', 'Previsto'], ...ss.flatMap((s) => s.prueba.map((p) => [s.emp, s.sku, s.desc, ...p]))];
  if (D.atipicos.length) hojas.Atipicos = [Object.keys(D.atipicos[0]), ...D.atipicos.map((a) => Object.values(a))];
  bajar(`pronostico_${D.futuro[0]}.xlsx`, crearExcel(hojas)); avisar('Excel descargado');
}
/* El PDF es la impresión del navegador: aquí se arma el informe que se imprime */
addEventListener('beforeprint', () => {
  const t = (s) => suma(s.map((x) => suma(x.fut)));
  $('#informe').innerHTML = `<h1>Pronóstico de demanda ${rango()} de ${anio(D.futuro.at(-1))}</h1><p>${archivo ? 'Archivo: ' + esc(archivo) + '. ' : 'Datos de ejemplo. '}${n(t(D.skus))} unidades previstas en ${D.skus.length} productos.</p>
  <p>Error del modelo sobre lo vendido (WAPE): ${E.map((e) => `${esc(e)} ${pct(D.metricas[e][0]['WAPE (%)'])}`).join(', ')}.</p>
  ${E.map((e) => { const ss = orden().filter((s) => s.emp === e); return `<h2>${esc(e)}: ${n(t(ss))} unidades</h2><table><thead><tr><th>SKU</th><th>Producto</th>${D.futuro.map((f) => `<th class="num">${f}</th>`).join('')}<th class="num">Total</th></tr></thead>${ss.map((s) => `<tr><td>${esc(s.sku)}</td><td>${esc(s.desc)}</td>${s.fut.map((v) => `<td class="num">${n(v)}</td>`).join('')}<td class="num"><b>${n(suma(s.fut))}</b></td></tr>`).join('')}</table>`; }).join('')}`;
});

/* ---------- navegación ---------- */
const RUTAS = Object.keys(V), ruta = () => RUTAS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'resumen';
let actual;
function pintar(lado) {
  const poner = () => {
    const r = ruta();
    const nota = r === 'cargar' ? '' : archivo ? `Pronóstico calculado con ${esc(archivo)}. <button type="button" id="volver">Volver al ejemplo</button>` : 'Datos de ejemplo. Los totales y la precisión son los de la presentación del proyecto; el detalle por producto es simulado.';
    $('#vista').innerHTML = V[r].html() + (nota ? `<p class="nota"><span class="ancho">${nota}</span></p>` : '');
    $$('.cab a').forEach((a) => a.hash === '#' + r ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
    const v = $('#volver');
    if (v) v.onclick = async () => { localStorage.removeItem('textilerp'); await ejemplo(); pintar(0); scrollTo(0, 0); };
    V[r].lista(); acomodar();
    if (r !== actual || r === 'cargar') scrollTo(0, 0);
    actual = r;
  };
  document.documentElement.style.setProperty('--lado', lado || 1);
  if (lado && document.startViewTransition && !matchMedia('(prefers-reduced-motion:reduce)').matches) document.startViewTransition(poner).ready.catch(() => {});
  else poner();
}
addEventListener('hashchange', () => {
  const r = ruta();
  if (r === 'cargar' && carga.paso === 'listo') carga.paso = 'elegir';
  pintar(RUTAS.indexOf(r) < RUTAS.indexOf(actual) ? -1 : 1);
  $('#vista').focus({ preventScroll: true });
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('.filtro button'); if (!b) return;
  const g = b.parentNode, campo = g.parentNode.id;
  $$('button', g).forEach((x) => x.setAttribute('aria-pressed', x === b)); acomodar();
  if (campo === 'h') carga.h = +b.value;
  else if (campo === 'dia') leer(carga.archivo, b.value === 'true', carga.mapa);
  else { emp = b.value; V[actual].filtrar(); }
});
addEventListener('resize', acomodar);
document.fonts?.ready.then(acomodar);

const g = guardado();
try { if (g) usar(g.D, g.archivo); else await ejemplo(); pintar(0); } catch {
  if (g) { localStorage.removeItem('textilerp'); location.reload(); } else $('#vista').innerHTML = '<div class="maiz carga"><div class="ancho"><h1>No se pudo abrir TextilERP</h1><p style="margin-top:16px">Ábrelo con iniciar.bat o desde su dirección web, no con doble clic en index.html.</p></div></div>';
}
})();
