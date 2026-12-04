# TextilERP

Pronostica cuántas unidades se venderán de cada producto textil en los próximos meses, a partir del historial de ventas.

## Abrirlo

- **En la web:** la página calcula dentro del navegador y los datos no salen del equipo. La primera vez tarda cerca de medio minuto en preparar el motor.
- **En tu computadora (Windows):** doble clic en `iniciar.bat`. Necesita Python 3.10 o superior. Después de la primera vez funciona sin internet.

## Archivo de ventas

Un Excel (`.xlsx`) o CSV con las columnas Empresa, SKU, Fecha y Demanda, en cualquier orden. Descripcion es opcional. También acepta el formato Maestros, con hojas de ventas y de SKU por empresa.

## Archivos

| Archivo | Qué hace |
| --- | --- |
| `predictor_service.py` | Lee las ventas, entrena XGBoost, mide su error y pronostica |
| `motor.py` | Entrega los resultados a la pantalla |
| `app.py` | Servidor local |
| `index.html`, `static/` | Pantalla |
| `mvp.py` | Primera versión, hecha en Colab |
| `test_motor.py` | Pruebas: `pip install pytest httpx` y `python -m pytest` |

La versión web y la local usan el mismo código y la misma versión de XGBoost. Pueden diferir en menos de 1 %, porque el sorteo interno de XGBoost cambia según el sistema.
