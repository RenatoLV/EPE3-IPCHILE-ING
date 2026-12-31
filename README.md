# NexaFlow

Predice la demanda diaria de cuatro rutas de reparto en Coquimbo y la muestra en un mapa por sector. Proyecto académico de IPCHILE, hecho con scikit-learn, FastAPI y Flask.

**Usa datos sintéticos:** no representa resultados de una empresa real. No predice productos individuales ni optimiza rutas.

![Interfaz de NexaFlow](artifacts/interfaz.png)

## Inicio rápido en Windows

Entorno de referencia: Python 3.12. Desde esta carpeta, la preparación automática instala dependencias, entrena y ejecuta pruebas:

```powershell
.\instalar.ps1
.\iniciar.ps1
```

`iniciar.ps1` levanta ambos servicios, comprueba una predicción por HTTP y abre el navegador. Mantén esa terminal abierta. **Ctrl+C detiene ambos procesos.** Si el puerto 5000 u 8000 está ocupado, informa el problema sin detener procesos ajenos. Los registros se guardan en `logs/`.

`requirements-lock.txt` conserva las versiones completas verificadas, incluidas las dependencias transitivas. El instalador usa ese archivo. `requirements.txt` enumera las dependencias directas del proyecto.

Para comprobar el arranque y apagado sin dejar servicios activos:

```powershell
.\iniciar.ps1 -Comprobar
```

Si PowerShell restringe scripts, puedes usar directamente `.\.venv\Scripts\python.exe run.py --open` después de preparar el entorno con los comandos manuales siguientes. No es necesario cambiar la política de ejecución del equipo.

### Instalación manual

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe train_model.py
.\.venv\Scripts\python.exe -m pytest -q
```

Terminal 1, API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Terminal 2, interfaz:

```powershell
.\.venv\Scripts\python.exe app.py
```

Abre http://127.0.0.1:5000 para la interfaz y http://127.0.0.1:8000/docs para la documentación interactiva. La web envía solicitudes HTTP a FastAPI. El modelo se carga una sola vez al arrancar la API. Si entrenas nuevamente, reinicia la API.

Terminal 3, evidencia de carga:

```powershell
.\.venv\Scripts\python.exe benchmark.py
```

Para generar tres ejemplos de predicción, deja la aplicación iniciada y usa otra terminal:

```powershell
.\.venv\Scripts\python.exe ejemplos_operativos.py
```

Las respuestas quedan en `artifacts/ejemplos_operativos.json`.

## Contrato de la API

`POST /predict`, cuerpo JSON:

```json
{"zona":1,"dia_semana":5,"mes":12,"promocion":1,"demanda_lag7":95.0}
```

Campos enteros: zona 1–4, día 0–6 (lunes–domingo), mes 1–12, promoción 0–1. Demanda histórica numérica, finita y entre 0 y 100000 unidades. El máximo es una restricción técnica del prototipo y debe ajustarse con la empresa. Se rechazan claves adicionales. Respuesta válida 200 con `prediccion_demanda`, `unidad`, `modelo` y `datos`; entrada inválida 422; modelo ausente 503. La interfaz traduce las entradas inválidas a un mensaje y estado 400, y los problemas del servicio a 503.

```powershell
$body = @{zona=1;dia_semana=5;mes=12;promocion=1;demanda_lag7=95.0} | ConvertTo-Json
Invoke-RestMethod http://127.0.0.1:8000/predict -Method Post -ContentType 'application/json' -Body $body
```

`GET /health` en FastAPI devuelve 200 si el modelo está cargado, 503 si falta. `GET /health` en Flask consulta a FastAPI con un timeout de un segundo y devuelve `{"servicio":"web","api":"ok"}` o `{"servicio":"web","api":"caida"}` con estado 503. `/docs` funciona sin internet e incluye una prueba interactiva; `/openapi.json` entrega el esquema generado por FastAPI. Cada `POST /predict` válido se registra como JSON en stdout del servicio API. No cargues archivos pickle de procedencia desconocida.

## Archivos

- `train_model.py`: genera 2 años sintéticos en 4 rutas y desagrega los totales entre 8 sectores referenciales. Compara regresión lineal y 4 configuraciones Random Forest, usa 5 ventanas temporales y reserva el último 20% para test.
- `api.py`, `templates/api_docs.html`: API FastAPI, validación Pydantic y documentación interactiva autónoma.
- `app.py`, `templates/index.html`: interfaz Flask adaptable a móviles, historial sintético y métricas visibles. El gráfico usa Chart.js por CDN cuando está disponible y un SVG local cuando no hay acceso a internet.
- `test_app.py`: pruebas de entradas, integración, disponibilidad y separación temporal.
- `benchmark.py`: 100 solicitudes con concurrencia 10 a cada servicio local.
- `run.py`, `iniciar.ps1`, `instalar.ps1`: preparación, arranque supervisado y verificación real del flujo HTTP.
- `data/demanda_sintetica.csv`: demanda diaria agregada por ruta, reproducible con semilla 42.
- `data/demanda_sector_sintetica.csv`: desagregación sectorial; la suma por fecha y ruta conserva el total agregado.
- `data/sectores_coquimbo.csv`: catálogo de ocho sectores, coordenadas WGS84 y ponderaciones sintéticas.
- `artifacts/`: métricas, predicciones por fila, pruebas, medición de carga y evidencias.
- `entregables/`: maqueta del informe en Word/PDF y presentación editable.
- `PROTOCOLO_USABILIDAD.md`: tarea de 5 minutos y tabla vacía para 3–5 participantes reales.
- `CHECKLIST_ENTREGA_FINAL.md`: portada, capturas, EPE 2, GitHub y ensayo desde otro equipo.

Los rezagos del test usan observaciones reales del pasado simulado. El protocolo representa una predicción diaria con datos disponibles, no un pronóstico de varios meses emitido de una sola vez. El generador es aditivo y puede favorecer modelos simples. MAE y RMSE corresponden a regresión; Precision, Recall y F1 no aplican al objetivo continuo.

La interfaz presenta cuatro rutas referenciales para contextualizar el caso en Coquimbo: Centro y Guayacán, Peñuelas y La Herradura, Tierras Blancas, y Parte Alta y San Juan. El calendario deriva día de semana y mes para la API. Estas rutas no representan una división comercial real ni datos reales de demanda; deben reemplazarse o validarse antes de utilizar registros empresariales.

La cifra muestra ± RMSE de test como referencia de error típico aproximado. **No es un intervalo de confianza.** La recomendación compara la predicción con el promedio de los últimos 21 registros sintéticos de la ruta. El gráfico muestra esos registros de 2024 y un punto de escenario elegido por el usuario, que puede pertenecer a otra fecha y no es una continuación temporal del historial.

El mapa de calor representa el promedio de los últimos 30 días sintéticos para Centro, Guayacán, El Llano, Peñuelas, La Herradura, Tierras Blancas, Parte Alta y San Juan. Las coordenadas son puntos de referencia: La Herradura y Tierras Blancas se contrastaron con cartografía pública; los otros puntos son aproximaciones académicas dentro del sector. No son límites oficiales, direcciones de clientes ni mediciones reales. Para una implementación empresarial deben reemplazarse por centroides o recorridos autorizados del ERP/WMS o sistema de despacho.

La tabla completa, el carácter de cada punto y las fuentes están en [documentacion/COORDENADAS_REFERENCIALES.md](documentacion/COORDENADAS_REFERENCIALES.md).

## Entregables de la EPE 3

- [Informe editable en Word](entregables/Maqueta_Informe_EPE3.docx)
- [Informe en PDF](entregables/Maqueta_Informe_EPE3.pdf)
- [Presentación ejecutiva en PowerPoint](entregables/Presentacion_EPE3.pptx)

La [pauta de la actividad](documentacion/P_ACTIVIDAD_2024_VF.pdf) está en el repositorio, y las capturas del 16 de septiembre de 2026 están en [artifacts/](artifacts/). Los pendientes de la entrega están en [CHECKLIST_ENTREGA_FINAL.md](CHECKLIST_ENTREGA_FINAL.md).

## Docker

Si Docker Desktop está instalado y en ejecución, este proyecto puede levantarse sin crear un entorno Python local:

```powershell
docker compose up --build
```

Abre `http://127.0.0.1:5000` y `http://127.0.0.1:8000/docs`. Confirma que ambos servicios están saludables con `docker compose ps` y detén los contenedores con `docker compose down`. La configuración crea el conjunto y modelo sintéticos durante la construcción. Si incorporas datos reales, no los copies al contenedor ni al repositorio sin autorización.

[CONFIGURACION_ENTREGA.md](CONFIGURACION_ENTREGA.md) reúne los comandos de demostración y el formato que necesitan los datos reales. Para continuar en otro computador, sigue [TRASPASO_OTRO_EQUIPO.md](TRASPASO_OTRO_EQUIPO.md).

## Fuentes técnicas

- Scikit-learn: https://scikit-learn.org/stable/modules/cross_validation.html
- FastAPI: https://fastapi.tiangolo.com/tutorial/body/
- Flask: https://flask.palletsprojects.com/en/stable/quickstart/
