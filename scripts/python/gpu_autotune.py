# -*- coding: utf-8 -*-
"""VRAM detection + auto n_gpu_layers / KV quant hints for llama.cpp."""
from __future__ import annotations
from typing import Any


def detect_vram_gb() -> float | None:
    """Return free/total-ish VRAM in GB, or None."""
    # nvidia-smi
    try:
        import subprocess
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=8,
        )
        if r.returncode == 0 and r.stdout.strip():
            mb = float(r.stdout.strip().split("\n")[0].strip())
            return round(mb / 1024.0, 2)
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            return round(props.total_memory / (1024**3), 2)
    except Exception:
        pass
    return None


def auto_n_gpu_layers(model_size_bytes: int, vram_gb: float | None = None, legacy: bool = False) -> int:
    if legacy:
        return 0
    if vram_gb is None:
        vram_gb = detect_vram_gb()
    if vram_gb is None or vram_gb < 3.5:
        return 0
    # rough: leave ~1.5GB for KV/context; layers proportional to free headroom vs model size
    model_gb = max(0.1, (model_size_bytes or 0) / (1024**3))
    headroom = max(0.0, float(vram_gb) - 1.5)
    if headroom < model_gb * 0.3:
        return 0
    if headroom >= model_gb * 1.1:
        return -1  # all layers
    # partial offload: estimate fraction
    frac = min(1.0, headroom / max(model_gb, 0.1))
    # llama.cpp: positive int = number of layers; we don't know layer count — use heuristic buckets
    if frac < 0.25:
        return 8
    if frac < 0.5:
        return 16
    if frac < 0.75:
        return 24
    return 32


def kv_quant_params(vram_gb: float | None = None, legacy: bool = False) -> dict[str, Any]:
    """
    llama.cpp Llama() may accept type_k / type_v as ggml type ints or strings
    depending on binding version. We prefer q8_0 for K/V when VRAM tight.
    """
    if legacy:
        return {"type_k": None, "type_v": None, "reason": "legacy-cpu"}
    if vram_gb is None:
        vram_gb = detect_vram_gb()
    # When no GPU or low VRAM: quantize KV to save RAM
    if vram_gb is None or vram_gb < 8:
        return {
            "type_k": "q8_0",
            "type_v": "q8_0",
            "reason": "save-ram",
        }
    if vram_gb < 12:
        return {"type_k": "q8_0", "type_v": "f16", "reason": "balanced"}
    return {"type_k": "f16", "type_v": "f16", "reason": "quality"}
