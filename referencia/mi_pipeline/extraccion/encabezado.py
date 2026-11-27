"""Metadata del encabezado (antes de ANTECEDENTES).
TODO: ajustar a las reglas exactas que indique el líder.
"""
from __future__ import annotations
import re
from datetime import date

_MESES = {"enero":1,"febrero":2,"marzo":3,"abril":4,"mayo":5,"junio":6,
          "julio":7,"agosto":8,"septiembre":9,"setiembre":9,"octubre":10,
          "noviembre":11,"diciembre":12}

_RE_NRO = re.compile(
    r'RESOLUCI[ÓO]N\s*(?:N[°ºo.]?\s*)?([0-9]{1,6}[-/][0-9]{4}(?:/[A-Z0-9-]+)?)', re.I)
_RE_DENUNCIANTE = re.compile(r'(?:DENUNCIANTE|RECLAMANTE|CONSUMIDOR|USUARIO)\s*[:\-]\s*([^\n]+)', re.I)
_RE_DENUNCIADO  = re.compile(r'(?:DENUNCIAD[OA]|ENTIDAD|EMPRESA|PROVEEDOR)\s*[:\-]\s*([^\n]+)', re.I)
_RE_FECHA_LABEL = re.compile(r'FECHA\s*(?:DE\s*(?:LA\s*)?RESOLUCI[ÓO]N)?\s*[:\-]\s*([^\n]+)', re.I)
_RE_FECHA_TEXTO = re.compile(r'(\d{1,2})\s+de\s+([a-záéíóúñ]+)\s+de\s+(\d{4})', re.I)
_RE_FECHA_ISO   = re.compile(r'\b(\d{4})-(\d{2})-(\d{2})\b')

def _limpiar(valor: str) -> str | None:
    v = valor.strip()
    v = re.split(r'\s{2,}|\s+(?=DENUNCIAD[OA]\b|ENTIDAD\b|EMPRESA\b|FECHA\b|RESOLUCI[ÓO]N\b)',
                 v, flags=re.I)[0]
    return v.strip() or None

def _parse_fecha(texto: str) -> str | None:
    m = _RE_FECHA_ISO.search(texto)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = _RE_FECHA_TEXTO.search(texto)
    if m:
        d, mes, a = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        mes_n = _MESES.get(mes)
        if mes_n:
            try:
                return date(a, mes_n, d).isoformat()
            except ValueError:
                return None
    return None

def datos_encabezado(encabezado: str) -> dict:
    nro = _RE_NRO.search(encabezado)
    dt  = _RE_DENUNCIANTE.search(encabezado)
    dd  = _RE_DENUNCIADO.search(encabezado)
    fecha = None
    mf = _RE_FECHA_LABEL.search(encabezado)
    if mf:
        fecha = _parse_fecha(mf.group(1))
    if not fecha:
        fecha = _parse_fecha(encabezado)
    return {
        "nro_resolucion": nro.group(1).strip() if nro else None,
        "fecha_resolucion": fecha,
        "denunciante": _limpiar(dt.group(1)) if dt else None,
        "denunciado": _limpiar(dd.group(1)) if dd else None,
    }