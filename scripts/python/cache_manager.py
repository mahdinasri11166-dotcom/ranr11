# -*- coding: utf-8 -*-
"""Unified cache management: search, browser, LTM temp, downloads partials."""
from __future__ import annotations
import shutil
import time
from pathlib import Path
from typing import Any
from config_loader import workspace_dir, ROOT


def _dirs() -> dict[str, Path]:
    ws = workspace_dir()
    return {
        "search_cache": ws / "search_cache",
        "browser_cache": ws / "browser_cache",
        "hf_partials": (ROOT / "models"),
        "rag_index": ws / "osint" / "rag_index.json",
        "pycache_hint": ROOT / "scripts" / "python" / "__pycache__",
    }


def cache_stats() -> dict[str, Any]:
    out = {}
    total = 0
    for name, p in _dirs().items():
        size = 0
        count = 0
        try:
            if p.is_file():
                size = p.stat().st_size
                count = 1
            elif p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        # skip huge models
                        if f.suffix.lower() in (".gguf", ".safetensors", ".bin"):
                            continue
                        if f.suffix.lower() == ".part":
                            size += f.stat().st_size
                            count += 1
                        elif name != "hf_partials":
                            size += f.stat().st_size
                            count += 1
        except Exception:
            pass
        out[name] = {"path": str(p), "bytes": size, "files": count}
        total += size
    return {"ok": True, "caches": out, "total_bytes": total, "total_mb": round(total / 1024 / 1024, 2)}


def clear_cache(which: str = "all") -> dict[str, Any]:
    """which: all | search | browser | partials | rag"""
    removed = []
    errors = []
    mapping = {
        "search": ["search_cache"],
        "browser": ["browser_cache"],
        "rag": ["rag_index"],
        "partials": ["hf_partials"],
        "all": ["search_cache", "browser_cache", "rag_index"],
    }
    keys = mapping.get(which, mapping["all"])
    dirs = _dirs()
    for k in keys:
        p = dirs.get(k)
        if not p:
            continue
        try:
            if k == "hf_partials" and p.is_dir():
                for f in p.glob("*.part"):
                    f.unlink(missing_ok=True)
                    removed.append(str(f))
            elif p.is_file():
                p.unlink(missing_ok=True)
                removed.append(str(p))
            elif p.is_dir():
                for f in p.rglob("*"):
                    if f.is_file():
                        f.unlink(missing_ok=True)
                        removed.append(str(f))
        except Exception as e:
            errors.append(f"{k}: {e}")
    # clear in-memory search cache if any
    try:
        import search_cache
        if hasattr(search_cache, "_MEM_CACHE"):
            search_cache._MEM_CACHE.clear()
    except Exception:
        pass
    return {"ok": not errors, "removed_count": len(removed), "errors": errors, "stats": cache_stats()}


def purge_old(max_age_hours: int = 72) -> dict[str, Any]:
    cutoff = time.time() - max_age_hours * 3600
    n = 0
    for key in ("search_cache", "browser_cache"):
        p = _dirs()[key]
        if not p.is_dir():
            continue
        for f in p.rglob("*"):
            try:
                if f.is_file() and f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)
                    n += 1
            except Exception:
                pass
    return {"ok": True, "purged_files": n, "max_age_hours": max_age_hours}
