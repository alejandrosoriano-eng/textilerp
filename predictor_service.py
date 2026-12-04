# -*- coding: utf-8 -*-
"""
Servicio de predicción de demanda basado en la lógica de mvp.py.
Mantiene intacto mvp.py como referencia de Colab y expone funciones
modulares para la API del prototipo ERP (Excel/CSV, backtest, proyección
futura y datos para gráficas interactivas).
"""

import warnings
import numpy as np
import pandas as pd
import xgboost as xgb

from lector import FaltanColumnas, leer_archivo, leer_cantidades, leer_fechas

warnings.filterwarnings("ignore")



class SupplyChainPredictor:
    def __init__(self, horizonte=3):
        """
        Modelo XGBoost global (un solo modelo para todos los SKUs de todas las empresas).
        'horizonte' = meses que se pronostican hacia adelante. Por eso los rezagos
        empiezan en 'horizonte': para predecir Diciembre solo se usa info hasta Septiembre.
        """
        self.h = int(horizonte)
        self.xgb_params = dict(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=4,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=3,
            objective="reg:squarederror",
            random_state=42,
        )
        self.modelo = xgb.XGBRegressor(**self.xgb_params)
        self.modelo_futuro = None
        self.datos = None
        self.maestro_sku = None
        self.features = None
        self.train = None
        self.test = None
        self.empresa_map = {}
        self.sku_map = {}
        self.familia_map = {}

    # -----------------------------------------------------------------
    # 1. ETL: LECTURA DE EXCEL MAESTROS O CSV
    # -----------------------------------------------------------------
    def ingerir_y_limpiar_datos(self, ruta, dia_primero=None, mapa=None):
        """
        Lee el historial de ventas. 'dia_primero' decide cómo leer fechas como
        03/01/2025: True = 3 de enero, False = 1 de marzo, None = deducirlo.
        'mapa' son las columnas que eligió el usuario, si corrigió las detectadas.
        """
        ventas, maestro, info_columnas = leer_archivo(ruta, mapa)
        n_ini = len(ventas)

        ventas["Fecha"], info_fechas = leer_fechas(ventas["Fecha"], dia_primero)
        ventas["Demanda"], invalidas = leer_cantidades(ventas["Demanda"])
        ventas = ventas.dropna(subset=["Fecha", "Empresa", "SKU"])
        if ventas.empty:
            raise FaltanColumnas("En la columna de fecha no hay ninguna fecha. Elige otra columna.", info_columnas)
        if not ventas["Demanda"].gt(0).any():
            raise FaltanColumnas("En la columna de cantidad no hay números. Elige otra columna.", info_columnas)
        n_validas = len(ventas)
        ventas["Empresa"] = ventas["Empresa"].astype(str).str.strip()
        ventas["SKU"] = ventas["SKU"].astype(str).str.strip().str.upper()
        ventas["Demanda"] = ventas["Demanda"].fillna(0).clip(lower=0)
        ventas = ventas.groupby(["Empresa", "SKU", "Fecha"], as_index=False)["Demanda"].sum()

        # Completar calendario: meses faltantes = demanda 0
        fecha_fin = ventas["Fecha"].max()
        completos = []
        for (emp, sku), g in ventas.groupby(["Empresa", "SKU"]):
            rango = pd.date_range(g["Fecha"].min(), fecha_fin, freq="MS")
            g = g.set_index("Fecha").reindex(rango).rename_axis("Fecha").reset_index()
            g["Empresa"], g["SKU"] = emp, sku
            g["Demanda"] = g["Demanda"].fillna(0)
            completos.append(g)
        ventas_full = pd.concat(completos, ignore_index=True)
        meses_agregados = len(ventas_full) - len(ventas)

        self.maestro_sku = maestro
        df = ventas_full.merge(maestro, on="SKU", how="left")
        df["Descripcion"] = df["Descripcion"].fillna("Sin descripción")
        df = df.sort_values(["Empresa", "SKU", "Fecha"]).reset_index(drop=True)
        df["Demanda"] = df["Demanda"].astype(float)

        resumen_ingesta = {
            "registros_leidos": int(n_ini),
            "filas_descartadas": int(n_ini - n_validas),
            "cantidades_invalidas": int(invalidas),
            **info_fechas,
            **info_columnas,
            "meses_completados_cero": int(meses_agregados),
            "total_registros": int(len(df)),
            "num_empresas": int(df["Empresa"].nunique()),
            "num_skus": int(df["SKU"].nunique()),
            "fecha_inicio": df["Fecha"].min().strftime("%Y-%m"),
            "fecha_fin": df["Fecha"].max().strftime("%Y-%m"),
        }
        return df, resumen_ingesta

    # -----------------------------------------------------------------
    # 2. INGENIERÍA DE CARACTERÍSTICAS
    # -----------------------------------------------------------------
    def _construir_features(self, df, fit_encoders=True):
        d = df.copy()
        h = self.h
        g = d.groupby(["Empresa", "SKU"])["Demanda"]

        d["Mes"] = d["Fecha"].dt.month
        d["Trimestre"] = d["Fecha"].dt.quarter
        d["Mes_sin"] = np.sin(2 * np.pi * d["Mes"] / 12)
        d["Mes_cos"] = np.cos(2 * np.pi * d["Mes"] / 12)

        d["Familia"] = d["SKU"].str.split("-").str[1].fillna(d["SKU"])

        if fit_encoders:
            emp_codes, emp_uniques = pd.factorize(d["Empresa"])
            sku_codes, sku_uniques = pd.factorize(d["SKU"])
            fam_codes, fam_uniques = pd.factorize(d["Familia"])
            self.empresa_map = {k: int(i) for i, k in enumerate(emp_uniques)}
            self.sku_map = {k: int(i) for i, k in enumerate(sku_uniques)}
            self.familia_map = {k: int(i) for i, k in enumerate(fam_uniques)}
            d["Empresa_Cod"] = emp_codes
            d["SKU_Cod"] = sku_codes
            d["Familia_Cod"] = fam_codes
        else:
            d["Empresa_Cod"] = d["Empresa"].map(self.empresa_map).fillna(-1).astype(int)
            d["SKU_Cod"] = d["SKU"].map(self.sku_map).fillna(-1).astype(int)
            d["Familia_Cod"] = d["Familia"].map(self.familia_map).fillna(-1).astype(int)

        lags = list(dict.fromkeys([h, h + 1, h + 2, 12]))  # sin repetir el 12 si h >= 10
        for lag in lags:
            d[f"Lag{lag}"] = g.shift(lag)

        base = g.shift(h)
        d["MA3"] = base.groupby([d["Empresa"], d["SKU"]]).transform(lambda s: s.rolling(3, min_periods=1).mean())
        d["MA6"] = base.groupby([d["Empresa"], d["SKU"]]).transform(lambda s: s.rolling(6, min_periods=1).mean())
        d["STD6"] = base.groupby([d["Empresa"], d["SKU"]]).transform(lambda s: s.rolling(6, min_periods=2).std())

        d["Ratio_Estacional"] = d["Lag12"] / (d["MA6"] + 1)
        d["Antiguedad"] = d.groupby(["Empresa", "SKU"]).cumcount()

        self.features = [
            "Mes", "Trimestre", "Mes_sin", "Mes_cos", "Empresa_Cod", "SKU_Cod",
            "Familia_Cod", *[f"Lag{lag}" for lag in lags],
            "MA3", "MA6", "STD6", "Ratio_Estacional", "Antiguedad",
        ]
        return d

    def ingenieria_caracteristicas(self, df):
        d = self._construir_features(df, fit_encoders=True)
        self.datos = d
        return d

    # -----------------------------------------------------------------
    # 3. ENTRENAMIENTO, BASELINES Y MÉTRICAS (BACKTEST)
    # -----------------------------------------------------------------
    def entrenar_y_evaluar(self):
        d = self.datos
        fechas = np.sort(d["Fecha"].unique())
        minimo = 2 * self.h + 3  # h meses de prueba, h de rezago y algo con qué entrenar
        if len(fechas) < minimo:
            raise ValueError(
                f"Para pronosticar {self.h} meses hacen falta al menos {minimo} meses de ventas y el archivo tiene {len(fechas)}."
            )

        inicio_test = fechas[-self.h]
        ultimo_train = fechas[-self.h - 1]

        train = d[d["Fecha"] < inicio_test].dropna(subset=[f"Lag{self.h}"])
        test = d[d["Fecha"] >= inicio_test].copy()

        self.modelo = xgb.XGBRegressor(**self.xgb_params)
        self.modelo.fit(train[self.features], train["Demanda"])
        test["Pred_ML"] = np.maximum(self.modelo.predict(test[self.features]), 0)

        # Baselines (usan solo datos hasta ultimo_train)
        hist = d[d["Fecha"] <= ultimo_train]
        ult = hist[hist["Fecha"] == ultimo_train].groupby(["Empresa", "SKU"])["Demanda"].last()
        ma3 = (
            hist[hist["Fecha"] > pd.Timestamp(ultimo_train) - pd.DateOffset(months=3)]
            .groupby(["Empresa", "SKU"])["Demanda"]
            .mean()
        )
        test = test.set_index(["Empresa", "SKU"])
        test["Pred_Naive"] = ult
        test["Pred_MA3"] = ma3
        test = test.reset_index()
        test["Pred_Naive_Est"] = test["Lag12"].fillna(test["Pred_MA3"])
        for c in ["Pred_Naive", "Pred_MA3", "Pred_Naive_Est"]:
            test[c] = test[c].fillna(0)

        self.train, self.test = train, test

        denom = (
            d[d["Fecha"] <= ultimo_train]
            .groupby(["Empresa", "SKU"])["Demanda"]
            .apply(lambda s: np.mean(np.abs(np.diff(s.values))) if len(s) > 1 else np.nan)
        )

        modelos = [
            ("ML Global (XGBoost)", "Pred_ML"),
            ("Naïve Simple", "Pred_Naive"),
            ("Promedio Móvil (3M)", "Pred_MA3"),
            ("Naïve Estacional (t-12)", "Pred_Naive_Est"),
        ]

        def metricas(t):
            filas = []
            for nombre, col in modelos:
                y, p = t["Demanda"].values, t[col].values
                err = np.abs(y - p)
                mask = y > 0
                mape = float(np.mean(err[mask] / y[mask]) * 100) if mask.any() else 0.0
                wape = float(err.sum() / y.sum() * 100) if y.sum() > 0 else 0.0
                mae = float(err.mean())
                mase_sku = (t.assign(e=err).groupby(["Empresa", "SKU"])["e"].mean() / denom).replace([np.inf, -np.inf], np.nan)
                mase = float(mase_sku.mean()) if not mase_sku.dropna().empty else 0.0
                sesgo = float((p.sum() - y.sum()) / y.sum() * 100) if y.sum() > 0 else 0.0
                filas.append({
                    "Modelo": nombre,
                    "MAPE (%)": round(mape, 2),
                    "WAPE (%)": round(wape, 2),
                    "MAE (Unid)": round(mae, 2),
                    "MASE": round(mase, 2),
                    "Sesgo (%)": round(sesgo, 2),
                })
            return pd.DataFrame(filas)

        res_global = metricas(test)
        res_por_empresa = {emp: metricas(t) for emp, t in test.groupby("Empresa")}

        info_split = {
            "train_inicio": pd.Timestamp(fechas[0]).strftime("%Y-%m"),
            "train_fin": pd.Timestamp(ultimo_train).strftime("%Y-%m"),
            "train_filas": int(len(train)),
            "test_inicio": pd.Timestamp(inicio_test).strftime("%Y-%m"),
            "test_fin": pd.Timestamp(fechas[-1]).strftime("%Y-%m"),
            "test_filas": int(len(test)),
        }

        return test, res_global, res_por_empresa, info_split

    # -----------------------------------------------------------------
    # 4. PRONÓSTICO FUTURO (SIGUIENTES 'h' MESES)
    # -----------------------------------------------------------------
    def predecir_futuro(self, df_limpio):
        """
        Re-entrena XGBoost con toda la historia disponible y proyecta los
        siguientes 'h' meses posteriores al último mes del archivo.
        """
        train_full = self.datos.dropna(subset=[f"Lag{self.h}"])
        self.modelo_futuro = xgb.XGBRegressor(**self.xgb_params)
        self.modelo_futuro.fit(train_full[self.features], train_full["Demanda"])

        fecha_max = df_limpio["Fecha"].max()
        fechas_futuras = pd.date_range(fecha_max + pd.DateOffset(months=1), periods=self.h, freq="MS")

        pares = df_limpio[["Empresa", "SKU", "Descripcion"]].drop_duplicates()
        fut_rows = []
        for f in fechas_futuras:
            bloque = pares.copy()
            bloque["Fecha"] = f
            bloque["Demanda"] = np.nan
            fut_rows.append(bloque)
        df_fut_raw = pd.concat(fut_rows, ignore_index=True)

        df_extendido = pd.concat([df_limpio, df_fut_raw], ignore_index=True)
        df_extendido = df_extendido.sort_values(["Empresa", "SKU", "Fecha"]).reset_index(drop=True)

        df_ext_feat = self._construir_features(df_extendido, fit_encoders=False)
        futuro = df_ext_feat[df_ext_feat["Fecha"] > fecha_max].copy()
        futuro["Pred_ML"] = np.maximum(self.modelo_futuro.predict(futuro[self.features]), 0)

        # Baselines de referencia para el futuro (usando últimos meses reales)
        ma3_hist = (
            df_limpio[df_limpio["Fecha"] > fecha_max - pd.DateOffset(months=3)]
            .groupby(["Empresa", "SKU"])["Demanda"]
            .mean()
        )
        futuro = futuro.set_index(["Empresa", "SKU"])
        futuro["Pred_MA3"] = ma3_hist
        futuro = futuro.reset_index()
        futuro["Pred_Naive_Est"] = futuro["Lag12"].fillna(futuro["Pred_MA3"]).fillna(0)
        futuro["Pred_MA3"] = futuro["Pred_MA3"].fillna(0)

        return futuro


# =====================================================================
# 5. FUNCIONES DE ANÁLISIS EXPLORATORIO (MISMA LÓGICA QUE mvp.py)
# =====================================================================
def clasificar_demanda(df):
    filas = []
    for (emp, sku), g in df.groupby(["Empresa", "SKU"]):
        dem = g["Demanda"].values
        positivos = dem[dem > 0]
        n_per, n_dem = len(dem), len(positivos)
        adi = n_per / n_dem if n_dem > 0 else np.inf
        cv2 = (positivos.std() / positivos.mean()) ** 2 if n_dem > 1 else 0
        if adi < 1.32 and cv2 < 0.49:
            patron = "Suave (Regular)"
        elif adi < 1.32:
            patron = "Errática"
        elif cv2 < 0.49:
            patron = "Intermitente"
        else:
            patron = "Irregular (Lumpy)"
        filas.append({
            "Empresa": emp,
            "SKU": sku,
            "Descripcion": g["Descripcion"].iloc[0],
            "Meses_Historia": int(n_per),
            "Meses_con_Pedido": int(n_dem),
            "ADI": round(float(adi), 2) if np.isfinite(adi) else 999.0,
            "CV2": round(float(cv2), 2),
            "Patron_Demanda": patron,
            "Demanda_Total": int(dem.sum()),
        })
    return pd.DataFrame(filas)


def detectar_atipicos(df, umbral=3.5):
    filas = []
    for (emp, sku), g in df.groupby(["Empresa", "SKU"]):
        dem = g["Demanda"].values
        med = np.median(dem)
        mad = np.median(np.abs(dem - med))
        if mad == 0:
            mad = np.mean(np.abs(dem - med))
        if mad == 0:
            continue
        z = 0.6745 * (dem - med) / mad
        for (_, fila), zm in zip(g.iterrows(), z):
            if abs(zm) > umbral:
                filas.append({
                    "Empresa": emp,
                    "SKU": sku,
                    "Descripcion": fila["Descripcion"],
                    "Fecha": fila["Fecha"].strftime("%Y-%m"),
                    "Demanda": int(fila["Demanda"]),
                    "Mediana_SKU": int(med),
                    "Z_Modificado": round(float(zm), 2),
                })
    return pd.DataFrame(filas)

