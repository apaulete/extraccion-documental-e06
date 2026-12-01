from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
from ..almacenamiento import db

def validar(ruta_db: Path) -> dict:
    filas = db.leer_todos(ruta_db)
    total = len(filas)
    con_ant = sum(1 for f in filas if f["antecedentes"])
    con_mot = sum(1 for f in filas if f["motivo_reclamo"])
    errores = Counter(f["mensaje_error"] for f in filas if f["mensaje_error"])
    return {
        "total": total,
        "con_antecedentes": con_ant,
        "con_motivo": con_mot,
        "pct_antecedentes": round(100 * con_ant / total, 1) if total else 0.0,
        "pct_motivo": round(100 * con_mot / total, 1) if total else 0.0,
        "por_estado": dict(Counter(f["estado"] for f in filas)),
        "errores_frecuentes": dict(errores.most_common(5)),
    }

def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--salida", type=Path, default=Path("resultados"))
    a = p.parse_args()
    for k, v in validar(a.salida / "resoluciones.sqlite").items():
        print(f"{k}: {v}")

if __name__ == "__main__":
    main() 
