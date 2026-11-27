"""Taxonomía de motivos (etiquetas exactas) + esquema Pydantic de salida."""
from __future__ import annotations
from pydantic import BaseModel, field_validator

MOTIVOS_SF: dict[str, str] = {
    "Atención y gestión de reclamos": "Trato al cliente, accesibilidad, libro de reclamaciones y gestión/tiempos de reclamos.",
    "Cobros indebidos": "Comisiones, gastos, seguros, penalidades o intereses no pactados, excesivos o mal calculados.",
    "Contratación indebida o cargos no autorizados": "Productos/servicios contratados sin consentimiento.",
    "Difusión de información personal": "Uso o divulgación no autorizada de datos; secreto bancario.",
    "Error en los datos del usuario registrado en la empresa": "Datos personales, beneficiarios o titularidad incorrectos.",
    "Fallas en sistemas y transacciones no procesadas": "Canales digitales, operaciones no procesadas/duplicadas, cajeros.",
    "Gestión indebida de garantías y documentos": "Devolución, tasación, registro o levantamiento de garantías/documentos.",
    "Inadecuada o insuficiente información": "Información errada, incompleta o tardía al usuario.",
    "Incumplimiento de cláusulas contractuales": "Condiciones pactadas incumplidas (tasas, plazos, entrega de pólizas).",
    "Métodos abusivos de cobranza": "Hostigamiento, amenazas, contacto a terceros u horarios indebidos.",
    "Métodos comerciales abusivos": "Spam, venta atada o condicionada no solicitada.",
    "Modificaciones de cláusulas contractuales": "Cambios unilaterales sin consentimiento (tasas, comisiones, plazos, producto).",
    "Notificaciones y correspondencia indebida": "Demora/no envío de correspondencia o notificaciones a terceros.",
    "Operaciones no reconocidas": "Operaciones no autorizadas; fraude, suplantación, clonación, SIM swap.",
    "Otros motivos": "No encaja en las categorías o requiere revisión manual.",
    "Problemas con instrumentos y pagos": "Pago anticipado, liquidación/cronograma, constancia de cancelación, tipo de cambio.",
    "Problemas con tarjetas": "Bloqueo/cancelación sin causa, demora/pérdida/entrega a tercero.",
    "Problemas referidos a programas de lealtad": "Puntos/millas: caducidad, condiciones, no acreditación.",
    "Publicidad engañosa o información que induce a error": "Publicidad o información comercial que induce a error u omite condiciones.",
    "Reporte indebido en centrales de riesgo": "Reportes incorrectos, deuda inexistente/pagada, rectificación fuera de plazo.",
    "Retenciones indebidas de fondos": "Retenciones mal aplicadas, no comunicadas o demora en liberación.",
    "Terminación y resolución de contratos": "Cierre/cancelación indebida, cobros tras cierre, liquidación final.",
}
LISTA_MOTIVOS = list(MOTIVOS_SF)

class MotivoReclamo(BaseModel):
    motivo_reclamado: str

    @field_validator("motivo_reclamado")
    @classmethod
    def en_taxonomia(cls, v: str) -> str:
        if v not in MOTIVOS_SF:
            raise ValueError(f"motivo fuera de taxonomía: {v!r}")
        return v