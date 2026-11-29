# -*- coding: utf-8 -*-
"""Feedback cycle: rate answers → improve dataset / memory."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from config_loader import workspace_dir


def _path() -> Path:
    d = workspace_dir() / "feedback"
    d.mkdir(parents=True, exist_ok=True)
    return d / "ratings.jsonl"


def submit_feedback(
    user_text: str,
    assistant_text: str,
    rating: int,
    *,
    comment: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """rating 1-5; 4-5 promote to train set, 1-2 store as negative."""
    rating = max(1, min(5, int(rating)))
    row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "rating": rating,
        "user": (user_text or "")[:4000],
        "assistant": (assistant_text or "")[:6000],
        "comment": (comment or "")[:1000],
        "tags": tags or [],
    }
    with _path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    promoted = False
    if rating >= 4:
        try:
            from continuous_learn import add_training_pair
            add_training_pair(user_text, assistant_text, f"feedback:{rating}")
            promoted = True
        except Exception:
            try:
                from continuous_learn import learn_from_chat
                learn_from_chat(user_text, assistant_text)
                promoted = True
            except Exception:
                pass
    if rating <= 2:
        try:
            from long_term_memory import add_memory
            add_memory(
                f"NEGATIVE example rating={rating}: Q={user_text[:500]} A={assistant_text[:500]} | {comment}",
                tags=["feedback", "negative"],
            )
        except Exception:
            pass
    return {"ok": True, "rating": rating, "promoted_to_dataset": promoted, "path": str(_path())}


def feedback_stats() -> dict[str, Any]:
    p = _path()
    if not p.is_file():
        return {"ok": True, "count": 0, "avg": None}
    ratings = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            ratings.append(int(json.loads(line).get("rating") or 0))
        except Exception:
            pass
    avg = sum(ratings) / len(ratings) if ratings else None
    return {"ok": True, "count": len(ratings), "avg": round(avg, 2) if avg else None}
