"""Lectura de PDFs con PyMuPDF (sin OCR).

Las resoluciones de la SPC-INDECOPI tienen una plantilla fija:
- cabecera en letra pequeña (Tribunal, Sala, RESOLUCIÓN, EXPEDIENTE) repetida en cada página;
- pie de página institucional (M-SPC..., INSTITUTO NACIONAL..., Calle De la Prosa..., E-mail...);
- notas al pie y sus llamadas (superíndices) en letra de 4 a 8 pt;
- cuerpo del documento en 10 a 12 pt.

Para que el corte de secciones y el LLM reciban un texto limpio se conserva:
- la cabecera de la PRIMERA página (trae el número de resolución);
- todo el texto con tamaño de letra >= TAM_MIN_CUERPO.
Se descartan cabeceras repetidas, pies de página y notas al pie.
"""
from __future__ import annotations

import re
from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:  # versiones antiguas
    import fitz

TAM_MIN_CUERPO = 9.5      # pt: por debajo es nota al pie, superíndice, cabecera o pie
FRACCION_CABECERA = 0.16  # parte superior de la página 1 que se conserva completa


def _lineas_pagina(page, es_primera: bool) -> list[str]:
    """Reconstruye las líneas por POSICIÓN (y, x) y no por bloques de PyMuPDF.

    PyMuPDF separa en bloques distintos el texto alineado con tabulaciones
    ("DENUNCIANTE", ":", "NOMBRE") y la numeración de párrafos ("1." / "Mediante...").
    Agrupando los fragmentos que comparten altura se recupera la línea visual.
    """
    alto = page.rect.height
    frags = []  # (y_centro, x0, x1, alto_letra, texto)
    for bloque in page.get_text("dict")["blocks"]:
        if bloque.get("type") != 0:  # 0 = texto, 1 = imagen
            continue
        for linea in bloque["lines"]:
            for s in linea["spans"]:
                texto = s["text"]
                if not texto.strip():
                    continue
                x0, y0, x1, y1 = s.get("bbox", linea["bbox"])
                en_cabecera = es_primera and y0 < alto * FRACCION_CABECERA
                if en_cabecera or s["size"] >= TAM_MIN_CUERPO:
                    frags.append(((y0 + y1) / 2, x0, x1, s["size"], texto))

    frags.sort(key=lambda f: (f[0], f[1]))
    filas: list[list] = []
    for f in frags:
        # misma fila si el centro vertical está a menos de media altura de letra
        if filas and abs(f[0] - filas[-1][0][0]) <= max(f[3], filas[-1][0][3]) * 0.5:
            filas[-1].append(f)
        else:
            filas.append([f])

    lineas: list[str] = []
    for fila in filas:
        fila.sort(key=lambda f: f[1])
        texto = ""
        x_fin = None
        for _, x0, x1, tam, t in fila:
            if texto and x_fin is not None and x0 - x_fin > tam * 0.15 \
                    and not texto.endswith(" ") and not t.startswith(" "):
                texto += " "
            texto += t
            x_fin = x1
        texto = texto.strip()
        if texto:
            lineas.append(texto)
    return lineas


def _limpiar(texto: str) -> str:
    texto = texto.replace("\u00a0", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r" +([.,;:])", r"\1", texto)  # "notarialmente ." -> "notarialmente."
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def leer_pdf(ruta: Path) -> str | None:
    """Devuelve el texto limpio del PDF, o None si no tiene capa de texto.

    Lanza FileNotFoundError si la ruta no existe, para no confundir
    un nombre mal escrito con un PDF escaneado (estado sin_texto).
    """
    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el archivo: {ruta}")

    try:
        with fitz.open(ruta) as doc:
            crudo = "\n".join(page.get_text("text") for page in doc).strip()
            if not crudo:
                return None
            lineas: list[str] = []
            for i, page in enumerate(doc):
                lineas.extend(_lineas_pagina(page, es_primera=(i == 0)))
    except Exception:
        return None

    limpio = _limpiar("\n".join(lineas))
    # Si el filtro por tamaño dejara el texto vacío (otra plantilla), se usa el crudo.
    return limpio or _limpiar(crudo)