# -*- coding: utf-8 -*-
"""
Saca el historial de ventas de casi cualquier archivo con tablas.

1. tablas():       abre el archivo según su contenido, no según su extensión.
2. leer_archivo(): encuentra qué columna es cada dato, por su nombre o por lo que
                   contiene, y lo devuelve como Empresa, SKU, Fecha y Demanda.
"""
import csv
import datetime
import html.parser
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

COLUMNAS = ["Empresa", "SKU", "Fecha", "Demanda"]


class FaltanColumnas(ValueError):
    """Hay una tabla, pero no se sabe qué columna es cada dato. 'info' permite preguntarlo."""

    def __init__(self, mensaje, info=None):
        super().__init__(mensaje)
        self.info = info or {}


# =====================================================================
# 1. ABRIR EL ARCHIVO
# =====================================================================
def tablas(datos):
    """Lista de (nombre, tabla sin encabezado) que hay en los bytes de un archivo."""
    if datos[:4] == b"PK\x03\x04":
        return _de_zip(datos)
    if datos[:4] == b"\xd0\xcf\x11\xe0":
        return _de_excel(datos)
    if datos[:4] == b"%PDF":
        return _de_pdf(datos)
    if datos[:15] == b"SQLite format 3":
        return _de_sqlite(datos)
    texto = _texto(datos)
    inicio = texto.lstrip()[:200].lower()
    if inicio[:1] in ("{", "["):
        return _de_json(texto)
    if re.search(r"<table", texto[:200000], re.I):
        return _de_html(texto)
    if inicio.startswith("<"):
        return _de_xml(texto)
    if re.search(r"^\s*insert\s+into\s", texto, re.I | re.M):
        return _de_sql(texto)
    return _de_texto(texto)


def _texto(datos):
    if datos[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return datos.decode("utf-16", "replace")
    if b"\x00" in datos[:4000]:
        raise ValueError("Este archivo no contiene texto ni tablas. Si es una foto o un escaneo, pásalo antes a Excel.")
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return datos.decode("cp1252", "replace")


def _de_excel(datos):
    """xlsx, xlsm, xlsb, xls y ods."""
    try:
        hojas = pd.read_excel(io.BytesIO(datos), sheet_name=None, header=None, engine="calamine")
    except Exception:
        raise ValueError("No se pudo abrir el Excel. Si tiene contraseña, quítasela y vuelve a intentarlo.")
    return list(hojas.items())


def _de_zip(datos):
    z = zipfile.ZipFile(io.BytesIO(datos))
    nombres = z.namelist()
    if any(n.startswith("xl/") for n in nombres) or "content.xml" in nombres:
        return _de_excel(datos)
    partes = [n for n in nombres if re.fullmatch(r"word/document\.xml|ppt/slides/slide\d+\.xml", n)]
    if partes:
        return [t for n in partes for t in _tablas_xml(ET.fromstring(z.read(n)), "tbl", "tr", "tc")]
    res = []  # un .zip común: se leen los archivos que se puedan
    for n in nombres:
        try:
            res += [(f"{n} {t}", df) for t, df in tablas(z.read(n))] if not n.endswith("/") else []
        except Exception:
            continue
    return res


def _de_pdf(datos):
    import pymupdf

    res = []
    with pymupdf.open(stream=datos, filetype="pdf") as doc:
        for pagina in doc:
            halladas = pagina.find_tables().tables or pagina.find_tables(strategy="text").tables
            res += [(f"página {pagina.number + 1}", pd.DataFrame(t.extract())) for t in halladas]
        if not res:
            raise ValueError("Este PDF no tiene tablas que se puedan leer. Si es un escaneo, pásalo antes a Excel.")
    return res


def _de_sqlite(datos):
    import sqlite3

    con = sqlite3.connect(":memory:")
    con.deserialize(datos)
    res = []
    for (nombre,) in con.execute("select name from sqlite_master where type='table'").fetchall():
        cur = con.execute('select * from "{}"'.format(nombre.replace('"', '""')))
        res.append((nombre, pd.DataFrame([[c[0] for c in cur.description], *cur.fetchall()])))
    return res


def _de_registros(nombre, filas):
    """Lista de diccionarios a tabla, con los nombres de los campos como primera fila."""
    df = pd.json_normalize(filas)
    return (nombre, pd.DataFrame([list(df.columns), *df.astype(object).values.tolist()]))


def _de_json(texto):
    try:
        raiz = json.loads(texto)
    except ValueError:
        try:
            raiz = [json.loads(x) for x in texto.splitlines() if x.strip()]
        except ValueError:
            raise ValueError("El JSON está incompleto o mal escrito.")
    res = []

    def buscar(nodo, nombre):
        if isinstance(nodo, list) and nodo:
            if all(isinstance(x, dict) for x in nodo):
                res.append(_de_registros(nombre, nodo))
            elif all(isinstance(x, list) for x in nodo):
                res.append((nombre, pd.DataFrame(nodo)))
        elif isinstance(nodo, dict):
            for k, v in nodo.items():
                buscar(v, k)

    buscar(raiz, "datos")
    return res


def _tablas_xml(raiz, tabla, fila, celda):
    local = lambda e: e.tag.rsplit("}", 1)[-1]
    hijos = lambda e, n: [x for x in e.iter() if local(x) == n]
    texto = lambda e: "".join(x.text or "" for x in e.iter()).strip()
    return [
        (tabla, pd.DataFrame([[texto(c) for c in hijos(f, celda)] for f in hijos(t, fila)]))
        for t in hijos(raiz, tabla)
    ]


def _de_xml(texto):
    try:
        raiz = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", texto))
    except ET.ParseError:
        raise ValueError("El XML está incompleto o mal escrito.")
    if raiz.tag.endswith("}Workbook"):
        return _tablas_xml(raiz, "Table", "Row", "Cell")
    res = []
    for e in raiz.iter():  # registros: etiquetas repetidas con datos adentro
        filas = [{**h.attrib, **{c.tag.rsplit("}", 1)[-1]: c.text for c in h}} for h in e]
        if len(filas) > 2 and len({h.tag for h in e}) == 1 and len(filas[0]) > 1:
            res.append(_de_registros(e.tag, filas))
    return res


class _Html(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tablas, self.celda = [], False

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tablas.append([])
        elif tag == "tr" and self.tablas:
            self.tablas[-1].append([])
        elif tag in ("td", "th") and self.tablas and self.tablas[-1]:
            self.tablas[-1][-1].append("")
            self.celda = True

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr", "table"):
            self.celda = False

    def handle_data(self, data):
        if self.celda:
            self.tablas[-1][-1][-1] += data


def _de_html(texto):
    """También sirve para los .xls de muchos sistemas, que por dentro son HTML."""
    p = _Html()
    p.feed(texto)
    return [("tabla", pd.DataFrame(t)) for t in p.tablas if t]


def _de_sql(texto):
    res = {}
    valores = r"\((?:'(?:[^']|'')*'|[^()'])*\)"
    patron = rf"insert\s+into\s+([^\s(]+)\s*(\([^)]*\))?\s*values\s*({valores}(?:\s*,\s*{valores})*)"
    for nombre, campos, filas in re.findall(patron, texto, re.I):
        t = res.setdefault(nombre, [])
        if campos and not t:
            t.append([c.strip(" `\"[]") for c in campos.strip("()").split(",")])
        for f in re.findall(valores, filas):
            celdas = re.findall(r"\s*(?:N?'((?:[^']|'')*)'|([^,]+))\s*(?:,|$)", f[1:-1])
            t.append([a.replace("''", "'") if a or not b else (None if b.strip().lower() == "null" else b.strip()) for a, b in celdas])
    return [(n, pd.DataFrame(t)) for n, t in res.items()]


def _de_texto(texto):
    """CSV, TSV, TXT y similares: usa el separador que más columnas da."""
    lineas = [x for x in texto.splitlines() if x.strip()]
    partir = lambda sep: list(csv.reader(lineas, delimiter=sep))
    mediana = lambda sep: np.median([len(f) for f in csv.reader(lineas[:60], delimiter=sep)]) if lineas else 0
    sep = max(";\t|,", key=mediana)
    if mediana(sep) > 1:
        filas = partir(sep)
    else:  # columnas alineadas con espacios
        filas = [x.split() for x in lineas]
        if len({len(f) for f in filas}) > 1:
            filas = [re.split(r"\s{2,}", x.strip()) for x in lineas]
    return [("texto", pd.DataFrame(filas))]


# =====================================================================
# 2. FECHAS Y CANTIDADES
# =====================================================================
MESES = {"ene": 1, "jan": 1, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8,
         "aug": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12, "dec": 12}
NOMBRE_MES = (r"\b(ene|enero|jan|january|feb|febrero|february|mar|marzo|march|abr|abril|apr|april|may|mayo|jun|junio|june"
              r"|jul|julio|july|ago|agosto|aug|august|sept?|septiembre|september|set|setiembre|oct|octubre|october"
              r"|nov|noviembre|november|dic|diciembre|dec|december)\b")


def leer_fechas(serie, dia_primero=None):
    """Convierte fechas reales o escritas como texto al primer día de su mes."""
    t = serie.astype(str).str.strip().str.lower().str.replace("_", " ")
    serial = pd.to_numeric(t, errors="coerce")
    if len(t) and serial.notna().mean() > 0.9 and serial.dropna().between(36526, 54788).all():
        t = (pd.Timestamp("1899-12-30") + pd.to_timedelta(serial, unit="D")).astype(str)  # número de fecha de Excel
    iso = t.str.extract(r"^((?:19|20)\d{2})[-/.]?(\d{1,2})(?:\D|\d{2}$|$)").astype(float)
    corta = t.str.extract(r"^(\d{1,2})[-/.]((?:19|20)\d{2})$").astype(float)
    larga = t.str.extract(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?:\D|$)").astype(float)
    nombre = t.where(t.str.len() < 32).str.extract(NOMBRE_MES)[0].str[:3].map(MESES)
    anio_nombre = t.str.extract(r"((?:19|20)\d{2})")[0].fillna(t.str.extract(r"\D(\d{2})$")[0]).astype(float)
    a, b = larga[0], larga[1]

    # Solo hay duda si ningún valor pasa de 12 y los dos números difieren
    dudosas = t[(a != b) & a.notna()]
    ambigua = bool(len(dudosas)) and a.max() <= 12 and b.max() <= 12
    if a.max() > 12:
        dia_primero = True
    elif b.max() > 12:
        dia_primero = False
    elif dia_primero is None:
        dia_primero = bool(a.nunique() <= b.nunique())  # el día suele repetirse más que el mes

    anio = iso[0].fillna(corta[1]).fillna(larga[2]).fillna(anio_nombre.where(nombre.notna()))
    anio = anio.where(anio > 99, anio + 2000)
    mes = iso[1].fillna(corta[0]).fillna(b if dia_primero else a).fillna(nombre)
    ok = mes.between(1, 12) & anio.between(1950, 2100)
    partes = pd.DataFrame({"year": anio[ok].astype(int), "month": mes[ok].astype(int), "day": 1})
    return pd.to_datetime(partes).reindex(serie.index), {
        "fecha_ambigua": dudosas.iloc[0].split()[0] if ambigua else None,
        "dia_primero": bool(dia_primero),
    }


def leer_cantidades(serie):
    """Convierte cantidades a número y entiende 1,234.5 y 1.234,5. Devuelve también cuántas no se pudieron leer."""
    es_num = serie.map(lambda v: isinstance(v, (int, float, np.number)) and not isinstance(v, bool)).astype(bool)
    t = serie[~es_num].dropna().astype(str).str.lower().str.replace(r"[\s ]", "", regex=True)
    t = t.str.replace(r"^(?:s/\.?|us\$|\$|€)|(?:unidades|unid|und|uds|pzs|pza)\.?$", "", regex=True)
    t = t[t != ""]
    if len(t):
        patron = r"-?(?:\d{{1,3}}(?:{m}\d{{3}})+|\d+)(?:{d}\d+)?"
        con_coma_miles = t.str.fullmatch(patron.format(m=",", d=r"\."))
        con_punto_miles = t.str.fullmatch(patron.format(m=r"\.", d=","))
        a, b = con_coma_miles.sum(), con_punto_miles.sum()
        coma_miles = a > b or (a == b and t.str.contains(",", regex=False).any())
        miles, decimal = (",", ".") if coma_miles else (".", ",")
        t = t.where(con_coma_miles if coma_miles else con_punto_miles)
        t = t.str.replace(miles, "", regex=False).str.replace(decimal, ".", regex=False)
    num = pd.to_numeric(serie.where(es_num), errors="coerce").astype(float)
    num = num.fillna(pd.to_numeric(t, errors="coerce").astype(float).reindex(serie.index))
    return num, int(t.isna().sum())


# =====================================================================
# 3. ENTENDER LAS COLUMNAS
# =====================================================================
# Cada lista va de la palabra más segura a la menos segura
ALIAS = {
    "Empresa": "empresa compania company sucursal tienda sede",
    "Anio": "ano anio year",
    "Fecha": "fecha date periodo mes month",
    "Demanda": "cantidad unidades qty quantity cant und units piezas pzs demanda demand "
               "vendidas vendidos vendida vendido ventas venta sales",
    "SKU": "sku codigo code referencia ref articulo item producto product material",
    "Descripcion": "descripcion description detalle nombre name producto product articulo item",
}
ALIAS = {k: v.split() for k, v in ALIAS.items()}
NO_ES_CANTIDAD = set("precio price importe monto valor costo cost soles usd dolares id codigo code numero nro num tipo canal "
                     "punto fecha date ano anio year mes dia semana stock descuento igv factura documento ruc dni telefono".split())


def _palabras(v):
    return re.findall(r"[a-z]+", unicodedata.normalize("NFD", str(v)).encode("ascii", "ignore").decode().lower())


def _por_nombre(encabezado, sirve=lambda columna, i: True):
    """{dato: posición} según los nombres. Primero nombres exactos, luego palabras sueltas."""
    pal, mapa = [_palabras(v) for v in encabezado], {}
    for exacto in (True, False):
        for dato, alias in ALIAS.items():
            for a in alias if dato not in mapa else []:
                i = next((
                    i for i, p in enumerate(pal)
                    if i not in mapa.values() and (p == [a] if exacto else a in p)
                    and not (dato == "Demanda" and not exacto and NO_ES_CANTIDAD & set(p)) and sirve(dato, i)
                ), None)
                if i is not None:
                    mapa[dato] = i
                    break
    return mapa


def _numerica(s):
    s = s.dropna()
    return leer_cantidades(s)[0].notna().mean() if len(s) else 0


def _con_fechas(s):
    s = s.dropna()
    return leer_fechas(s)[0].notna().mean() if len(s) else 0


class Tabla:
    def __init__(self, nombre, df):
        self.nombre, self.encabezado, self.meses = str(nombre), None, {}
        df = df.astype(object)
        df = df.where(df.map(lambda v: not (v is None or isinstance(v, str) and not v.strip())))
        df = df.dropna(how="all").dropna(how="all", axis=1)
        df.columns, df.index = range(df.shape[1]), range(len(df))
        fila = self._buscar_encabezado(df)
        if fila is not None:
            self.encabezado = [None if pd.isna(v) else str(v).strip() for v in df.iloc[fila]]
            arriba = " ".join([self.nombre, *map(str, df.iloc[:fila].to_numpy().ravel())])
            self.meses = self._meses(df.iloc[fila], df.iloc[fila + 1:], arriba)
            df = df.iloc[fila + 1:].reset_index(drop=True)
        self.df = df
        self.fijas = [i for i in df.columns if i not in self.meses]

    @staticmethod
    def _meses(fila, cuerpo, contexto=""):
        """{posición: fecha} si los meses están en el encabezado, uno por columna."""
        anio = re.search(r"\b20\d{2}\b", contexto)
        anio = anio.group() if anio else datetime.date.today().year - 1
        textos = fila.map(lambda v: f"{v} {anio}" if re.fullmatch(NOMBRE_MES, str(v).strip().lower()) else v)
        f = leer_fechas(textos)[0].dropna()
        f = f[[_numerica(cuerpo[i].head(50)) > 0.5 for i in f.index]] if len(f) > 2 else f
        return dict(f) if f.nunique() > 2 else {}

    def _buscar_encabezado(self, df):
        mejor, elegida = 0, None
        for i in range(min(20, len(df) - 1)):
            f = df.iloc[i].dropna()
            if len(f) < 2:
                continue
            puntos = 0
            if f.map(lambda v: isinstance(v, str)).all() and not f.map(lambda v: bool(re.fullmatch(r"[\d\s.,/:-]+", v))).any():
                puntos = len(_por_nombre(df.iloc[i]))
                if puntos < 2:  # nombres desconocidos: es encabezado si abajo hay números y arriba no
                    debajo = df.iloc[i + 1:i + 30]
                    puntos = 1 if len(f) >= 0.6 * df.shape[1] and any(_numerica(debajo[c]) > 0.8 for c in df) else 0
            if puntos < 2 and self._meses(df.iloc[i], df.iloc[i + 1:]):
                puntos = 5
            if puntos > mejor:
                mejor, elegida = puntos, i
        return elegida

    def mapear(self):
        """Decide qué columna es cada dato. self.duda indica si hubo que adivinar por el contenido."""
        m = self.df.head(400)
        libres = lambda: [i for i in self.fijas if i not in mapa.values()]
        validos = {"Demanda": lambda i: _numerica(m[i]) > 0.5}
        mapa = _por_nombre(
            [self.encabezado[i] if i in self.fijas else "" for i in m] if self.encabezado else [],
            lambda dato, i: validos.get(dato, lambda _: True)(i),
        )
        self.duda = False
        texto = {i for i in self.fijas if _numerica(m[i]) < 0.5}
        if not self.meses:
            if "Fecha" in mapa and "Anio" not in mapa and _con_fechas(m[mapa["Fecha"]]) < 0.5:
                del mapa["Fecha"]
            if "Fecha" not in mapa:
                c = [i for i in libres() if i in texto and _con_fechas(m[i]) > 0.7]
                if c:
                    mapa["Fecha"], self.duda = c[0], self.duda or bool(self.encabezado)
            if "Demanda" not in mapa:
                c = [i for i in libres() if i not in texto]
                pal = lambda i: set(_palabras(self.encabezado[i])) if self.encabezado else set()
                c = [i for i in c if not NO_ES_CANTIDAD & pal(i)] or c
                if c:
                    mapa["Demanda"], self.duda = c[0], True
        if "SKU" not in mapa:
            c = [i for i in libres() if i in texto] or ([mapa["Descripcion"]] if "Descripcion" in mapa else [])
            if c:
                mapa["SKU"] = max(c, key=lambda i: m[i].nunique())
                self.duda = self.duda or bool(self.encabezado)
        if "Empresa" not in mapa and not self.encabezado:
            c = [i for i in libres() if i in texto]
            if c:
                mapa["Empresa"] = min(c, key=lambda i: m[i].nunique())
        return mapa

    def ventas(self, mapa):
        """La tabla con los nombres estándar, una fila por venta."""
        d = self.df
        col = lambda dato, si_no: d[mapa[dato]] if mapa.get(dato) is not None else pd.Series(si_no, index=d.index, dtype=object)
        base = pd.DataFrame({"Empresa": col("Empresa", "Mi empresa"), "SKU": col("SKU", "TOTAL")})
        if mapa.get("Descripcion") is not None:
            base["Descripcion"] = d[mapa["Descripcion"]]
        # fuera las filas de totales, que duplicarían las ventas
        ids = d[[mapa[c] for c in ("Empresa", "SKU", "Descripcion") if mapa.get(c) is not None]].astype(str)
        total = ids.apply(lambda c: c.str.fullmatch(r"\s*(?:sub)?\s*total(?:es)?(?:\s+general)?\s*", case=False)).any(axis=1)
        if len(ids.columns):
            base = base[~total]
        for c in ("Empresa", "SKU"):  # celdas combinadas: el nombre solo está en la primera fila
            if 0.3 < base[c].isna().mean() < 1:
                base[c] = base[c].ffill()
        d = d.loc[base.index]
        if self.meses:
            return pd.concat([base.assign(Fecha=f, Demanda=d[i]) for i, f in self.meses.items()], ignore_index=True)
        fecha = d[mapa["Fecha"]]
        if mapa.get("Anio") is not None and _con_fechas(fecha.head(400)) < 0.5:  # año y mes en columnas separadas
            t = fecha.astype(str).str.strip().str.lower()
            mes = pd.to_numeric(t, errors="coerce").fillna(t.str.extract(NOMBRE_MES)[0].str[:3].map(MESES))
            fecha = pd.to_numeric(d[mapa["Anio"]], errors="coerce").map("{:.0f}-".format) + mes.map("{:02.0f}".format)
        productos = mapa.get("_productos")
        if productos:  # una columna por producto
            return pd.concat([
                base.assign(SKU=self.encabezado[i], Fecha=fecha, Demanda=d[i]) for i in productos
            ], ignore_index=True)
        return base.assign(Fecha=fecha, Demanda=d[mapa["Demanda"]]).reset_index(drop=True)


def _info(t, mapa):
    """Lo que la pantalla necesita para mostrar o corregir las columnas usadas."""
    if t.meses or mapa.get("_productos"):
        return {"columnas": [], "mapa": {}, "duda": False}
    columnas = []
    for i in t.df.columns:
        v = t.df[i].dropna()
        nombre = t.encabezado[i] if t.encabezado else None
        columnas.append({"nombre": nombre or f"Columna {i + 1}", "ejemplo": str(v.iloc[0])[:40] if len(v) else ""})
    return {"columnas": columnas, "mapa": {c: mapa.get(c) for c in COLUMNAS}, "duda": t.duda}


def leer_archivo(ruta, mapa=None):
    """Devuelve (ventas, maestro de SKU, info). 'mapa' son las columnas que eligió el usuario."""
    with open(ruta, "rb") as f:
        datos = f.read()
    try:
        halladas = tablas(datos)
    except (ValueError, ImportError):
        raise
    except Exception:
        raise ValueError("No se pudo abrir el archivo. Parece estar dañado o tener contraseña.")
    todas = [Tabla(n, df) for n, df in halladas if len(df) > 1 and df.shape[1] > 1]
    todas = [t for t in todas if len(t.df)]
    if not todas:
        raise ValueError("No encontramos ninguna tabla en este archivo.")

    mapas = {id(t): t.mapear() for t in todas}
    for t in todas:
        m = mapas[id(t)]
        numericas = [i for i in t.fijas if i not in (m.get("Fecha"), m.get("Anio")) and _numerica(t.df[i].head(400)) > 0.8]
        if t.encabezado and "Fecha" in m and "SKU" not in m and not t.meses and len(numericas) > 1 and t.duda:
            m["_productos"] = numericas
    completa = lambda t: bool(t.meses) or {"Fecha", "Demanda"} <= mapas[id(t)].keys()

    # Si hay hojas llamadas "ventas" mandan ellas; así un resumen no se suma dos veces
    con_nombre = [t for t in todas if re.search(r"venta|sales", t.nombre, re.I)]
    grupo = [t for t in con_nombre if completa(t)] or [t for t in todas if completa(t)] or con_nombre or todas
    base = max(grupo, key=lambda t: (t.encabezado is not None, len(t.df)))
    m = mapas[id(base)]
    if mapa:
        m = mapas[id(base)] = {**{k: v for k, v in m.items() if k == "Anio"}, **{k: v for k, v in mapa.items() if v is not None}}
        base.duda = False
    info = _info(base, m)
    if not base.meses and not {"Fecha", "Demanda"} <= m.keys():
        falta = " ni ".join({"Fecha": "la fecha", "Demanda": "la cantidad vendida"}[c] for c in ("Fecha", "Demanda") if c not in m)
        raise FaltanColumnas(f"No reconocimos {falta}. Elige qué columna es cada dato.", info)

    usadas, partes = [], []
    for t in grupo:
        igual = bool(t.meses) == bool(base.meses) and (
            t.df.shape[1] == base.df.shape[1]
            or t.encabezado and [t.encabezado[i] for i in t.fijas] == [(base.encabezado or t.encabezado)[i] for i in base.fijas]
        )
        if t is base or igual:
            # Sin encabezado, o con columnas elegidas a mano, se sigue el orden de la tabla principal
            propio = mapas[id(t)] if t.encabezado and not mapa and (completa(t)) else m
            partes.append(t.ventas(propio))
            usadas.append(t)
    ventas = pd.concat(partes, ignore_index=True)
    return ventas[COLUMNAS].copy(), _maestro(ventas, [t for t in todas if t not in usadas]), info


def _maestro(ventas, otras):
    """Nombre de cada SKU: de la propia tabla o de otra que tenga los mismos códigos."""
    partes = [ventas[["SKU", "Descripcion"]]] if "Descripcion" in ventas else []
    clave = lambda s: s.astype(str).str.strip().str.upper()
    skus = set(clave(ventas["SKU"].dropna()))
    for t in otras:
        comunes = {i: clave(t.df[i]).isin(skus).mean() for i in t.df.columns}
        i = max(comunes, key=comunes.get)
        textos = [c for c in t.df.columns if c != i and _numerica(t.df[c]) < 0.5]
        if comunes[i] > 0.5 and textos:
            # la descripción es el texto que más cambia de un producto a otro
            d = max(textos, key=lambda c: (t.df[c].nunique(), t.df[c].astype(str).str.len().mean()))
            partes.append(t.df[[i, d]].set_axis(["SKU", "Descripcion"], axis=1))
    if not partes:
        return pd.DataFrame(columns=["SKU", "Descripcion"])
    maestro = pd.concat(partes, ignore_index=True).dropna().astype(str)
    maestro = maestro.assign(SKU=clave(maestro["SKU"]), Descripcion=maestro["Descripcion"].str.strip())
    return maestro.drop_duplicates("SKU")
