# TextilERP

Pronostica cuántas unidades se venderán de cada producto textil en los próximos meses, a partir del historial de ventas.

## Abrirlo

- **En la web:** la página calcula dentro del navegador y los datos no salen del equipo. La primera vez tarda cerca de medio minuto en preparar el motor.
- **En tu computadora (Windows):** doble clic en `iniciar.bat`. Necesita Python 3.10 o superior. Después de la primera vez funciona sin internet.

## Archivo de ventas

Cualquier archivo con una tabla de fechas y cantidades vendidas: Excel (xlsx, xlsm, xlsb, xls, ods), CSV, TXT, PDF con texto, Word, PowerPoint, JSON, XML, HTML, SQL, SQLite o un ZIP con alguno de ellos. Las columnas pueden tener cualquier nombre y orden, y los meses pueden estar en columnas. Si algo no queda claro, la pantalla pregunta. No lee fotos ni escaneos.

## Archivos

| Archivo | Qué hace |
| --- | --- |
| `lector.py` | Abre el archivo y encuentra las ventas |
| `predictor_service.py` | Entrena XGBoost, mide su error y pronostica |
| `motor.py` | Entrega los resultados a la pantalla |
| `app.py` | Servidor local |
| `index.html`, `static/` | Pantalla |
| `mvp.py` | Primera versión, hecha en Colab |
| `test_*.py` | Pruebas: `pip install pytest httpx openpyxl` y `python -m pytest` |

La versión web y la local usan el mismo código y la misma versión de XGBoost. Pueden diferir en menos de 1 %, porque el sorteo interno de XGBoost cambia según el sistema.
