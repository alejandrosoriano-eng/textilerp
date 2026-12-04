# -*- coding: utf-8 -*-
"""El mismo historial en muchos formatos debe dar las mismas ventas."""
import json
import sqlite3
import zipfile

import pandas as pd
import pytest

import motor

EXCEL = "static/ventas_ejemplo.xlsx"
MES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def cargar():
    h = pd.read_excel(EXCEL, sheet_name=None, header=None)
    v = pd.concat([h["ventas empresa 1"].iloc[1:], h["ventas empresa 2"]], ignore_index=True)
    v.columns = ["Empresa", "SKU", "Fecha", "Demanda"]
    return v.assign(Fecha=pd.to_datetime(v.Fecha), Demanda=v.Demanda.astype(int))


V = cargar()
T = V.assign(Fecha=V.Fecha.dt.strftime("%Y-%m-%d"))
ANCHA = V.assign(Fecha=V.Fecha.dt.strftime("%Y-%m")).pivot_table(index=["Empresa", "SKU"], columns="Fecha", values="Demanda").reset_index()
UNA = V[V.Empresa == "Brisa Caribe"]


def xlsx(df, r, **k):
    with pd.ExcelWriter(r, engine="openpyxl") as w:
        df.to_excel(w, index=False, **k)


def html(df):
    return df.to_html(index=False)


def xml_word(df):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    fila = lambda f: "<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in f) + "</w:tr>"
    return f"<w:document {ns}><w:body><w:tbl>{fila(df.columns)}{''.join(map(fila, df.values))}</w:tbl></w:body></w:document>"


def comprimir(r, nombre, texto):
    with zipfile.ZipFile(r, "w") as z:
        z.writestr(nombre, texto)


def sql(df):
    filas = ",\n".join(f"({i},'{e}','{s}','{f}',{d})" for i, (e, s, f, d) in enumerate(df.values))
    return f"CREATE TABLE ventas (id int);\nINSERT INTO ventas (id, empresa, sku, fecha, cantidad) VALUES\n{filas};"


def sqlite_(df, r):
    con = sqlite3.connect(r)
    df.to_sql("ventas", con, index=False)
    con.close()


def pdf(df, r):
    import pymupdf
    doc = pymupdf.open()
    for k in range(0, len(df), 40):
        pg, filas = doc.new_page(), [list(df.columns), *df.values[k:k + 40].tolist()]
        for i, f in enumerate(filas):
            for j, c in enumerate(f):
                caja = pymupdf.Rect(30 + j * 130, 30 + i * 18, 160 + j * 130, 48 + i * 18)
                pg.draw_rect(caja)
                pg.insert_text((caja.x0 + 3, caja.y1 - 5), str(c), fontsize=9)
    doc.save(r)


def con_titulo(df, r):
    xlsx(df, r, startrow=4, startcol=2)
    from openpyxl import load_workbook
    w = load_workbook(r)
    w.active["A1"] = "Reporte de ventas 2025"
    w.active["C2"] = "Generado por el sistema"
    w.save(r)


def combinadas(df, r):
    df = df.sort_values(["Empresa", "SKU", "Fecha"])
    xlsx(df.assign(SKU=df.SKU.mask(df.SKU.duplicated()), Empresa=df.Empresa.mask(df.Empresa.duplicated())), r)


def con_resumen(df, r):
    with pd.ExcelWriter(r) as w:
        V.groupby(["Empresa", "Fecha"], as_index=False).Demanda.sum().to_excel(w, sheet_name="Resumen", index=False)
        df.to_excel(w, sheet_name="Datos", index=False)


def por_anio(df, r):
    with pd.ExcelWriter(r) as w:
        for a, g in V.groupby(V.Fecha.dt.year):
            p = g.assign(m=g.Fecha.dt.month).pivot_table(index=["Empresa", "SKU"], columns="m", values="Demanda").reset_index()
            p.columns = ["Empresa", "Producto", *[m.capitalize() for m in MES]]
            p["Total"] = p.iloc[:, 2:].sum(axis=1)
            p.loc[len(p)] = ["TOTAL", None, *p.iloc[:, 2:].sum()]
            p.to_excel(w, sheet_name=str(a), index=False)


def escribir(texto, codigo="utf-8"):
    return lambda df, r: r.write_bytes((texto(df) if callable(texto) else texto).encode(codigo))


def otras(df):
    return pd.DataFrame({"Nro": range(len(df)), "Razón": df.Empresa, "Modelo": df.SKU, "Día": df.Fecha,
                         "Precio": 19.9, "Salidas": df.Demanda})


CASOS = {
    "Excel sin extensión": (T, xlsx),
    "Excel con título arriba": (T, con_titulo),
    "Excel con celdas combinadas": (T, combinadas),
    "Excel con hoja de resumen": (V, con_resumen),
    "Excel con fechas reales": (V, xlsx),
    "Meses en columnas": (ANCHA, xlsx),
    "Una hoja por año": (None, por_anio),
    "Meses escritos": (V.assign(Fecha=[f"{MES[f.month - 1].capitalize()} {f.year}" for f in V.Fecha]), xlsx),
    "Mes abreviado": (V.assign(Fecha=[f"{MES[f.month - 1][:3]}-{f.year % 100}" for f in V.Fecha]), xlsx),
    "Año y mes separados": (V.assign(Año=V.Fecha.dt.year, Mes=V.Fecha.dt.month).drop(columns="Fecha"), xlsx),
    "Año y mes con nombre": (V.assign(Año=V.Fecha.dt.year, Mes=[MES[f.month - 1] for f in V.Fecha]).drop(columns="Fecha"), xlsx),
    "Con precio e importe": (T.assign(Precio=20.5, Importe=T.Demanda * 20.5)[["Fecha", "Precio", "Importe", "SKU", "Empresa", "Demanda"]], xlsx),
    "CSV sin encabezado": (T, lambda d, r: d.to_csv(r, index=False, header=False)),
    "CSV en UTF-16": (T, lambda d, r: d.to_csv(r, index=False, sep="\t", encoding="utf-16")),
    "TXT alineado con espacios": (T.assign(Empresa=T.Empresa.str.replace(" ", "_")), escribir(lambda d: d.to_string(index=False))),
    "JSON": (T, lambda d, r: d.to_json(r, orient="records")),
    "JSON de un sistema": (T, escribir(lambda d: json.dumps({"ok": True, "respuesta": {"ventas": d.to_dict("records")}}))),
    "JSON por líneas": (T, lambda d, r: d.to_json(r, orient="records", lines=True)),
    "XML": (T, escribir(lambda d: "<?xml version='1.0'?><datos>" + "".join(f"<v><Empresa>{e}</Empresa><SKU>{s}</SKU><Fecha>{f}</Fecha><Demanda>{n}</Demanda></v>" for e, s, f, n in d.values) + "</datos>")),
    "HTML con extensión xls": (T, escribir(html)),
    "SQL": (T, escribir(sql)),
    "SQLite": (T, sqlite_),
    "Word": (T, lambda d, r: comprimir(r, "word/document.xml", xml_word(d))),
    "ZIP con un CSV": (T, lambda d, r: comprimir(r, "carpeta/v.csv", d.to_csv(index=False))),
    "PDF": (T, pdf),
}


@pytest.mark.parametrize("caso", CASOS)
def test_mismo_historial(caso, tmp_path):
    df, guardar = CASOS[caso]
    ruta = tmp_path / "datos"
    _guardar(guardar, df, ruta)
    r = json.loads(motor.leer(str(ruta)))
    assert "pregunta" not in r, r
    assert sum(e["unidades"] for e in r["empresas"]) == V.Demanda.sum()
    assert (len(r["empresas"]), r["num_skus"], r["meses"]) == (2, 38, 36)


def _guardar(guardar, df, ruta):
    """Los Excel se escriben con su extensión y luego se les quita."""
    temporal = ruta.with_suffix(".xlsx")
    guardar(df, temporal)
    temporal.rename(ruta)


def test_nombres_desconocidos(tmp_path):
    ruta = tmp_path / "v.xlsx"
    xlsx(otras(T), ruta)
    r = json.loads(motor.leer(str(ruta)))
    assert r["duda"] and r["num_skus"] == 38 and sum(e["unidades"] for e in r["empresas"]) == V.Demanda.sum()


def test_una_columna_por_producto(tmp_path):
    ruta = tmp_path / "v.xlsx"
    xlsx(UNA.pivot_table(index="Fecha", columns="SKU", values="Demanda").reset_index(), ruta)
    r = json.loads(motor.leer(str(ruta)))
    assert r["num_skus"] == 18 and r["empresas"][0]["unidades"] == UNA.Demanda.sum()


def test_solo_fecha_y_ventas(tmp_path):
    ruta = tmp_path / "v.csv"
    V.groupby("Fecha", as_index=False).Demanda.sum().to_csv(ruta, index=False)
    r = json.loads(motor.leer(str(ruta)))
    assert r["num_skus"] == 1 and r["empresas"][0]["unidades"] == V.Demanda.sum()
    motor.calcular(str(ruta), 3)


def test_pregunta_y_acepta_las_columnas(tmp_path):
    ruta = tmp_path / "v.xlsx"
    d = pd.DataFrame({"a": V.SKU, "b": "x", "c": V.Demanda.astype(str) + " kg?", "d": V.Demanda})
    xlsx(d, ruta)
    r = json.loads(motor.leer(str(ruta)))
    assert "fecha" in r["pregunta"] and len(r["columnas"]) == 4
    xlsx(d.assign(b=T.Fecha), ruta)
    r = json.loads(motor.leer(str(ruta), None, json.dumps({"SKU": 0, "Fecha": 1, "Demanda": 3})))
    assert r["empresas"][0]["unidades"] == V.Demanda.sum()


@pytest.mark.parametrize("datos", [b"\x89PNG\r\n\x1a\n\x00\x00", b"hola", b"", b"{mal", b"PK\x03\x04roto"])
def test_sin_tablas_lo_dice(tmp_path, datos):
    ruta = tmp_path / "v"
    ruta.write_bytes(datos)
    with pytest.raises(ValueError):
        motor.leer(str(ruta))
