# -*- coding: utf-8 -*-
"""
Continuous learning loop for Elf Ranr.

Reality check:
  - Chat/RAG memory improves answers immediately without changing GGUF weights.
  - True weight growth needs a fine-tune job (LoRA) on collected JSONL.

This module:
  1) Logs every chat turn, tool result, search, and ingested file.
  2) Builds train_dataset.jsonl pairs for later LoRA.
  3) Saves knowledge notes + optional RAG reindex.
"""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config_loader import ROOT, workspace_dir, load_ini, save_ini


def _dir() -> Path:
    d = workspace_dir() / "continuous_learn"
    d.mkdir(parents=True, exist_ok=True)
    (d / "files").mkdir(exist_ok=True)
    return d


def _dataset() -> Path:
    # unified with auto_learn when possible
    al = workspace_dir() / "auto_learn" / "train_dataset.jsonl"
    al.parent.mkdir(parents=True, exist_ok=True)
    return al


def _events() -> Path:
    return _dir() / "events.jsonl"


def is_enabled() -> bool:
    cfg = load_ini() or {}
    v = cfg.get("continuous_learn", "1")
    return str(v).lower() in ("1", "true", "yes", "on")


def set_enabled(on: bool) -> None:
    cfg = load_ini() or {}
    cfg["continuous_learn"] = "1" if on else "0"
    save_ini(cfg)


def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def add_training_pair(instruction: str, output: str, source: str = "manual") -> None:
    """Public API for feedback / external callers."""
    _pair(instruction, output, source)


def _pair(instruction: str, output: str, source: str) -> None:
    instruction = (instruction or "").strip()
    output = (output or "").strip()
    if len(instruction) < 3 or len(output) < 3:
        return
    if len(instruction) > 6000:
        instruction = instruction[:6000]
    if len(output) > 8000:
        output = output[:8000]
    _append_jsonl(
        _dataset(),
        {
            "instruction": instruction,
            "input": "",
            "output": output,
            "source": source,
            "ts": datetime.now(timezone.utc).isoformat(),
        },
    )


def log_event(kind: str, payload: dict[str, Any]) -> None:
    if not is_enabled():
        return
    e = {"kind": kind, "ts": datetime.now(timezone.utc).isoformat(), **payload}
    try:
        _append_jsonl(_events(), e)
    except Exception:
        pass


def learn_from_chat(user: str, assistant: str, *, meta: dict | None = None) -> None:
    if not is_enabled():
        return
    log_event("chat", {"user": (user or "")[:2000], "assistant": (assistant or "")[:2000], **(meta or {})})
    _pair(user, assistant, "chat")


def learn_from_tool(name: str, arguments: dict | None, result: dict | Any) -> None:
    if not is_enabled():
        return
    args_s = json.dumps(arguments or {}, ensure_ascii=False)[:3000]
    if isinstance(result, dict):
        out = json.dumps(result, ensure_ascii=False)[:8000]
        ok = result.get("ok")
    else:
        out = str(result)[:8000]
        ok = True
    log_event("tool", {"tool": name, "ok": ok, "args": args_s[:500]})
    _pair(
        f"Tool {name} with args {args_s}\nSummarize the result and key facts.",
        out,
        f"tool:{name}",
    )


def learn_from_search(query: str, results_text: str) -> None:
    if not is_enabled():
        return
    log_event("search", {"query": (query or "")[:500]})
    _pair(
        f"Search query: {query}\nExtract useful facts.",
        (results_text or "")[:8000],
        "search",
    )
    try:
        from learn_tools import save_knowledge
        save_knowledge(f"search:{query[:80]}", results_text[:12000], source="search", tags=["search", "auto"])
    except Exception:
        pass


def learn_from_file(path: str | Path, text: str | None = None) -> dict[str, Any]:
    if not is_enabled():
        return {"ok": False, "error": "continuous_learn disabled"}
    path = Path(path)
    body = text
    if body is None:
        try:
            if path.suffix.lower() in (".txt", ".md", ".json", ".csv", ".log", ".py"):
                body = path.read_text(encoding="utf-8", errors="replace")
            else:
                # best effort copy reference
                body = f"[file] {path.name} size={path.stat().st_size}"
        except Exception as e:
            return {"ok": False, "error": str(e)}
    body = (body or "")[:50000]
    h = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:10]
    dest = _dir() / "files" / f"{h}_{path.name}.txt"
    try:
        dest.write_text(body, encoding="utf-8")
    except Exception:
        pass
    log_event("file", {"path": str(path), "chars": len(body)})
    # chunk into training pairs
    chunks = [body[i : i + 1500] for i in range(0, min(len(body), 15000), 1500)]
    for i, ch in enumerate(chunks[:8]):
        _pair(
            f"From file {path.name} part {i+1}, extract key points and teachable facts.",
            ch,
            f"file:{path.name}",
        )
    try:
        from learn_tools import save_knowledge
        save_knowledge(path.stem, body[:15000], source=str(path), tags=["file", "upload"])
    except Exception:
        pass
    return {"ok": True, "chunks": len(chunks), "path": str(path)}


def refresh_rag() -> dict[str, Any]:
    try:
        from rag_local import build_index
        # include continuous_learn folder
        return build_index(max_docs=500)
    except Exception as e:
        return {"ok": False, "error": str(e)}


def status() -> dict[str, Any]:
    ds = _dataset()
    n = 0
    if ds.is_file():
        try:
            n = sum(1 for _ in ds.open("r", encoding="utf-8") if _.strip())
        except Exception:
            n = 0
    return {
        "ok": True,
        "enabled": is_enabled(),
        "dataset": str(ds),
        "pairs": n,
        "events": str(_events()),
        "note": "وزن GGUF با چت عوض نمی‌شود؛ برای افزایش وزن واقعی finetune_prepare_scripts / LoRA را اجرا کنید.",
    }


def maybe_prepare_finetune() -> dict[str, Any]:
    st = status()
    if st.get("pairs", 0) < 20:
        return {"ok": False, "error": "حداقل ۲۰ جفت آموزشی لازم است", "status": st}
    try:
        from finetune_pipeline import finetune_prepare_scripts
        classic = finetune_prepare_scripts()
    except Exception as e:
        classic = {"ok": False, "error": str(e)}
    try:
        from qlora_pipeline import qlora_prepare
        qlora = qlora_prepare()
    except Exception as e:
        qlora = {"ok": False, "error": str(e)}
    return {"ok": bool(classic.get("ok") or qlora.get("ok")), "lora": classic, "qlora": qlora, "status": st}


def maybe_prepare_qlora() -> dict[str, Any]:
    st = status()
    if st.get("pairs", 0) < 5:
        return {"ok": False, "error": "حداقل ۵ جفت لازم است", "status": st}
    from qlora_pipeline import qlora_prepare
    return qlora_prepare()
