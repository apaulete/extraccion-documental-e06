from __future__ import annotations

import json
import re

from .esquema import MotivoReclamo, MOTIVOS_SF
from .cliente_nvidia import chat

MAX_CHARS = 10_000


def _prompt(antecedentes: str) -> str:
    motivos = "\n".join(f"- {k}" for k in MOTIVOS_SF)
    return (
        "Clasifica el motivo del reclamo del usuario en UNA de las categorías exactas de la lista.\n"
        "Devuelve SOLO el nombre exacto de la categoría, sin descripción, sin comillas, sin explicación.\n"
        'Formato JSON: {"motivo_reclamado": "Nombre exacto de la categoría"}.\n'
        "Si no encaja en ninguna, usa exactamente: Otros motivos.\n\n"
        f"CATEGORIAS DISPONIBLES (usa SOLO una de estas, copia el texto exacto):\n{motivos}\n\n"
        f"ANTECEDENTES:\n{antecedentes[:MAX_CHARS]}"
    )


def _parse_json(contenido: str) -> dict:
    try:
        return json.loads(contenido)
    except Exception:
        m = re.search(r"\{.*\}", contenido, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _limpiar_motivo(valor: str) -> str:
    """Quita la descripción si el modelo la incluyó: 'Etiqueta: descripción' → 'Etiqueta'."""
    valor = valor.strip().strip('"').strip("'")
    # Si contiene ": ", intentar quedarse solo con la parte anterior
    if ":" in valor:
        candidato = valor.split(":")[0].strip()
        if candidato in MOTIVOS_SF:
            return candidato
    # Si es una clave exacta, devolver tal cual
    if valor in MOTIVOS_SF:
        return valor
    # Intentar match por prefijo (por si hay espacios o variantes menores)
    for clave in MOTIVOS_SF:
        if valor.lower().startswith(clave.lower()):
            return clave
    return valor


def extraer_motivo(antecedentes: str) -> tuple[str | None, str | None]:
    if not antecedentes or not antecedentes.strip():
        return None, "antecedentes vacío"

    try:
        contenido = chat([{"role": "user", "content": _prompt(antecedentes)}])

        try:
            data = _parse_json(contenido)
        except Exception as e:
            raise RuntimeError(f"Respuesta no es JSON válido: {contenido}") from e

        # Limpiar el motivo antes de validar con Pydantic
        if "motivo_reclamado" in data and isinstance(data["motivo_reclamado"], str):
            data["motivo_reclamado"] = _limpiar_motivo(data["motivo_reclamado"])

        return MotivoReclamo.model_validate(data).motivo_reclamado, None

    except Exception as e:
        return None, f"{type(e).__name__}: {e}"