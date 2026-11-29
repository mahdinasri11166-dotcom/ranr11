# -*- coding: utf-8 -*-
"""
Automatic learning pipeline for Elf Ranr.

Important:
  - Collecting web/YouTube notes and RAG improves *answers* without changing GGUF weights.
  - Increasing neural weights requires fine-tuning (LoRA / full train) outside pure chat.
  - This module: auto-learn topics, build JSONL training pairs, queue jobs, optional
    llama.cpp-compatible export for later finetune.

Does not silently claim weights were updated unless a real train step succeeds.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config_loader import ROOT, workspace_dir


def _learn_dir() -> Path:
    d = workspace_dir() / "auto_learn"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _queue_path() -> Path:
    return _learn_dir() / "queue.json"


def _dataset_path() -> Path:
    return _learn_dir() / "train_dataset.jsonl"


def _log_path() -> Path:
    return _learn_dir() / "learn_log.jsonl"


def _read_queue() -> list[dict[str, Any]]:
    p = _queue_path()
    if not p.is_file():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data.get("jobs") or [])
    except Exception:
        return []


def _write_queue(jobs: list[dict[str, Any]]) -> None:
    _queue_path().write_text(
        json.dumps({"jobs": jobs, "updated": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _append_log(entry: dict[str, Any]) -> None:
    entry = dict(entry)
    entry["ts"] = datetime.now(timezone.utc).isoformat()
    with _log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def learn_once(topic: str, include_youtube: bool = True, max_pages: int = 3) -> dict[str, Any]:
    """Run one learn_topic cycle and append training pairs from notes."""
    topic = (topic or "").strip()
    if not topic:
        return {"ok": False, "error": "topic required"}
    try:
        from learn_tools import learn_topic
        res = learn_topic(topic, max_pages=max_pages, include_youtube=include_youtube)
    except Exception as e:
        return {"ok": False, "error": str(e)}
    pairs = 0
    if res.get("ok"):
        pairs = _notes_to_dataset(topic, res.get("preview") or res.get("saved") or {})
        _append_log({"event": "learn_once", "topic": topic, "ok": True, "pairs_added": pairs, "sources": res.get("sources")})
    else:
        _append_log({"event": "learn_once", "topic": topic, "ok": False, "error": res.get("error")})
    return {
        "ok": bool(res.get("ok")),
        "topic": topic,
        "learn": res,
        "training_pairs_added": pairs,
        "dataset": str(_dataset_path()),
        "note": "Knowledge + dataset updated. GGUF weights are NOT changed until you run a real fine-tune.",
    }


def _notes_to_dataset(topic: str, preview_or_saved: Any) -> int:
    """Create simple instruction/response pairs for future LoRA/finetune."""
    text = ""
    if isinstance(preview_or_saved, dict):
        text = str(preview_or_saved.get("path") or "")
        # try read saved file
        path = preview_or_saved.get("path") if isinstance(preview_or_saved, dict) else None
        if path and Path(str(path)).is_file():
            try:
                text = Path(str(path)).read_text(encoding="utf-8", errors="replace")
            except Exception:
                text = str(preview_or_saved)[:8000]
        else:
            text = json.dumps(preview_or_saved, ensure_ascii=False)[:8000]
    else:
        text = str(preview_or_saved or "")[:12000]
    if not text.strip():
        return 0
    # chunk into pairs
    chunks = re.split(r"\n##\s+", text)
    added = 0
    with _dataset_path().open("a", encoding="utf-8") as f:
        # overview pair
        f.write(json.dumps({
            "instruction": f"درباره «{topic}» خلاصه و دقیق توضیح بده.",
            "input": "",
            "output": text[:3500],
            "topic": topic,
            "source": "auto_learn",
        }, ensure_ascii=False) + "\n")
        added += 1
        for ch in chunks[1:6]:
            title, _, body = ch.partition("\n")
            body = body.strip()[:2500]
            if len(body) < 80:
                continue
            f.write(json.dumps({
                "instruction": f"با توجه به منبع «{title.strip()[:120]}»، درباره {topic} توضیح بده.",
                "input": "",
                "output": body,
                "topic": topic,
                "source": "auto_learn",
            }, ensure_ascii=False) + "\n")
            added += 1
    return added


def auto_learn_enqueue(topic: str, priority: int = 5) -> dict[str, Any]:
    """Add a topic to the auto-learn queue."""
    topic = (topic or "").strip()
    if not topic:
        return {"ok": False, "error": "topic required"}
    jobs = _read_queue()
    for j in jobs:
        if j.get("status") == "pending" and str(j.get("topic") or "").strip().lower() == topic.lower():
            return {"ok": True, "queued": topic, "duplicate": True, "queue_len": len(jobs)}
    jobs.append({
        "id": f"job_{int(time.time()*1000)}",
        "topic": topic,
        "priority": int(priority or 5),
        "status": "pending",
        "created": datetime.now(timezone.utc).isoformat(),
    })
    jobs.sort(key=lambda j: (-int(j.get("priority") or 0), j.get("created") or ""))
    _write_queue(jobs)
    return {"ok": True, "queued": topic, "queue_len": len(jobs)}


def auto_learn_list_queue() -> dict[str, Any]:
    jobs = _read_queue()
    return {"ok": True, "jobs": jobs, "count": len(jobs), "path": str(_queue_path())}


def auto_learn_run_queue(max_jobs: int = 3, include_youtube: bool = True) -> dict[str, Any]:
    """Process pending queue jobs (sequential)."""
    max_jobs = max(1, min(int(max_jobs or 3), 10))
    jobs = _read_queue()
    done = []
    remaining = []
    n = 0
    for j in jobs:
        if j.get("status") != "pending" or n >= max_jobs:
            remaining.append(j)
            continue
        topic = j.get("topic") or ""
        res = learn_once(topic, include_youtube=include_youtube)
        j["status"] = "done" if res.get("ok") else "failed"
        j["result"] = {"ok": res.get("ok"), "pairs": res.get("training_pairs_added"), "error": res.get("error")}
        done.append(j)
        n += 1
    # keep failed/done history limited
    history = [j for j in jobs if j.get("status") in ("done", "failed")][-30:]
    _write_queue(remaining + history)
    return {"ok": True, "processed": done, "remaining_pending": sum(1 for j in remaining if j.get("status") == "pending")}


def auto_learn_dataset_stats() -> dict[str, Any]:
    p = _dataset_path()
    n = 0
    bytes_ = 0
    if p.is_file():
        bytes_ = p.stat().st_size
        with p.open(encoding="utf-8", errors="replace") as f:
            for _ in f:
                n += 1
    return {
        "ok": True,
        "pairs": n,
        "size_bytes": bytes_,
        "path": str(p),
        "queue": str(_queue_path()),
        "weights_note": (
            "This dataset can be used for LoRA/fine-tune. "
            "Chat alone does not increase GGUF neural weights."
        ),
    }


def auto_learn_export_alpaca() -> dict[str, Any]:
    """Export dataset copy as alpaca-style JSONL (same format we store)."""
    src = _dataset_path()
    if not src.is_file():
        return {"ok": False, "error": "no dataset yet — learn topics first"}
    dest = _learn_dir() / f"alpaca_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
    dest.write_bytes(src.read_bytes())
    return {"ok": True, "path": str(dest), "pairs": auto_learn_dataset_stats().get("pairs")}


def auto_learn_finetune_hint() -> dict[str, Any]:
    """Explain how to actually update weights (external step)."""
    return {
        "ok": True,
        "reality": "GGUF weights increase only via fine-tuning (e.g. LoRA), not by chat memory alone.",
        "in_app": [
            "1) learn_once / auto_learn_run_queue → builds train_dataset.jsonl",
            "2) auto_learn_export_alpaca → export file",
            "3) Fine-tune with llama.cpp / unsloth / axolotl outside or future hook",
            "4) Convert adapter or merged model back to GGUF and load in Models",
        ],
        "dataset": str(_dataset_path()),
        "rag": "Until finetune, answers improve via RAG + saved knowledge (behavior, not weights).",
    }


AUTO_LEARN_TOOLS = {
    "learn_once": learn_once,
    "auto_learn_enqueue": auto_learn_enqueue,
    "auto_learn_list_queue": auto_learn_list_queue,
    "auto_learn_run_queue": auto_learn_run_queue,
    "auto_learn_dataset_stats": auto_learn_dataset_stats,
    "auto_learn_export_alpaca": auto_learn_export_alpaca,
    "auto_learn_finetune_hint": auto_learn_finetune_hint,
}
