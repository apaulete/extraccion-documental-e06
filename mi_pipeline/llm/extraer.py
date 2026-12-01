from __future__ import annotations

import json
import re
import unicodedata

from .esquema import MotivoReclamo, MOTIVOS_SF
from .cliente_nvidia import chat

MAX_CHARS = 10_000

_RE_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_RE_JSON = re.compile(r"\{[^{}]*\}", re.S)


def _prompt(antecedentes: str) -> str:
    motivos = "\n".join(f"- {k}: {v}" for k, v in MOTIVOS_SF.items())
    return (
        "Eres un analista de resoluciones de la Sala Especializada en Protección al "
        "Consumidor del INDECOPI (Perú). Lee los ANTECEDENTES y clasifica el motivo "
        "PRINCIPAL por el que el consumidor denunció a la entidad financiera.\n"
        "Reglas:\n"
        "- Clasifica la conducta denunciada originalmente (lo que reclamó el consumidor), "
        "no el resultado del procedimiento (conciliación, desistimiento, apelación, multa).\n"
        "- Si hay varias imputaciones, elige la que motivó la denuncia o la que la Comisión "
        "declaró fundada.\n"
        "- Usa EXACTAMENTE el nombre de una categoría (el texto antes de los dos puntos), "
        "sin la descripción.\n"
        '- Responde SOLO con JSON: {"motivo_reclamado": "Nombre exacto de la categoría"}\n'
        "- Si no encaja en ninguna, usa exactamente: Otros motivos.\n\n"
        f"CATEGORÍAS:\n{motivos}\n\n"
        f"ANTECEDENTES:\n{antecedentes[:MAX_CHARS]}"
    )


def _parse_json(contenido: str) -> dict:
    """Extrae el JSON de la respuesta, ignorando el razonamiento <think> y texto extra."""
    texto = _RE_THINK.sub("", contenido).strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto, flags=re.I).strip()
    try:
        return json.loads(texto)
    except Exception:
        pass
    # Se toma el último objeto JSON que tenga la clave esperada.
    for bloque in reversed(_RE_JSON.findall(texto)):
        try:
            data = json.loads(bloque)
        except Exception:
            continue
        if isinstance(data, dict) and "motivo_reclamado" in data:
            return data
    raise ValueError("no se encontró un JSON con 'motivo_reclamado'")


def _clave(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z ]", "", s.lower()).strip()


_POR_CLAVE = {_clave(k): k for k in MOTIVOS_SF}


def _limpiar_motivo(valor: str) -> str:
    """Normaliza la etiqueta: quita descripción, comillas, tildes o mayúsculas distintas."""
    valor = valor.strip().strip('"').strip("'").strip()
    if valor in MOTIVOS_SF:
        return valor
    candidatos = [valor.split(":")[0].strip()] if ":" in valor else []
    candidatos.append(valor)
    for c in candidatos:
        if c in MOTIVOS_SF:
            return c
        if _clave(c) in _POR_CLAVE:
            return _POR_CLAVE[_clave(c)]
    # Prefijo (por si añadió texto al final)
    v = _clave(valor)
    for k, original in _POR_CLAVE.items():
        if v.startswith(k):
            return original
    return valor


def extraer_motivo(antecedentes: str) -> tuple[str | None, str | None]:
    if not antecedentes or not antecedentes.strip():
        return None, "antecedentes vacío"

    try:
        contenido = chat([{"role": "user", "content": _prompt(antecedentes)}])

        try:
            data = _parse_json(contenido)
        except Exception as e:
            raise RuntimeError(f"Respuesta no es JSON válido: {contenido[:300]}") from e

        if isinstance(data.get("motivo_reclamado"), str):
            data["motivo_reclamado"] = _limpiar_motivo(data["motivo_reclamado"])

        return MotivoReclamo.model_validate(data).motivo_reclamado, None

    except Exception as e:
        return None, f"{type(e).__name__}: {e}"