# -*- coding: utf-8 -*-
"""Supported model file formats and discovery."""
from __future__ import annotations

from pathlib import Path

# Primary weights extensions the runner can attempt to load
MODEL_EXTENSIONS = {
    ".gguf": "gguf",
    ".safetensors": "safetensors",
    ".onnx": "onnx",
    ".pt": "pytorch",
    ".pth": "pytorch",
}

FORMAT_LABELS = {
    "gguf": "GGUF (llama.cpp)",
    "safetensors": "SafeTensors (Transformers)",
    "onnx": "ONNX Runtime",
    "pytorch": "PyTorch (.pt/.pth)",
}


def detect_format(path: Path | str) -> str | None:
    p = Path(path)
    return MODEL_EXTENSIONS.get(p.suffix.lower())


def is_model_file(path: Path | str) -> bool:
    return detect_format(path) is not None


def list_model_files(models_dir: Path) -> list[Path]:
    """List supported weight files under models_dir (non-recursive + one level)."""
    models_dir = Path(models_dir)
    if not models_dir.is_dir():
        return []
    found: list[Path] = []
    exts = tuple(MODEL_EXTENSIONS.keys())
    for p in models_dir.iterdir():
        if p.is_file() and p.suffix.lower() in MODEL_EXTENSIONS:
            found.append(p)
        elif p.is_dir():
            # HF-style folder: prefer model.safetensors / pytorch_model.bin patterns
            for q in p.iterdir():
                if q.is_file() and q.suffix.lower() in MODEL_EXTENSIONS:
                    found.append(q)
                    break
            else:
                # directory with config.json counts as HF model root
                if (p / "config.json").is_file():
                    found.append(p)
    return sorted(found, key=lambda x: x.name.lower())


def format_help() -> str:
    return (
        "فرمت‌های پشتیبانی‌شده:\n"
        "• .gguf — موتور اصلی llama.cpp (پیشنهادی)\n"
        "• .safetensors / پوشه HF — با transformers+torch (اختیاری)\n"
        "• .pt / .pth — PyTorch (اختیاری؛ معمولاً همراه config)\n"
        "• .onnx — ONNX Runtime / onnxruntime-genai (اختیاری)\n"
        "فایل را در پوشه models\\ بگذارید."
    )
