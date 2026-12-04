# -*- coding: utf-8 -*-
"""
Une el modelo (predictor_service.py) con la pantalla. Lo usan por igual el
servidor (app.py) y el navegador (Pyodide), así que ambos dan lo mismo.
"""
import json

import numpy as np

import predictor_service as ps


def _n(v):
    return None if v is None or not np.isfinite(float(v)) else int(round(float(v)))


def _mapa(texto):
    """Columnas elegidas en la pantalla: '{"Fecha": 2, ...}'."""
    return json.loads(texto) if texto else None


def _filas(df):
    """Tabla a lista de diccionarios, con los valores no numéricos como null."""
    return [
        {c: (None if isinstance(v, float) and not np.isfinite(v) else v) for c, v in fila.items()}
        for fila in df.to_dict("records")
    ]


def leer(ruta, dia_primero=None, mapa=None):
    """Totales del archivo para que el usuario los confirme antes de calcular."""
    try:
        df, r = ps.SupplyChainPredictor().ingerir_y_limpiar_datos(ruta, dia_primero, _mapa(mapa))
    except ps.FaltanColumnas as e:
        if not e.info.get("columnas"):
            raise
        return json.dumps({"pregunta": str(e), **e.info}, ensure_ascii=False)
    g = df.groupby("Empresa").agg(skus=("SKU", "nunique"), unidades=("Demanda", "sum")).sort_values("unidades", ascending=False)
    r["empresas"] = [{"nombre": k, "skus": int(x.skus), "unidades": _n(x.unidades)} for k, x in g.iterrows()]
    r["meses"] = int(df["Fecha"].nunique())
    return json.dumps(r, ensure_ascii=False)


def calcular(ruta, h, dia_primero=None, mapa=None, avisar=lambda avance, texto: None):
    """Pronóstico completo: prueba, métricas y próximos 'h' meses por producto."""
    avisar(0.1, "Leyendo el historial")
    m = ps.SupplyChainPredictor(horizonte=h)
    df, resumen = m.ingerir_y_limpiar_datos(ruta, dia_primero, _mapa(mapa))
    avisar(0.25, "Clasificando cada producto")
    patrones = ps.clasificar_demanda(df)
    atipicos = ps.detectar_atipicos(df)
    m.ingenieria_caracteristicas(df)
    avisar(0.4, "Entrenando XGBoost")
    prueba, global_, por_empresa, split = m.entrenar_y_evaluar()
    avisar(0.7, "Proyectando los próximos meses")
    futuro = m.predecir_futuro(df)
    avisar(0.95, "Preparando los resultados")

    meses = sorted(df["Fecha"].unique())
    clave = ["Empresa", "SKU"]
    historia = {i: g.set_index("Fecha")["Demanda"].reindex(meses) for i, g in df.groupby(clave)}
    g_prueba = {i: g.sort_values("Fecha") for i, g in prueba.groupby(clave)}
    g_futuro = {i: g.sort_values("Fecha") for i, g in futuro.groupby(clave)}
    skus = []
    for _, a in patrones.iterrows():
        i = (a.Empresa, a.SKU)
        b = g_prueba[i]
        skus.append({
            "emp": a.Empresa, "sku": a.SKU,
            "desc": a.SKU if a.Descripcion == "Sin descripción" else str(a.Descripcion),
            "adi": float(a.ADI), "cv2": float(a.CV2), "patron": a.Patron_Demanda,
            "hist": [_n(v) for v in historia[i]],
            "fut": [_n(v) for v in g_futuro[i].Pred_ML],
            "prueba": [[str(d)[:7], _n(y), _n(p)] for d, y, p in zip(b.Fecha, b.Demanda, b.Pred_ML)],
        })
    pesos = dict(zip(m.features, (float(v) for v in m.modelo.feature_importances_)))
    return json.dumps({
        "h": int(h), "resumen": resumen, "split": split,
        "meses": [str(x)[:7] for x in meses],
        "futuro": [str(x)[:7] for x in sorted(futuro["Fecha"].unique())],
        "metricas": {"": _filas(global_), **{e: _filas(x) for e, x in por_empresa.items()}},
        "importancia": sorted(pesos.items(), key=lambda x: -x[1]),
        "skus": skus, "atipicos": _filas(atipicos),
    }, ensure_ascii=False)
