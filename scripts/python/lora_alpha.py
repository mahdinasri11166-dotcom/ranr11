# -*- coding: utf-8 -*-
"""
Precise LoRA alpha selection.

Common conventions:
  - alpha / rank = scaling factor applied to LoRA update (delta W * alpha/rank)
  - alpha = rank      → scale 1.0 (conservative)
  - alpha = 2 * rank  → scale 2.0 (widely used default, good starting point)
  - alpha > 2 * rank  → stronger adapter effect, risk of instability on small data

References in practice (Unsloth / PEFT community defaults often use alpha=16 with r=16 or alpha=32 with r=16).
"""
from __future__ import annotations
from typing import Any


def alpha_from_rank(
    rank: int,
    *,
    strategy: str = "double",
    scale: float | None = None,
) -> dict[str, Any]:
    """
    strategy:
      - equal:   alpha = rank          (scale 1.0)
      - double:  alpha = 2 * rank      (scale 2.0)  [recommended default]
      - half:    alpha = max(1, rank//2)
      - fixed16: alpha = 16
      - fixed32: alpha = 32
      - custom:  alpha = scale * rank  (scale required)
    """
    r = max(1, int(rank))
    strategy = (strategy or "double").lower().strip()
    if strategy == "equal":
        alpha = r
        sc = 1.0
    elif strategy == "double":
        alpha = 2 * r
        sc = 2.0
    elif strategy == "half":
        alpha = max(1, r // 2)
        sc = alpha / r
    elif strategy == "fixed16":
        alpha = 16
        sc = 16 / r
    elif strategy == "fixed32":
        alpha = 32
        sc = 32 / r
    elif strategy == "custom":
        if scale is None or scale <= 0:
            return {"ok": False, "error": "custom strategy needs positive scale"}
        sc = float(scale)
        alpha = max(1, int(round(sc * r)))
    else:
        return {"ok": False, "error": f"unknown strategy: {strategy}"}
    return {
        "ok": True,
        "rank": r,
        "lora_alpha": int(alpha),
        "effective_scale": round(alpha / r, 4),
        "strategy": strategy,
        "advice": _advice(r, int(alpha), alpha / r),
    }


def _advice(rank: int, alpha: int, scale: float) -> str:
    if scale < 0.8:
        return "اثر ضعیف adapter — برای داده خیلی زیاد یا جلوگیری از overfit."
    if scale <= 2.5:
        return "بازه پایدار و رایج؛ برای اکثر fine-tuneها مناسب است."
    if scale <= 4:
        return "اثر قوی — فقط با داده کافی و LR پایین‌تر."
    return "مقیاس خیلی بالا — خطر ناپایداری؛ rank یا alpha را کم کنید."


def recommend_alpha_with_data(rank: int, pairs: int) -> dict[str, Any]:
    """Pick strategy from dataset size."""
    if pairs < 40:
        return alpha_from_rank(rank, strategy="equal")  # gentler
    if pairs < 300:
        return alpha_from_rank(rank, strategy="double")
    return alpha_from_rank(rank, strategy="double")  # still double; raise rank instead of alpha
