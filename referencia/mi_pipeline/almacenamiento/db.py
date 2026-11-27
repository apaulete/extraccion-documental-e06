from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ..documento import Documento


SCHEMA = """
CREATE TABLE IF NOT EXISTS resoluciones (
  ubicacion_relativa  TEXT PRIMARY KEY,
  nro_resolucion      TEXT,
  fecha_resolucion    TEXT,
  denunciante         TEXT,
  denunciado          TEXT,
  texto_crudo         TEXT,
  antecedentes        TEXT,
  motivo_reclamo      TEXT,
  estado              TEXT NOT NULL,
  mensaje_error       TEXT,
  fecha_creacion      TEXT NOT NULL,
  fecha_actualizacion TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_resoluciones_estado
ON resoluciones(estado);
"""

_COLUMNAS_ACTUALIZABLES = {
    "nro_resolucion",
    "fecha_resolucion",
    "denunciante",
    "denunciado",
    "texto_crudo",
    "antecedentes",
    "motivo_reclamo",
    "estado",
    "mensaje_error",
}


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db(ruta_db: Path) -> None:
    ruta_db.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(ruta_db)) as con:
        con.executescript(SCHEMA)

        cols = {r[1] for r in con.execute("PRAGMA table_info(resoluciones)")}
        if "mensaje_error" not in cols:
            con.execute("ALTER TABLE resoluciones ADD COLUMN mensaje_error TEXT")

        con.commit()


def upsert(doc: Documento, ruta_db: Path) -> None:
    ahora = _ahora()

    with closing(sqlite3.connect(ruta_db)) as con:
        con.execute(
            """
            INSERT INTO resoluciones (
                ubicacion_relativa,
                nro_resolucion,
                fecha_resolucion,
                denunciante,
                denunciado,
                texto_crudo,
                antecedentes,
                motivo_reclamo,
                estado,
                mensaje_error,
                fecha_creacion,
                fecha_actualizacion
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(ubicacion_relativa) DO UPDATE SET
                nro_resolucion      = excluded.nro_resolucion,
                fecha_resolucion    = excluded.fecha_resolucion,
                denunciante         = excluded.denunciante,
                denunciado          = excluded.denunciado,
                texto_crudo         = excluded.texto_crudo,
                antecedentes        = excluded.antecedentes,
                motivo_reclamo      = COALESCE(excluded.motivo_reclamo, resoluciones.motivo_reclamo),
                estado              = excluded.estado,
                mensaje_error       = excluded.mensaje_error,
                fecha_actualizacion = excluded.fecha_actualizacion
            """,
            (
                doc.ubicacion_relativa,
                doc.nro_resolucion,
                doc.fecha_resolucion,
                doc.denunciante,
                doc.denunciado,
                doc.texto_crudo,
                doc.antecedentes,
                doc.motivo_reclamo,
                doc.estado,
                doc.mensaje_error,
                ahora,
                ahora,
            ),
        )
        con.commit()


def actualizar(ruta_db: Path, ubicacion: str, **campos) -> None:
    campos = {k: v for k, v in campos.items() if k in _COLUMNAS_ACTUALIZABLES}
    if not campos:
        return

    sets = ", ".join(f"{k}=?" for k in campos)
    vals = list(campos.values()) + [_ahora(), ubicacion]

    with closing(sqlite3.connect(ruta_db)) as con:
        con.execute(
            f"""
            UPDATE resoluciones
            SET {sets}, fecha_actualizacion=?
            WHERE ubicacion_relativa=?
            """,
            vals,
        )
        con.commit()


def listar(
    ruta_db: Path,
    estados: list[str] | None = None,
    solo_sin_motivo: bool = False,
) -> list[dict]:
    q = "SELECT * FROM resoluciones"
    cond = []
    params = []

    if estados:
        cond.append(f"estado IN ({','.join('?' for _ in estados)})")
        params.extend(estados)

    if solo_sin_motivo:
        cond.append("motivo_reclamo IS NULL")

    if cond:
        q += " WHERE " + " AND ".join(cond)

    q += " ORDER BY ubicacion_relativa"

    with closing(sqlite3.connect(ruta_db)) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(q, params)]


def obtener(ruta_db: Path, ubicacion: str) -> dict | None:
    with closing(sqlite3.connect(ruta_db)) as con:
        con.row_factory = sqlite3.Row
        r = con.execute(
            "SELECT * FROM resoluciones WHERE ubicacion_relativa=?",
            (ubicacion,),
        ).fetchone()
        return dict(r) if r else None


def leer_todos(ruta_db: Path) -> list[dict]:
    with closing(sqlite3.connect(ruta_db)) as con:
        con.row_factory = sqlite3.Row
        return [
            dict(r)
            for r in con.execute(
                """
                SELECT *
                FROM resoluciones
                ORDER BY fecha_resolucion DESC, ubicacion_relativa
                """
            )
        ]