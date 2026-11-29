# -*- coding: utf-8 -*-
"""
Cloud LLM providers: OpenAI-compatible + Gemini.
Keys from env or profiles/cloud_api.json (never commit secrets).
"""
from __future__ import annotations

import json
import os
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any

from config_loader import ROOT, workspace_dir

PROVIDERS = {
    "openai": {
        "base": "https://api.openai.com/v1",
        "env": "OPENAI_API_KEY",
        "default_model": "gpt-4o-mini",
    },
    "grok": {
        "base": "https://api.x.ai/v1",
        "env": "XAI_API_KEY",
        "default_model": "grok-2-latest",
    },
    "deepseek": {
        "base": "https://api.deepseek.com/v1",
        "env": "DEEPSEEK_API_KEY",
        "default_model": "deepseek-chat",
    },
    "gemini": {
        "base": "https://generativelanguage.googleapis.com/v1beta",
        "env": "GEMINI_API_KEY",
        "default_model": "gemini-2.0-flash",
    },
}


def _cfg_path() -> Path:
    return ROOT / "profiles" / "cloud_api.json"


def load_cloud_cfg() -> dict[str, Any]:
    p = _cfg_path()
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"provider": "openai", "model": "", "api_key": "", "base_url": ""}


def save_cloud_cfg(cfg: dict[str, Any]) -> None:
    _cfg_path().parent.mkdir(parents=True, exist_ok=True)
    # never write full key to logs; file is local only
    _cfg_path().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _resolve_key(provider: str, cfg: dict) -> str:
    if cfg.get("api_key"):
        return str(cfg["api_key"]).strip()
    env = PROVIDERS.get(provider, {}).get("env") or ""
    return (os.environ.get(env) or "").strip()


def chat_cloud(
    messages: list[dict[str, str]],
    *,
    provider: str | None = None,
    model: str | None = None,
    temperature: float = 0.7,
    max_tokens: int = 1024,
) -> dict[str, Any]:
    cfg = load_cloud_cfg()
    provider = (provider or cfg.get("provider") or "openai").lower().strip()
    if provider not in PROVIDERS and not cfg.get("base_url"):
        return {"ok": False, "error": f"unknown provider: {provider}"}
    key = _resolve_key(provider, cfg)
    if not key and provider != "ollama":
        return {"ok": False, "error": f"API key missing for {provider} (env or profiles/cloud_api.json)"}

    model = model or cfg.get("model") or PROVIDERS.get(provider, {}).get("default_model") or "gpt-4o-mini"
    base = (cfg.get("base_url") or PROVIDERS.get(provider, {}).get("base") or "").rstrip("/")

    try:
        if provider == "gemini":
            return _gemini(messages, key=key, model=model, temperature=temperature, max_tokens=max_tokens)
        if not base:
            return {"ok": False, "error": "base_url empty", "provider": provider}
        return _openai_compatible(
            messages, base=base, key=key, model=model, temperature=temperature, max_tokens=max_tokens
        )
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:1500]
        except Exception:
            pass
        return {"ok": False, "error": f"HTTP {e.code}: {body or e.reason}", "provider": provider}
    except urllib.error.URLError as e:
        return {"ok": False, "error": f"network: {e.reason}", "provider": provider}
    except Exception as e:
        return {"ok": False, "error": str(e), "provider": provider}


def _openai_compatible(messages, *, base, key, model, temperature, max_tokens) -> dict[str, Any]:
    url = base + "/chat/completions"
    body = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "Elf-Ranr-Cloud/4.31",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    text = ""
    try:
        text = data["choices"][0]["message"]["content"]
    except Exception:
        text = json.dumps(data)[:4000]
    return {"ok": True, "text": text, "raw": data, "provider": "openai-compat", "model": model}


def _gemini(messages, *, key, model, temperature, max_tokens) -> dict[str, Any]:
    # convert messages to gemini contents
    contents = []
    for m in messages:
        role = "user" if m.get("role") != "assistant" else "model"
        contents.append({"role": role, "parts": [{"text": str(m.get("content") or "")}]})
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = json.dumps({
        "contents": contents,
        "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    text = ""
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        text = json.dumps(data)[:4000]
    return {"ok": True, "text": text, "raw": data, "provider": "gemini", "model": model}
