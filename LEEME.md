## Acciones del CLI

El comando principal se define en `mi_pipeline/__main__.py`. Este archivo convierte el paquete `mi_pipeline` en una aplicación ejecutable:

```bash
python -m mi_pipeline
```

Cada subcomando llama a una etapa del pipeline implementada en `mi_pipeline/orquestacion/lote.py`.

### Subcomandos

| Acción | Comando | Qué hace |
|---|---|---|
| Cargar | `python -m mi_pipeline cargar --entrada insumos --salida resultados` | Lee los PDFs de la carpeta de entrada, extrae el texto crudo y lo guarda en SQLite. |
| Extraer | `python -m mi_pipeline extraer --salida resultados` | Aplica regex sobre el texto cargado para obtener metadatos y cortar la sección de antecedentes. |
| Clasificar | `python -m mi_pipeline clasificar --salida resultados` | Envía los antecedentes al modelo de NVIDIA NIM y guarda el motivo clasificado. |
| Reporte | `python -m mi_pipeline reporte --salida resultados --entrada insumos` | Genera `resultados/reporte.html` desde la base SQLite. |
| Todo | `python -m mi_pipeline todo --entrada insumos --salida resultados` | Ejecuta cargar, extraer, clasificar y reporte en secuencia. |
| Uno | `python -m mi_pipeline uno --archivo insumos/RES-001.pdf --salida resultados` | Procesa un solo PDF de punta a punta. |

### Banderas principales

| Bandera | Significado |
|---|---|
| `--entrada` | Carpeta donde están los PDFs. Por defecto: `insumos`. Si los PDFs están en `data/`, usar `--entrada data`. |
| `--salida` | Carpeta donde se generan `resoluciones.sqlite`, `reporte.html` y `registro.jsonl`. Por defecto: `resultados`. |
| `--forzar` | Fuerza reprocesamiento. En `cargar` recarga PDFs ya existentes; en `extraer` vuelve a aplicar regex; en `clasificar` vuelve a llamar al LLM incluso si ya hay motivo. |
| `--sin-llm` | Disponible en `todo` y `uno`. Ejecuta el flujo sin llamar a NVIDIA. |

### Ejemplos

Corrida completa normal:

```bash
python -m mi_pipeline cargar    --entrada insumos --salida resultados
python -m mi_pipeline extraer   --salida resultados
python -m mi_pipeline clasificar --salida resultados
python -m mi_pipeline reporte   --salida resultados --entrada insumos
```

Corrida rápida sin LLM:

```bash
python -m mi_pipeline todo --entrada insumos --salida resultados --sin-llm
```

Procesar un solo PDF:

```bash
python -m mi_pipeline uno --archivo insumos/RES-001.pdf --salida resultados
```

Reprocesar todo desde cero:

```bash
python -m mi_pipeline todo --entrada insumos --salida resultados --forzar
```

## Estructura del proyecto

```text
extraccion-documental-e06/
├─ README.md
├─ LEEME.md
├─ .env
├─ .gitignore
├─ insumos/
├─ resultados/
├─ documentacion/
└─ mi_pipeline/
   ├─ __init__.py
   ├─ __main__.py
   ├─ documento.py
   ├─ config/
   │  ├─ pipeline.yaml
   │  └─ secretos.py
   ├─ ingesta/
   │  └─ leer_pdf.py
   ├─ extraccion/
   │  ├─ seccion.py
   │  └─ encabezado.py
   ├─ llm/
   │  ├─ esquema.py
   │  ├─ cliente_nvidia.py
   │  └─ extraer.py
   ├─ almacenamiento/
   │  ├─ db.py
   │  └─ reporte.py
   ├─ monitoreo/
   │  └─ registro.py
   ├─ calidad/
   │  └─ validar.py
   ├─ orquestacion/
   │  └─ lote.py
   └─ tests/
      ├─ test_seccion.py
      ├─ test_encabezado.py
      └─ test_db.py
```

## Descripción de archivos

### Archivos raíz

| Archivo | Función |
|---|---|
| `README.md` | Documentación principal del proyecto: descripción, comandos y estructura. |
| `LEEME.md` | Documento alternativo con instrucciones de lectura, si el curso lo solicita. |
| `.env` | Variables reales como `NVIDIA_API_KEY`. No debe subirse a Git. |
| `.gitignore` | Evita subir `.env`, entornos virtuales, bases SQLite, logs y archivos generados. |
| `insumos/` | Carpeta con los PDFs de resoluciones que se van a procesar. |
| `resultados/` | Carpeta generada con `resoluciones.sqlite`, `reporte.html` y `registro.jsonl`. |
| `documentacion/` | Actas, acuerdos de equipo o documentación adicional. |

### Paquete `mi_pipeline`

| Archivo | Función |
|---|---|
| `__init__.py` | Marca la carpeta `mi_pipeline` como paquete Python. |
| `__main__.py` | Punto de entrada del CLI. Define los comandos `cargar`, `extraer`, `clasificar`, `reporte`, `todo` y `uno`. |
| `documento.py` | Define la estructura `Documento`, que representa una resolución dentro del pipeline. |

### Configuración

| Archivo | Función |
|---|---|
| `config/pipeline.yaml` | Configuración editable del pipeline: rutas, modelo, límites, etc. |
| `config/secretos.py` | Carga variables desde `.env`, por ejemplo `NVIDIA_API_KEY` y `NVIDIA_MODEL`. |

### Ingesta

| Archivo | Función |
|---|---|
| `ingesta/leer_pdf.py` | Lee PDFs con PyMuPDF y devuelve el texto crudo. Si el PDF no tiene texto legible, devuelve `None`. |

### Extracción

| Archivo | Función |
|---|---|
| `extraccion/seccion.py` | Detecta encabezados normalizados, busca la sección `ANTECEDENTES` y la corta hasta `ANÁLISIS` o equivalentes. También devuelve el encabezado previo. |
| `extraccion/encabezado.py` | Extrae del encabezado el número de resolución, fecha, denunciante y denunciado usando regex. |

### LLM / NVIDIA

| Archivo | Función |
|---|---|
| `llm/esquema.py` | Contiene la taxonomía de motivos y el modelo Pydantic que valida la respuesta del LLM. |
| `llm/cliente_nvidia.py` | Llama a la API de NVIDIA NIM usando `requests` y la key del `.env`. |
| `llm/extraer.py` | Construye el prompt, llama al modelo, interpreta el JSON y devuelve el motivo o un mensaje de error. |

### Almacenamiento

| Archivo | Función |
|---|---|
| `almacenamiento/db.py` | Maneja SQLite: crea la tabla, inserta/actualiza filas, consulta por estado y expone funciones para las etapas. |
| `almacenamiento/reporte.py` | Genera el reporte HTML visual desde la base de datos. |

### Monitoreo

| Archivo | Función |
|---|---|
| `monitoreo/registro.py` | Escribe `resultados/registro.jsonl` con eventos simples: ubicación, estado, tiempo y error. No guarda texto ni datos personales. |

### Calidad

| Archivo | Función |
|---|---|
| `calidad/validar.py` | Genera un resumen de estados, porcentaje de antecedentes, porcentaje de motivos y errores frecuentes. |

### Orquestación

| Archivo | Función |
|---|---|
| `orquestacion/lote.py` | Implementa las etapas `etapa_cargar`, `etapa_extraer`, `etapa_clasificar`, `etapa_reporte`, `correr_todo` y `procesar_uno`. |

### Pruebas

| Archivo | Función |
|---|---|
| `tests/test_seccion.py` | Prueba el corte de antecedentes y encabezados. |
| `tests/test_encabezado.py` | Prueba la extracción de metadatos del encabezado. |
| `tests/test_db.py` | Prueba la creación de la base, inserción y actualización de estados. |

## Estados posibles

| Estado | Significado |
|---|---|
| `cargado` | El PDF fue leído y tiene texto, pero aún no se aplicó regex. |
| `extraido` | Se extrajeron metadatos y antecedentes, pero falta clasificación IA. |
| `ok` | La resolución tiene motivo clasificado por IA. |
| `sin_texto` | El PDF no tiene capa de texto legible. |
| `sin_antecedentes` | No se encontró la sección de antecedentes. |
| `error_llm` | Falló la llamada a NVIDIA o la respuesta no fue válida. |

## Visualizar el reporte

Una vez generado `resultados/reporte.html`, abrirlo en el navegador:

```bash
# Windows
start resultados\reporte.html

# Linux
xdg-open resultados/reporte.html

# macOS
open resultados/reporte.html
```

Comando universal con Python:

```bash
python -c "import webbrowser; from pathlib import Path; webbrowser.open(Path('resultados/reporte.html').resolve().as_uri())"
```