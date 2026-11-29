# -*- coding: utf-8 -*-
"""Long-term memory: JSONL store + optional Chroma; falls back to rag_local."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from config_loader import workspace_dir

def _dir() -> Path:
    d = workspace_dir() / "ltm"
    d.mkdir(parents=True, exist_ok=True)
    return d

def _store() -> Path:
    return _dir() / "memories.jsonl"

def add_memory(text: str, *, tags: list[str] | None = None, meta: dict | None = None) -> dict[str, Any]:
    text = (text or "").strip()
    if len(text) < 5:
        return {"ok": False, "error": "empty"}
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "text": text[:8000],
        "tags": tags or [],
        "meta": meta or {},
    }
    with _store().open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    # optional chroma
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(_dir() / "chroma"))
        col = client.get_or_create_collection("elf_ranr_ltm")
        mid = entry["ts"].replace(":", "-")
        col.add(documents=[entry["text"]], ids=[mid], metadatas=[{"tags": ",".join(entry["tags"])}])
        entry["chroma"] = True
    except Exception:
        entry["chroma"] = False
    return {"ok": True, "stored": True, "chroma": entry.get("chroma")}

def search_memory(query: str, limit: int = 5) -> dict[str, Any]:
    query = (query or "").strip()
    hits = []
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(_dir() / "chroma"))
        col = client.get_or_create_collection("elf_ranr_ltm")
        r = col.query(query_texts=[query], n_results=max(1, min(limit, 10)))
        docs = (r.get("documents") or [[]])[0]
        hits = [{"text": d, "source": "chroma"} for d in docs]
    except Exception:
        # fallback scan jsonl
        q = query.lower()
        if _store().is_file():
            for line in _store().read_text(encoding="utf-8", errors="ignore").splitlines()[-500:]:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if q in (o.get("text") or "").lower():
                    hits.append({"text": o.get("text"), "source": "jsonl", "ts": o.get("ts")})
                if len(hits) >= limit:
                    break
    return {"ok": True, "hits": hits[:limit], "count": len(hits)}

def remember_scan(target: str, summary: str) -> dict[str, Any]:
    return add_memory(f"Scan/target {target}: {summary}", tags=["scan", "recon"], meta={"target": target})
