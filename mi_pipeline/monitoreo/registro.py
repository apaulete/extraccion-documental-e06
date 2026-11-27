from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

def registrar(ruta_jsonl: Path, ubicacion: str, estado: str,
              ms: float = 0.0, error: str | None = None) -> None:
    ruta_jsonl.parent.mkdir(parents=True, exist_ok=True)
    linea = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ubicacion": ubicacion, "estado": estado, "ms": round(ms, 1),
    }
    if error:
        linea["error"] = error
    with open(ruta_jsonl, "a", encoding="utf-8") as f:
        f.write(json.dumps(linea, ensure_ascii=False) + "\n")