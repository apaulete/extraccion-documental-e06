"""Corte de secciones por encabezado. Adaptado de patrones MinerU (markdown) a texto plano.
Se normaliza cada línea a MAYÚSCULAS sin tildes y se compara contra los patrones por línea.
"""
from __future__ import annotations
import re
import unicodedata

# Prefijo: (# opcional) + (numeración opcional) + (basura hasta 8 chars opcional)
_PREFIJO = r'(?:#{1,6}\s*)?(?:(?:[IVXLCDM]+|[ivxlcdm]+|\d+)[\.\)]?\s*)?(?:[^\n]{0,8}\s*)?'
_SUFIJO    = r'\s*[:\-]?\s*$'      # : opcional, fin de línea
_SUFIJO_EX = r'\s*\.\s*-\s*$'      # .- obligatorio
_SUFIJO_FB = r'\s*:\s*'            # : obligatorio (fallback)

def _lista(palabras: list[str], sufijo: str) -> list[str]:
    return [_PREFIJO + p + sufijo for p in palabras]

_ANT = ["ANTECEDENTES", "HECHOS", "CUESTIONES PREVIAS", "CUESTION PREVIA"]
SECCION_ANTECEDENTES = (
    _lista(_ANT, _SUFIJO) + _lista(_ANT, _SUFIJO_EX)
    + _lista(["MATERIA", "MATERIAS"], _SUFIJO_FB)
)

_ANA = ["ANALISIS", "ANALISIS DE LAS CUESTIONES EN DISCUSION",
        "ANALISIS DE LA CUESTION EN DISCUSION", "ANALISIS DEL CASO",
        "CUESTIONES EN DISCUSION", "CUESTION EN DISCUSION"]
SECCION_ANALISIS = _lista(_ANA, _SUFIJO) + _lista(_ANA, _SUFIJO_EX)

_RES = ["DECISION DE LA COMISION", "RESOLUCION DE LA COMISION", "DECISION",
        "SE RESUELVE", "RESUELVE", "RESOLUCION"]
SECCION_RESUELVE = (
    _lista(_RES, _SUFIJO) + _lista(_RES, _SUFIJO_EX)
    + _lista(["SE RESUELVE", "RESUELVE"], _SUFIJO_FB)
)

_PAT_ANT = [re.compile(p) for p in SECCION_ANTECEDENTES]
_PAT_ANA = [re.compile(p) for p in SECCION_ANALISIS]
_PAT_RES = [re.compile(p) for p in SECCION_RESUELVE]

def _normalizar(linea: str) -> str:
    s = unicodedata.normalize("NFKD", linea).encode("ascii", "ignore").decode("ascii")
    s = s.upper().replace("*", "").replace("`", "")
    return re.sub(r"\s+", " ", s).strip()

def _buscar(lineas: list[str], patrones: list[re.Pattern]) -> int | None:
    # Prioridad por orden de patrón; dentro de cada patrón, la primera línea que coincida.
    for pat in patrones:
        for i, ln in enumerate(lineas):
            if pat.match(ln):
                return i
    return None

def partir_secciones(texto: str) -> dict:
    lineas = texto.splitlines()
    norm = [_normalizar(l) for l in lineas]
    i_ant = _buscar(norm, _PAT_ANT)
    if i_ant is None:
        return {"encabezado": texto, "antecedentes": None,
                "i_antecedentes": None, "i_fin": None}
    resto = norm[i_ant + 1:]
    i_rel = _buscar(resto, _PAT_ANA)
    if i_rel is None:
        i_rel = _buscar(resto, _PAT_RES)   # fallback: corta en RESUELVE
    i_fin = (i_ant + 1 + i_rel) if i_rel is not None else None
    encabezado = "\n".join(lineas[:i_ant]).strip()
    cuerpo = lineas[i_ant + 1:i_fin] if i_fin is not None else lineas[i_ant + 1:]
    antecedentes = "\n".join(cuerpo).strip() or None
    return {"encabezado": encabezado, "antecedentes": antecedentes,
            "i_antecedentes": i_ant, "i_fin": i_fin}

def cortar_antecedentes(texto: str) -> str | None:
    return partir_secciones(texto)["antecedentes"]

def obtener_encabezado(texto: str) -> str:
    return partir_secciones(texto)["encabezado"]