from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Documento:
    ubicacion_relativa: str
    nro_resolucion: str | None = None
    fecha_resolucion: str | None = None
    denunciante: str | None = None
    denunciado: str | None = None
    texto_crudo: str | None = None
    antecedentes: str | None = None
    motivo_reclamo: str | None = None
    estado: str = "pendiente"
    mensaje_error: str | None = None