# -*- coding: utf-8 -*-
"""
Servidor local de TextilERP. No guarda nada entre peticiones: cada cálculo
recibe su archivo y devuelve su resultado, así que no se mezclan usuarios.
"""
import os
import tempfile
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

import motor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = FastAPI(title="TextilERP")
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")


@app.get("/")
def inicio():
    with open(os.path.join(BASE_DIR, "index.html"), encoding="utf-8") as f:
        # Le dice a la página que calcule aquí y no en el navegador
        return HTMLResponse(f.read().replace("<html", "<html data-servidor", 1))


def _con_archivo(archivo, funcion, *args):
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = os.path.join(carpeta, "datos")
        with open(ruta, "wb") as f:
            f.write(archivo.file.read())
        try:
            return Response(funcion(ruta, *args), media_type="application/json")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/leer")
def leer(
    archivo: UploadFile = File(...),
    dia_primero: Optional[bool] = Form(None),
    mapa: Optional[str] = Form(None),
):
    return _con_archivo(archivo, motor.leer, dia_primero, mapa)


@app.post("/api/calcular")
def calcular(
    archivo: UploadFile = File(...),
    horizonte: int = Form(3, ge=1, le=12),
    dia_primero: Optional[bool] = Form(None),
    mapa: Optional[str] = Form(None),
):
    return _con_archivo(archivo, motor.calcular, horizonte, dia_primero, mapa)


if __name__ == "__main__":
    import threading
    import webbrowser

    import uvicorn

    threading.Timer(1.5, webbrowser.open, ["http://localhost:8000"]).start()
    uvicorn.run(app, port=8000)
