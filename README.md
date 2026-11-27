# Extracción documental de resoluciones INDECOPI - Equipo 06

## Descripción del proyecto

Pipeline documental para procesar resoluciones INDECOPI en PDF, sin scraping y sin OCR.

El sistema carga PDFs, extrae el texto, obtiene metadatos del encabezado mediante regex, corta la sección de antecedentes y clasifica el motivo del reclamo usando un modelo de NVIDIA NIM. Los resultados se guardan en SQLite y se visualizan en un reporte HTML.

## Flujo por etapas

1. **cargar**: lee los PDFs y guarda el texto crudo en SQLite.
2. **extraer**: obtiene número de resolución, fecha, denunciante, denunciado y antecedentes.
3. **clasificar**: clasifica el motivo del reclamo usando IA.
4. **reporte**: genera un HTML visual para revisar resultados.

## Requisitos

- Python 3.10 o superior.
- Dependencias:

```bash
pip install pymupdf requests pydantic pytest
```

## Corrida

```bash
python -m mi_pipeline cargar    --entrada insumos --salida resultados
python -m mi_pipeline extraer   --salida resultados
python -m mi_pipeline clasificar --salida resultados
python -m mi_pipeline reporte   --salida resultados --entrada insumos
```

## Visualizar el reporte

Una vez generado `resultados/reporte.html`, abrirlo en el navegador:

```bash
# Windows
start resultados\reporte.html

# Linux
xdg-open resultados/reporte.html
```
