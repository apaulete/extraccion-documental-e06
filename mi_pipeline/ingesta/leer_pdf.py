from __future__ import annotations
from pathlib import Path
import fitz  # pymupdf

def leer_pdf(ruta: Path) -> str | None:
    try:
        with fitz.open(ruta) as doc:
            texto = "\n".join(page.get_text("text") for page in doc)
        return texto.strip() or None
    except Exception:
        return None