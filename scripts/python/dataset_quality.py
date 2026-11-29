# -*- coding: utf-8 -*-
"""Filter training JSONL pairs before LoRA/QLoRA."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any

from config_loader import workspace_dir


def _norm(s: str) -> str:
    return " ".join((s or "").strip().lower().split())


def filter_dataset(
    src: Path | str | None = None,
    *,
    min_instruction: int = 8,
    min_output: int = 8,
    max_instruction: int = 4000,
    max_output: int = 6000,
    drop_duplicates: bool = True,
    min_feedback_rating: int | None = None,
) -> dict[str, Any]:
    src_p = Path(src) if src else workspace_dir() / "auto_learn" / "train_dataset.jsonl"
    if not src_p.is_file():
        return {"ok": False, "error": "dataset missing", "path": str(src_p)}
    out_p = src_p.with_name(src_p.stem + ".filtered.jsonl")
    seen: set[str] = set()
    kept = dropped = 0
    reasons = {"short": 0, "long": 0, "dup": 0, "feedback": 0, "bad_json": 0}

    # optional feedback map: hash(user+asst) -> rating
    fb_map: dict[str, int] = {}
    if min_feedback_rating is not None:
        fb = workspace_dir() / "feedback" / "ratings.jsonl"
        if fb.is_file():
            for line in fb.read_text(encoding="utf-8", errors="ignore").splitlines():
                try:
                    o = json.loads(line)
                    h = hashlib.sha1(
                        (_norm(o.get("user") or "") + "\n" + _norm(o.get("assistant") or "")).encode()
                    ).hexdigest()
                    fb_map[h] = int(o.get("rating") or 0)
                except Exception:
                    pass

    with src_p.open(encoding="utf-8", errors="ignore") as fin, out_p.open("w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                dropped += 1
                reasons["bad_json"] += 1
                continue
            ins = str(o.get("instruction") or o.get("prompt") or "")
            out = str(o.get("output") or o.get("response") or "")
            if len(ins.strip()) < min_instruction or len(out.strip()) < min_output:
                dropped += 1
                reasons["short"] += 1
                continue
            if len(ins) > max_instruction or len(out) > max_output:
                dropped += 1
                reasons["long"] += 1
                continue
            key = hashlib.sha1((_norm(ins) + "\n" + _norm(out)).encode()).hexdigest()
            if drop_duplicates and key in seen:
                dropped += 1
                reasons["dup"] += 1
                continue
            if min_feedback_rating is not None and fb_map:
                # if we have a rating for this pair and it's low, drop
                r = fb_map.get(key)
                if r is not None and r < min_feedback_rating:
                    dropped += 1
                    reasons["feedback"] += 1
                    continue
            seen.add(key)
            fout.write(json.dumps(o, ensure_ascii=False) + "\n")
            kept += 1

    return {
        "ok": True,
        "source": str(src_p),
        "filtered": str(out_p),
        "kept": kept,
        "dropped": dropped,
        "reasons": reasons,
    }
