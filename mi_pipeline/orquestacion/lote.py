from __future__ import annotations

import time
from pathlib import Path

from ..documento import Documento
from ..ingesta.leer_pdf import leer_pdf
from ..extraccion.seccion import partir_secciones
from ..extraccion.encabezado import datos_encabezado
from ..llm.extraer import extraer_motivo
from ..almacenamiento import db
from ..almacenamiento.reporte import generar_reporte
from ..monitoreo.registro import registrar


def _log(
    ruta_db: Path,
    ubi: str,
    estado: str,
    t0: float,
    error: str | None = None,
) -> None:
    registrar(
        ruta_db.parent / "registro.jsonl",
        ubi,
        estado,
        ms=(time.perf_counter() - t0) * 1000,
        error=error,
    )


def etapa_cargar(entrada: Path, ruta_db: Path, forzar: bool = False) -> dict:
    db.init_db(ruta_db)

    cont = {"cargados": 0, "sin_texto": 0, "omitidos": 0}

    if not entrada.is_dir():
        return cont

    for pdf in sorted(entrada.rglob("*.pdf")):
        t0 = time.perf_counter()
        ubi = pdf.relative_to(entrada).as_posix()

        existente = db.obtener(ruta_db, ubi)

        # Sin --forzar, los PDFs ya conocidos se ignoran.
        if existente and not forzar:
            cont["omitidos"] += 1
            continue

        texto = leer_pdf(pdf)
        estado = "cargado" if texto else "sin_texto"
        msg = None if texto else "PDF sin capa de texto"

        db.upsert(
            Documento(
                ubicacion_relativa=ubi,
                texto_crudo=texto,
                estado=estado,
                mensaje_error=msg,
            ),
            ruta_db,
        )

        # Si se fuerza la recarga, se limpia lo extraído/clasificado previo.
        if forzar and existente:
            db.actualizar(
                ruta_db,
                ubi,
                antecedentes=None,
                motivo_reclamo=None,
                mensaje_error=msg,
                estado=estado,
            )

        _log(ruta_db, ubi, estado, t0, error=msg)
        cont["cargados" if texto else "sin_texto"] += 1

    return cont


def etapa_extraer(ruta_db: Path, forzar: bool = False) -> dict:
    cont = {"extraidos": 0, "sin_antecedentes": 0, "omitidos": 0}

    if forzar:
        filas = db.listar(ruta_db)
    else:
        # Sin forzar solo se procesan filas nuevas o que antes no tuvieron antecedentes.
        filas = db.listar(ruta_db, estados=["cargado", "sin_antecedentes"])

    for f in filas:
        t0 = time.perf_counter()
        ubi = f["ubicacion_relativa"]
        texto = f.get("texto_crudo") or ""

        if not texto.strip():
            if f.get("estado") != "sin_texto":
                db.actualizar(
                    ruta_db,
                    ubi,
                    estado="sin_texto",
                    mensaje_error="PDF sin capa de texto",
                )
            cont["omitidos"] += 1
            _log(ruta_db, ubi, "sin_texto", t0, error="PDF sin capa de texto")
            continue

        sec = partir_secciones(texto)
        meta = datos_encabezado(sec["encabezado"])
        ant = sec["antecedentes"]

        if ant:
            # Si ya tenía motivo, no lo degradamos a extraido.
            estado = "ok" if f.get("motivo_reclamo") else "extraido"
            campos = {
                "antecedentes": ant,
                "estado": estado,
                "mensaje_error": None,
            }
        else:
            estado = "sin_antecedentes"
            campos = {
                "antecedentes": None,
                "estado": estado,
                "mensaje_error": "No se encontró sección ANTECEDENTES",
                # Sin antecedentes, el motivo previo deja de ser confiable.
                "motivo_reclamo": None,
            }

        db.actualizar(ruta_db, ubi, **{**campos, **meta})
        _log(ruta_db, ubi, estado, t0, error=campos.get("mensaje_error"))

        cont["extraidos" if ant else "sin_antecedentes"] += 1

    return cont


def etapa_clasificar(ruta_db: Path, forzar: bool = False) -> dict:
    cont = {"ok": 0, "error_llm": 0, "omitidos": 0}

    if forzar:
        # Con --forzar se reclasifica todo: extraido, error_llm y ok.
        filas = db.listar(ruta_db, estados=["extraido", "error_llm", "ok"])
    else:
        # Sin --forzar:
        # - procesa extraidos pendientes sin motivo;
        # - reintenta automáticamente los error_llm, aunque tengan motivo viejo.
        pendientes = db.listar(
            ruta_db,
            estados=["extraido"],
            solo_sin_motivo=True,
        )
        errores = db.listar(
            ruta_db,
            estados=["error_llm"],
        )
        filas = pendientes + errores

    for f in filas:
        t0 = time.perf_counter()
        ubi = f["ubicacion_relativa"]
        ant = f.get("antecedentes") or ""

        if not ant.strip():
            db.actualizar(
                ruta_db,
                ubi,
                estado="sin_antecedentes",
                mensaje_error="Sin antecedentes para clasificar",
                antecedentes=None,
                motivo_reclamo=None,
            )
            _log(
                ruta_db,
                ubi,
                "sin_antecedentes",
                t0,
                error="Sin antecedentes para clasificar",
            )
            cont["omitidos"] += 1
            continue

        motivo, err = extraer_motivo(ant)

        if motivo:
            db.actualizar(
                ruta_db,
                ubi,
                motivo_reclamo=motivo,
                estado="ok",
                mensaje_error=None,
            )
            _log(ruta_db, ubi, "ok", t0)
            cont["ok"] += 1
        else:
            # Si falla, marcamos error_llm.
            # Si había un motivo previo, no lo borramos para no perder trabajo anterior.
            db.actualizar(
                ruta_db,
                ubi,
                estado="error_llm",
                mensaje_error=err,
            )
            _log(ruta_db, ubi, "error_llm", t0, error=err)
            cont["error_llm"] += 1

    return cont


def etapa_reporte(ruta_db: Path, salida_html: Path, entrada: Path) -> Path:
    return generar_reporte(ruta_db, salida_html, entrada)


def correr_todo(
    entrada: Path,
    salida: Path,
    con_llm: bool = True,
    forzar: bool = False,
) -> dict:
    ruta_db = salida / "resoluciones.sqlite"

    r = {
        "cargar": etapa_cargar(entrada, ruta_db, forzar=forzar),
        "extraer": etapa_extraer(ruta_db, forzar=forzar),
    }

    if con_llm:
        r["clasificar"] = etapa_clasificar(ruta_db, forzar=forzar)

    etapa_reporte(ruta_db, salida / "reporte.html", entrada)

    return r


def procesar_uno(
    archivo: Path,
    entrada: Path,
    salida: Path,
    con_llm: bool = True,
    forzar: bool = False,
) -> dict:
    ruta_db = salida / "resoluciones.sqlite"
    db.init_db(ruta_db)

    try:
        ubi = archivo.relative_to(entrada).as_posix()
    except ValueError:
        ubi = archivo.name

    existente = db.obtener(ruta_db, ubi)
    motivo_previo = None if forzar else ((existente or {}).get("motivo_reclamo"))

    t0 = time.perf_counter()
    texto = leer_pdf(archivo)
    estado = "cargado" if texto else "sin_texto"
    msg = None if texto else "PDF sin capa de texto"

    db.upsert(
        Documento(
            ubicacion_relativa=ubi,
            texto_crudo=texto,
            estado=estado,
            mensaje_error=msg,
        ),
        ruta_db,
    )

    if forzar and existente:
        db.actualizar(
            ruta_db,
            ubi,
            antecedentes=None,
            motivo_reclamo=None,
            mensaje_error=msg,
            estado=estado,
        )

    _log(ruta_db, ubi, estado, t0, error=msg)

    if not texto:
        etapa_reporte(ruta_db, salida / "reporte.html", entrada)
        return {"ubicacion": ubi, "estado": "sin_texto"}

    sec = partir_secciones(texto)
    meta = datos_encabezado(sec["encabezado"])
    ant = sec["antecedentes"]

    if ant:
        estado = "ok" if motivo_previo else "extraido"
        campos = {
            "antecedentes": ant,
            "estado": estado,
            "mensaje_error": None,
        }
    else:
        estado = "sin_antecedentes"
        campos = {
            "antecedentes": None,
            "estado": estado,
            "mensaje_error": "No se encontró sección ANTECEDENTES",
            "motivo_reclamo": None,
        }

    db.actualizar(ruta_db, ubi, **{**campos, **meta})

    if ant and con_llm:
        if motivo_previo and not forzar:
            estado = "ok"
        else:
            motivo, err = extraer_motivo(ant)
            estado = "ok" if motivo else "error_llm"

            campos_llm = {
                "estado": estado,
                "mensaje_error": err,
            }

            if motivo:
                campos_llm["motivo_reclamo"] = motivo

            db.actualizar(ruta_db, ubi, **campos_llm)

    etapa_reporte(ruta_db, salida / "reporte.html", entrada)

    return {"ubicacion": ubi, "estado": estado}