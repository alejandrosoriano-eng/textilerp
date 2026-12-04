# -*- coding: utf-8 -*-
"""Pruebas del motor. Se ejecutan con: python -m pytest"""
import io
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import motor
from app import app
from predictor_service import leer_cantidades, leer_fechas

EXCEL = "static/ventas_ejemplo.xlsx"


@pytest.fixture(scope="module")
def ventas():
    hojas = pd.read_excel(EXCEL, sheet_name=None, header=None)
    v = pd.concat([hojas["ventas empresa 1"].iloc[1:], hojas["ventas empresa 2"]])
    v.columns = ["Empresa", "SKU", "Fecha", "Demanda"]
    return v.assign(Fecha=pd.to_datetime(v.Fecha))


def total(ruta, **k):
    return sum(e["unidades"] for e in json.loads(motor.leer(str(ruta), **k))["empresas"])


def previsto(ruta, h=3, **k):
    d = json.loads(motor.calcular(str(ruta), h, **k))
    return sum(sum(s["fut"]) for s in d["skus"])


@pytest.mark.parametrize("formato", ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%y", "%m/%Y", "%Y%m"])
def test_el_formato_de_fecha_no_cambia_el_pronostico(ventas, tmp_path, formato):
    ruta = tmp_path / "v.csv"
    ventas.assign(Fecha=ventas.Fecha.dt.strftime(formato)).to_csv(ruta, index=False)
    assert previsto(ruta) == previsto(EXCEL)


@pytest.mark.parametrize("miles,sep", [(",", ";"), (".", ";"), (",", ","), (" ", "\t")])
def test_los_miles_no_pierden_ventas(ventas, tmp_path, miles, sep):
    ruta = tmp_path / "v.csv"
    texto = ventas.Demanda.map(lambda n: f"{int(n):,}".replace(",", miles))
    ventas.assign(Demanda=texto).to_csv(ruta, index=False, sep=sep, encoding="cp1252")
    assert total(ruta) == total(EXCEL) == int(ventas.Demanda.sum())


def test_columnas_en_otro_orden(ventas, tmp_path):
    ruta = tmp_path / "v.xlsx"
    ventas[["Fecha", "Demanda", "SKU", "Empresa"]].to_excel(ruta, sheet_name="Ventas", index=False)
    assert total(ruta) == total(EXCEL)


@pytest.mark.parametrize("encabezados", [
    ["empresa", "sku", "fecha", "unidades_vendidas"],
    ["Nombre de la empresa", "Código producto", "Fecha de venta", "Cantidad vendida"],
    ["Compañía", "Ítem", "Periodo", "Piezas"],
])
def test_encabezados_con_otros_nombres(ventas, tmp_path, encabezados):
    ruta = tmp_path / "v.xlsx"
    ventas.set_axis(encabezados, axis=1).to_excel(ruta, sheet_name="Ventas empresa 1 ", index=False)
    assert total(ruta) == total(EXCEL)


def test_fecha_con_duda_se_pregunta():
    _, info = leer_fechas(pd.Series(["03/01/2025", "03/02/2025"]))
    assert info["fecha_ambigua"] == "03/01/2025"
    f, info = leer_fechas(pd.Series(["03/01/2025", "25/02/2025"]), dia_primero=False)
    assert info["fecha_ambigua"] is None and list(f.dt.month) == [1, 2]


def test_cantidades():
    for textos, esperado in [(["1,234.5", "10"], 1234.5), (["1.234,5", "10"], 1234.5), (["12,5", "3"], 12.5), (["120.0", "5"], 120)]:
        assert leer_cantidades(pd.Series(textos))[0][0] == esperado
    n, malas = leer_cantidades(pd.Series([5, "abc", None, 1.234], dtype=object))
    assert malas == 1 and n[3] == 1.234


@pytest.mark.parametrize("h", range(1, 13))
def test_todos_los_horizontes(h):
    d = json.loads(motor.calcular(EXCEL, h))
    assert len(d["futuro"]) == h and all(len(s["fut"]) == h for s in d["skus"])


def test_avisa_cuando_hay_poca_historia(ventas, tmp_path):
    ruta = tmp_path / "v.xlsx"
    ventas[ventas.Fecha >= "2025-08"].to_excel(ruta, index=False)
    with pytest.raises(ValueError, match="al menos 9 meses"):
        motor.calcular(str(ruta), 3)


def test_servidor(ventas):
    c = TestClient(app)
    assert "data-servidor" in c.get("/").text
    with open(EXCEL, "rb") as f:
        datos = f.read()
    r = c.post("/api/leer", files={"archivo": ("v.xlsx", datos)})
    assert r.status_code == 200 and len(r.json()["empresas"]) == 2
    r = c.post("/api/calcular", files={"archivo": ("v.xlsx", datos)}, data={"horizonte": 2, "dia_primero": "true"})
    assert r.status_code == 200 and len(r.json()["futuro"]) == 2
    r = c.post("/api/leer", files={"archivo": ("v.sql", b"x")})
    assert r.status_code == 400 and ".sql" in r.json()["detail"]
    r = c.post("/api/leer", files={"archivo": ("v.csv", io.BytesIO(b"Empresa;SKU;Fecha\na;b;2025-01"))})
    assert r.status_code == 400 and "Demanda" in r.json()["detail"]
