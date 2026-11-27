from __future__ import annotations

import argparse
from pathlib import Path

from .config.secretos import cargar_env
from .orquestacion import lote


def main() -> None:
    cargar_env()

    p = argparse.ArgumentParser(prog="mi_pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    def comunes(sp):
        sp.add_argument(
            "--salida",
            type=Path,
            default=Path("resultados"),
        )

    sp = sub.add_parser("cargar")
    sp.add_argument("--entrada", type=Path, default=Path("insumos"))
    sp.add_argument("--forzar", action="store_true")
    comunes(sp)

    sp = sub.add_parser("extraer")
    sp.add_argument("--forzar", action="store_true")
    comunes(sp)

    sp = sub.add_parser("clasificar")
    sp.add_argument("--forzar", action="store_true")
    comunes(sp)

    sp = sub.add_parser("reporte")
    sp.add_argument("--entrada", type=Path, default=Path("insumos"))
    comunes(sp)

    sp = sub.add_parser("todo")
    sp.add_argument("--entrada", type=Path, default=Path("insumos"))
    sp.add_argument("--sin-llm", action="store_true")
    sp.add_argument("--forzar", action="store_true")
    comunes(sp)

    sp = sub.add_parser("uno")
    sp.add_argument("--archivo", type=Path, required=True)
    sp.add_argument("--entrada", type=Path, default=Path("insumos"))
    sp.add_argument("--sin-llm", action="store_true")
    sp.add_argument("--forzar", action="store_true")
    comunes(sp)

    a = p.parse_args()
    ruta_db = a.salida / "resoluciones.sqlite"

    if a.cmd == "cargar":
        print(lote.etapa_cargar(a.entrada, ruta_db, a.forzar))

    elif a.cmd == "extraer":
        print(lote.etapa_extraer(ruta_db, a.forzar))

    elif a.cmd == "clasificar":
        print(lote.etapa_clasificar(ruta_db, a.forzar))

    elif a.cmd == "reporte":
        lote.etapa_reporte(ruta_db, a.salida / "reporte.html", a.entrada)
        print("reporte listo")

    elif a.cmd == "todo":
        print(
            lote.correr_todo(
                a.entrada,
                a.salida,
                con_llm=not a.sin_llm,
                forzar=a.forzar,
            )
        )

    elif a.cmd == "uno":
        print(
            lote.procesar_uno(
                a.archivo,
                a.entrada,
                a.salida,
                con_llm=not a.sin_llm,
                forzar=a.forzar,
            )
        )


if __name__ == "__main__":
    main()