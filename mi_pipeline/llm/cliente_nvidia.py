from __future__ import annotations

import os
import time

import requests

INVOKE_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELO_DEFAULT = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"

REINTENTOS = 3                    # intentos ante 429 / 5xx / error de red
ESPERA_BASE = 2.0                 # segundos: 2, 4, 8...
CODIGOS_REINTENTABLES = {429, 500, 502, 503, 504}


def chat(
    mensajes: list[dict],
    max_tokens: int = 4096,
    reasoning_budget: int = 1024,
) -> str:
    key = os.environ.get("NVIDIA_API_KEY")
    if not key:
        raise RuntimeError("Falta NVIDIA_API_KEY en .env")

    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
    }

    payload = {
        "model": os.environ.get("NVIDIA_MODEL", MODELO_DEFAULT),
        "messages": mensajes,
        "max_tokens": max_tokens,
        "reasoning_budget": reasoning_budget,
        "stream": False,
        # Clasificación: temperatura baja para respuestas estables entre corridas.
        "temperature": float(os.environ.get("NVIDIA_TEMPERATURE", "0.2")),
        "top_p": 0.95,
    }

    ultimo_error = "sin respuesta"
    for intento in range(1, REINTENTOS + 1):
        try:
            r = requests.post(INVOKE_URL, headers=headers, json=payload, timeout=120)
        except requests.exceptions.RequestException as e:
            ultimo_error = f"Error de red: {e}"
        else:
            if r.ok:
                break
            ultimo_error = f"HTTP {r.status_code}: {r.text[:500]}"
            if r.status_code not in CODIGOS_REINTENTABLES:
                raise RuntimeError(ultimo_error)  # 401, 404...: reintentar no ayuda
        if intento < REINTENTOS:
            time.sleep(ESPERA_BASE * 2 ** (intento - 1))
    else:
        raise RuntimeError(f"{ultimo_error} (tras {REINTENTOS} intentos)")

    try:
        data = r.json()
    except Exception as e:
        raise RuntimeError(f"La respuesta no es JSON: {r.text[:500]}") from e

    try:
        msg = data["choices"][0]["message"]
        fin = data["choices"][0].get("finish_reason")
    except Exception as e:
        raise RuntimeError(f"Respuesta inesperada de NVIDIA: {str(data)[:500]}") from e

    contenido = msg.get("content") or ""
    if not contenido.strip():
        if fin == "length":
            raise RuntimeError("El modelo agotó max_tokens razonando y no devolvió respuesta")
        raise RuntimeError("El modelo devolvió una respuesta vacía")
    return contenido