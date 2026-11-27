from __future__ import annotations

import os
import requests

INVOKE_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELO_DEFAULT = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"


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
        "temperature": float(os.environ.get("NVIDIA_TEMPERATURE", "0.6")),
        "top_p": 0.95,
    }

    try:
        r = requests.post(INVOKE_URL, headers=headers, json=payload, timeout=120)
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Error de red: {e}") from e

    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text}")

    try:
        data = r.json()
    except Exception as e:
        raise RuntimeError(f"La respuesta no es JSON: {r.text}") from e

    try:
        return data["choices"][0]["message"].get("content") or ""
    except Exception as e:
        raise RuntimeError(f"Respuesta inesperada de NVIDIA: {data}") from e