"""Metadatos del encabezado (texto anterior a ANTECEDENTES).

Formato de las resoluciones SPC-INDECOPI de insumos/:

    RESOLUCIÓN 2876-2026/SPC-INDECOPI
    EXPEDIENTE 0870-2025/CC1
    PROCEDENCIA : COMISIÓN DE PROTECCIÓN AL CONSUMIDOR –
    SEDE LIMA SUR N° 1
    DENUNCIANTE : ANTONIO JUNIOR ASPAJO PAREDES
    DENUNCIADO : BANCO INTERNACIONAL DEL PERÚ S.A.A. –
    INTERBANK
    MATERIA : ...
    SUMILLA: ...
    Lima, 15 de julio de 2026

Los valores pueden continuar en la línea siguiente, por eso se leen
como bloques "ETIQUETA : valor" hasta la siguiente etiqueta.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date

_MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
          "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
          "noviembre": 11, "diciembre": 12}

_NRO = r'([0-9]{1,6}[-/][0-9]{4}(?:/[A-Z0-9-]+)?)'
# 1) "RESOLUCIÓN 2876-2026/SPC-INDECOPI" al inicio de línea (cabecera oficial)
_RE_NRO_LINEA = re.compile(r'^\s*RESOLUCI[ÓO]N\s*(?:N[°ºo.]?\s*)?' + _NRO, re.I | re.M)
# 2) respaldo: en cualquier parte
_RE_NRO = re.compile(r'RESOLUCI[ÓO]N\s*(?:N[°ºo.]?\s*)?' + _NRO, re.I)

# Línea que empieza con una etiqueta en mayúsculas: "DENUNCIADO : ..." / "SUMILLA: ..."
_RE_ETIQUETA = re.compile(r'^\s*([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{2,40}?)\s*:\s*(.*)$')

_ETQ_DENUNCIANTE = {"DENUNCIANTE", "DENUNCIANTES", "RECLAMANTE", "CONSUMIDOR", "USUARIO"}
_ETQ_DENUNCIADO = {"DENUNCIADO", "DENUNCIADA", "DENUNCIADOS", "DENUNCIADAS",
                   "ENTIDAD", "EMPRESA", "PROVEEDOR"}
_ETQ_FECHA = {"FECHA", "FECHA DE RESOLUCION", "FECHA DE LA RESOLUCION"}

# "Lima, 15 de julio de 2026" (ciudad + fecha en una línea propia)
_RE_FECHA_LUGAR = re.compile(
    r'^\s*[A-ZÁÉÍÓÚÑ][A-Za-záéíóúñ .]{1,30},\s*(\d{1,2})[°º]?\s+de\s+([A-Za-záéíóúñ]+)\s+de(?:l)?\s+(\d{4})',
    re.M)
_RE_FECHA_TEXTO = re.compile(r'(\d{1,2})[°º]?\s+de\s+([a-záéíóúñ]+)\s+de(?:l)?\s+(\d{4})', re.I)
_RE_FECHA_ISO = re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')
_RE_FECHA_NUM = re.compile(r'\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b')


def _sin_tildes(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def _etiquetas(encabezado: str) -> dict[str, str]:
    """{ETIQUETA_NORMALIZADA: valor} uniendo las líneas de continuación."""
    campos: dict[str, list[str]] = {}
    actual: str | None = None
    for linea in encabezado.splitlines():
        linea = linea.strip()
        if not linea:
            actual = None
            continue
        m = _RE_ETIQUETA.match(linea)
        if m:
            actual = _sin_tildes(m.group(1)).upper().strip()
            campos.setdefault(actual, [])
            if m.group(2).strip():
                campos[actual].append(m.group(2).strip())
        elif actual and _RE_FECHA_LUGAR.match(linea):
            actual = None  # la fecha cierra el bloque de etiquetas
        elif actual:
            campos[actual].append(linea)
    return {k: " ".join(v) for k, v in campos.items()}


def _limpiar(valor: str | None) -> str | None:
    if not valor:
        return None
    v = re.sub(r'\s+', ' ', valor).strip()
    v = re.sub(r'\s*[–—-]\s*$', '', v)       # guion colgante al final
    v = re.sub(r'\s*[–—]\s*', ' – ', v)      # "S.A.A. –INTERBANK" -> "S.A.A. – INTERBANK"
    return v.strip(" ,;:") or None


def _primera(campos: dict[str, str], claves: set[str]) -> str | None:
    for k, v in campos.items():
        if k in claves and v.strip():
            return v
    return None


def _a_iso(d: int, mes: str | int, a: int) -> str | None:
    mes_n = mes if isinstance(mes, int) else _MESES.get(_sin_tildes(mes).lower())
    if not mes_n:
        return None
    try:
        return date(a, mes_n, d).isoformat()
    except ValueError:
        return None


def _parse_fecha(texto: str) -> str | None:
    m = _RE_FECHA_ISO.search(texto)
    if m:
        return _a_iso(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = _RE_FECHA_TEXTO.search(texto)
    if m:
        return _a_iso(int(m.group(1)), m.group(2), int(m.group(3)))
    m = _RE_FECHA_NUM.search(texto)
    if m:
        return _a_iso(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return None


def _fecha(encabezado: str, campos: dict[str, str]) -> str | None:
    # 1) etiqueta explícita "FECHA: ..."
    etq = _primera(campos, _ETQ_FECHA)
    if etq and (f := _parse_fecha(etq)):
        return f
    # 2) "Lima, 15 de julio de 2026": se toma la ÚLTIMA, que está justo antes de ANTECEDENTES
    ms = list(_RE_FECHA_LUGAR.finditer(encabezado))
    if ms:
        m = ms[-1]
        if f := _a_iso(int(m.group(1)), m.group(2), int(m.group(3))):
            return f
    # 3) respaldo: cualquier fecha (puede ser la de otra resolución citada en la sumilla)
    return _parse_fecha(encabezado)


def datos_encabezado(encabezado: str) -> dict:
    campos = _etiquetas(encabezado)
    nro = _RE_NRO_LINEA.search(encabezado) or _RE_NRO.search(encabezado)
    return {
        "nro_resolucion": nro.group(1).strip() if nro else None,
        "fecha_resolucion": _fecha(encabezado, campos),
        "denunciante": _limpiar(_primera(campos, _ETQ_DENUNCIANTE)),
        "denunciado": _limpiar(_primera(campos, _ETQ_DENUNCIADO)),
    }