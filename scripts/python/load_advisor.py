# -*- coding: utf-8 -*-
"""Suggest ctx / n_gpu_layers / threads / batch from GGUF size and hardware."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from model_meta import read_gguf_metadata, estimate_ram_gb


def suggest_load(path: Path | str, prefer_gpu: bool = True, preset: str = "balanced") -> dict[str, Any]:
    """
    preset: fast | balanced | quality
    Uses hardware_detect.optimize_for_model when available.
    """
    path = Path(path)
    meta = read_gguf_metadata(path)
    size_gb = float(meta.get("size_gb") or 0)
    size_b = int(meta.get("size_bytes") or path.stat().st_size if path.is_file() else 0)

    try:
        from hardware_detect import optimize_for_model, detect_hardware
        opt = optimize_for_model(
            model_size_bytes=size_b,
            model_size_gb=size_gb,
            prefer_gpu=prefer_gpu,
            preset=preset or "balanced",
        )
        rec = opt.get("recommended") or {}
        est = estimate_ram_gb(size_b, int(rec.get("n_ctx") or 2048), int(rec.get("n_gpu_layers") or 0))
        return {
            "ok": True,
            "path": str(path),
            "meta": {"name": meta.get("name"), "architecture": meta.get("architecture"), "size_gb": size_gb},
            "suggested_ctx": int(rec.get("n_ctx") or 2048),
            "suggested_ngl": int(rec.get("n_gpu_layers") or 0),
            "suggested_threads": int(rec.get("n_threads") or 4),
            "suggested_batch": int(rec.get("n_batch") or 256),
            "use_mmap": bool(rec.get("use_mmap", True)),
            "use_mlock": bool(rec.get("use_mlock", False)),
            "flash_attn": bool(rec.get("flash_attn", False)),
            "estimate": est,
            "hardware": opt.get("hardware"),
            "notes": opt.get("notes") or [],
            "preset": preset,
        }
    except Exception as e:
        # minimal fallback
        ctx = 2048 if size_gb >= 5 else 4096
        return {
            "ok": True,
            "path": str(path),
            "suggested_ctx": ctx,
            "suggested_ngl": 0,
            "suggested_threads": 4,
            "suggested_batch": 256,
            "error_fallback": str(e),
            "notes": ["fallback advisor"],
        }


def tool_detect_hardware() -> dict[str, Any]:
    from hardware_detect import detect_hardware
    return detect_hardware()


def tool_optimize_model(path: str = "", preset: str = "balanced", prefer_gpu: bool = True) -> dict[str, Any]:
    if not path:
        return {"ok": False, "error": "path to .gguf required"}
    return suggest_load(path, prefer_gpu=prefer_gpu, preset=preset)


ADVISOR_TOOLS = {
    "detect_hardware": tool_detect_hardware,
    "optimize_model_load": tool_optimize_model,
}
