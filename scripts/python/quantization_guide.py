# -*- coding: utf-8 -*-
"""
GGUF / weight quantization techniques and recommendations for this runner.
"""
from __future__ import annotations
from typing import Any


# llama.cpp style quant names → rough bits + notes
QUANT_TABLE: list[dict[str, Any]] = [
    {"name": "Q2_K", "bits": 2.5, "quality": "low", "use": "فقط تست روی RAM بسیار کم"},
    {"name": "Q3_K_S", "bits": 3.1, "quality": "low-mid", "use": "Win7 / RAM کم"},
    {"name": "Q3_K_M", "bits": 3.3, "quality": "mid", "use": "تعادل ضعیف‌تر از Q4"},
    {"name": "Q4_0", "bits": 4.0, "quality": "mid", "use": "ساده، قدیمی‌تر"},
    {"name": "Q4_K_S", "bits": 4.3, "quality": "mid-high", "use": "سبک‌تر از Q4_K_M"},
    {"name": "Q4_K_M", "bits": 4.8, "quality": "high", "use": "پیشنهاد پیش‌فرض اکثر کاربران"},
    {"name": "Q5_0", "bits": 5.0, "quality": "high", "use": "کیفیت بهتر، حجم بیشتر"},
    {"name": "Q5_K_M", "bits": 5.5, "quality": "very-high", "use": "وقتی RAM/VRAM کافی است"},
    {"name": "Q6_K", "bits": 6.5, "quality": "near-fp16", "use": "نزدیک کیفیت کامل"},
    {"name": "Q8_0", "bits": 8.0, "quality": "excellent", "use": "تقریباً بدون افت محسوس"},
    {"name": "F16", "bits": 16, "quality": "full", "use": "آموزش/تبدیل؛ نه برای لپ‌تاپ ضعیف"},
    {"name": "IQ4_XS", "bits": 4.2, "quality": "high", "use": "importance-matrix؛ کیفیت بهتر در بیت مشابه"},
]


def list_quants() -> dict[str, Any]:
    return {"ok": True, "methods": QUANT_TABLE, "count": len(QUANT_TABLE)}


def recommend_quant(ram_gb: float | None = None, legacy: bool = False, prefer_quality: bool = False) -> dict[str, Any]:
    if ram_gb is None:
        try:
            from memory_defaults import estimate_ram_gb
            ram_gb = estimate_ram_gb()
        except Exception:
            ram_gb = 8.0
    ram_gb = float(ram_gb)
    if legacy or ram_gb < 5:
        pick = "Q3_K_M" if not prefer_quality else "Q4_K_S"
    elif ram_gb < 8:
        pick = "Q4_K_S" if not prefer_quality else "Q4_K_M"
    elif ram_gb < 16:
        pick = "Q4_K_M" if not prefer_quality else "Q5_K_M"
    else:
        pick = "Q5_K_M" if not prefer_quality else "Q6_K"
    meta = next((x for x in QUANT_TABLE if x["name"] == pick), {})
    return {
        "ok": True,
        "recommended": pick,
        "ram_gb": round(ram_gb, 1),
        "legacy": legacy,
        "meta": meta,
        "pipeline": [
            "1) مدل HF یا merge شده LoRA",
            "2) python convert_hf_to_gguf.py model/ --outfile model-f16.gguf",
            "3) llama-quantize model-f16.gguf model-q4_k_m.gguf Q4_K_M",
            "4) کپی به models/ و Load در رانر",
        ],
        "techniques": {
            "k_quants": "K-quants (Q3_K, Q4_K, …) از super-blocks برای دقت بهتر نسبت به Q4_0 قدیمی",
            "i_quants": "I-quants (IQ4_XS, …) با importance matrix؛ نیاز به calibration",
            "awq_gptq": "برای GPU/transformers رایج‌اند؛ این رانر عمدتاً GGUF/llama.cpp است",
            "bnb_4bit": "bitsandbytes در آموزش Unsloth (load_in_4bit) — جدا از quant نهایی GGUF",
        },
    }


def quantize_cli_help(in_gguf: str = "model-f16.gguf", out_name: str = "model-q4_k_m.gguf", quant: str = "Q4_K_M") -> str:
    return f"""# Quantize with llama.cpp
./llama-quantize "{in_gguf}" "{out_name}" {quant}

# Optional: imatrix for better I-quants
./llama-imatrix -m "{in_gguf}" -f calibration.txt -o imatrix.dat
./llama-quantize --imatrix imatrix.dat "{in_gguf}" model-iq4.gguf IQ4_XS
"""
