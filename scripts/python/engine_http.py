# -*- coding: utf-8 -*-
"""Optional OpenAI-compatible HTTP backend (llama-server / local API).

Used when in-process llama-cpp DLL fails on Windows 7.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Generator, Iterable


def _post(url: str, payload: dict, timeout: int = 600) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "Elf-Ranr/4.9"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def server_alive(base: str = "http://127.0.0.1:8080", timeout: int = 3) -> bool:
    base = (base or "").rstrip("/")
    try:
        req = urllib.request.Request(base + "/health", headers={"User-Agent": "Elf-Ranr"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 500
    except Exception:
        try:
            req = urllib.request.Request(base + "/v1/models", headers={"User-Agent": "Elf-Ranr"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return True
        except Exception:
            return False


def chat_completions(
    messages: list,
    base: str = "http://127.0.0.1:8080",
    temperature: float = 0.7,
    max_tokens: int = 512,
    top_p: float = 0.9,
    stream: bool = False,
    model: str = "local",
) -> Any:
    base = (base or "http://127.0.0.1:8080").rstrip("/")
    url = base + "/v1/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "top_p": float(top_p),
        "stream": bool(stream),
    }
    if not stream:
        return _post(url, payload)
    # non-stream only for simplicity on legacy
    data = _post(url, payload)
    content = ""
    try:
        content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    except Exception:
        content = str(data)[:2000]

    def gen() -> Generator[dict, None, None]:
        yield {"choices": [{"delta": {"content": content}}]}

    return gen()
