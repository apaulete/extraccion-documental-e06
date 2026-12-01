from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
from ..almacenamiento import db

def validar(ruta_db: Path) -> dict:
    if not ruta_db.exists():
        raise FileNotFoundError(f"No se encontró la base de datos: {ruta_db}")
    filas = db.leer_todos(ruta_db)
    total = len(filas)

    if total == 0:
        return { 
            "total": 0,
            "con_antecedentes": 0,
            "con_motivo": 0,
            "pct_antecedentes": 0.0,
            "pct_motivo": 0.0,
            "por_estado": {},
            "errores_frecuentes": {},
            "advertencia": "La base de datos está vacía.",
        }
        
    con_ant = sum(1 for f in filas if f["antecedentes"])
    con_mot = sum(1 for f in filas if f["motivo_reclamo"])
    errores = Counter(f.get("mensaje_error") for f in filas if f.get("mensaje_error"))
    return {
        "total": total,
        "con_antecedentes": con_ant,
        "con_motivo": con_mot,
        "pct_antecedentes": round(100 * con_ant / total, 1),
        "pct_motivo": round(100 * con_mot / total, 1),
        "por_estado": dict(Counter(f.get("estado", "desconocido") for f in filas)),
        "errores_frecuentes": dict(errores.most_common(5)),
    }

def main() -> None:
    p = argparse.ArgumentParser(description="Valida la calidad de los datos extraídos.")
    p.add_argument("--salida", type=Path, default=Path("resultados"))
    a = p.parse_args()
    ruta_db = a.salida / "resoluciones.sqlite"

    try:
        resultados = validar(ruta_db)
    except FileNotFoundError as e:
        print(f"❌ Error: {e}")
        return
        
    print("=" * 40)
    print("REPORTE DE CALIDAD")
    print("=" * 40)
    for k, v in resultados.items():
        print(f"{k}: {v}")
    print("=" * 40)

if __name__ == "__main__":
    main() 
