# -*- coding: utf-8 -*-
"""Token latency metrics → audit for later tuning."""
from __future__ import annotations
import time
from typing import Any

from audit_log import audit


class GenTimer:
    def __init__(self, model: str | None = None):
        self.model = model or ""
        self.t0 = 0.0
        self.t_first = 0.0
        self.tokens = 0

    def start(self) -> None:
        self.t0 = time.perf_counter()
        self.t_first = 0.0
        self.tokens = 0

    def on_token(self) -> None:
        self.tokens += 1
        if self.t_first <= 0:
            self.t_first = time.perf_counter()

    def finish(self, **extra) -> dict[str, Any]:
        t1 = time.perf_counter()
        total = max(1e-6, t1 - self.t0)
        ttft = (self.t_first - self.t0) if self.t_first > 0 else None
        tps = self.tokens / total if self.tokens else 0.0
        row = {
            "model": self.model,
            "tokens": self.tokens,
            "total_s": round(total, 3),
            "ttft_s": round(ttft, 3) if ttft is not None else None,
            "tokens_per_s": round(tps, 2),
            **extra,
        }
        try:
            audit("gen_metrics", **row)
        except Exception:
            pass
        return row
