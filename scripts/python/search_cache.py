# -*- coding: utf-8 -*-
"""
Disk cache for web search results.

- Keyed by normalized query + max_results
- TTL default 24h (configurable)
- Tools: cache lookup, store, list, clear, stats
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from config_loader import workspace_dir, ROOT

DEFAULT_TTL_SEC = 24 * 3600
MAX_ENTRIES = 500
_MEM_CACHE: dict[str, tuple[float, dict]] = {}
_MEM_MAX = 64


def _cache_dir() -> Path:
    d = workspace_dir() / "search_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _meta_path() -> Path:
    return _cache_dir() / "_index.json"


def _norm_query(q: str) -> str:
    return " ".join((q or "").strip().lower().split())


def _key(query: str, max_results: int = 8) -> str:
    raw = f"{_norm_query(query)}|{int(max_results)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _load_index() -> dict[str, Any]:
    p = _meta_path()
    if not p.is_file():
        return {"entries": {}, "ttl_sec": DEFAULT_TTL_SEC}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"entries": {}, "ttl_sec": DEFAULT_TTL_SEC}


def _save_index(idx: dict[str, Any]) -> None:
    _meta_path().write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


def get_ttl() -> int:
    idx = _load_index()
    try:
        return max(60, int(idx.get("ttl_sec") or DEFAULT_TTL_SEC))
    except Exception:
        return DEFAULT_TTL_SEC


def set_ttl(seconds: int = DEFAULT_TTL_SEC) -> dict[str, Any]:
    idx = _load_index()
    idx["ttl_sec"] = max(60, min(int(seconds), 30 * 24 * 3600))
    _save_index(idx)
    return {"ok": True, "ttl_sec": idx["ttl_sec"]}


def cache_get(query: str, max_results: int = 8) -> dict[str, Any] | None:
    """Return cached payload dict or None if miss/expired. Memory then disk."""
    k = _key(query, max_results)
    # hot memory layer
    try:
        ent = _MEM_CACHE.get(k)
        if ent:
            ts, data = ent
            if time.time() - ts <= get_ttl():
                out = dict(data)
                out["cache_hit"] = True
                out["cache_layer"] = "memory"
                out["cache_age_sec"] = int(time.time() - ts)
                return out
            else:
                _MEM_CACHE.pop(k, None)
    except Exception:
        pass
    idx = _load_index()
    ent = (idx.get("entries") or {}).get(k)
    if not ent:
        return None
    ts = float(ent.get("ts") or 0)
    ttl = get_ttl()
    if time.time() - ts > ttl:
        # expired — remove file
        try:
            fp = _cache_dir() / f"{k}.json"
            if fp.is_file():
                fp.unlink()
        except Exception:
            pass
        entries = idx.get("entries") or {}
        entries.pop(k, None)
        idx["entries"] = entries
        _save_index(idx)
        return None
    fp = _cache_dir() / f"{k}.json"
    if not fp.is_file():
        return None
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        data["cache_hit"] = True
        data["cache_age_sec"] = int(time.time() - ts)
        data["cache_layer"] = "disk"
        try:
            _MEM_CACHE[k] = (ts, {x: data[x] for x in data if x not in ("cache_hit", "cache_age_sec", "cache_layer")})
            if len(_MEM_CACHE) > _MEM_MAX:
                oldest = sorted(_MEM_CACHE.items(), key=lambda kv: kv[1][0])[: len(_MEM_CACHE) - _MEM_MAX]
                for ok, _ in oldest:
                    _MEM_CACHE.pop(ok, None)
        except Exception:
            pass
        return data
    except Exception:
        return None


def cache_put(query: str, max_results: int, payload: dict[str, Any]) -> None:
    if not payload or not payload.get("ok"):
        return
    k = _key(query, max_results)
    fp = _cache_dir() / f"{k}.json"
    store = dict(payload)
    store.pop("cache_hit", None)
    store.pop("cache_age_sec", None)
    store["cached_query"] = query
    try:
        fp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        return
    idx = _load_index()
    entries = idx.setdefault("entries", {})
    entries[k] = {
        "ts": time.time(),
        "query": _norm_query(query),
        "max_results": int(max_results),
        "count": payload.get("count") or len(payload.get("results") or []),
    }
    # prune oldest if over limit
    if len(entries) > MAX_ENTRIES:
        ordered = sorted(entries.items(), key=lambda kv: float(kv[1].get("ts") or 0))
        for old_k, _ in ordered[: len(entries) - MAX_ENTRIES]:
            entries.pop(old_k, None)
            try:
                (_cache_dir() / f"{old_k}.json").unlink(missing_ok=True)
            except Exception:
                pass
    idx["entries"] = entries
    _save_index(idx)
    try:
        _MEM_CACHE[k] = (time.time(), store)
        if len(_MEM_CACHE) > _MEM_MAX:
            oldest = sorted(_MEM_CACHE.items(), key=lambda kv: kv[1][0])[: len(_MEM_CACHE) - _MEM_MAX]
            for ok, _ in oldest:
                _MEM_CACHE.pop(ok, None)
    except Exception:
        pass


def search_cache_list(limit: int = 50) -> dict[str, Any]:
    idx = _load_index()
    entries = idx.get("entries") or {}
    rows = []
    now = time.time()
    ttl = get_ttl()
    for k, ent in sorted(entries.items(), key=lambda kv: float(kv[1].get("ts") or 0), reverse=True):
        age = now - float(ent.get("ts") or 0)
        rows.append({
            "key": k,
            "query": ent.get("query"),
            "max_results": ent.get("max_results"),
            "count": ent.get("count"),
            "age_sec": int(age),
            "expired": age > ttl,
        })
        if len(rows) >= max(1, min(int(limit or 50), 200)):
            break
    return {
        "ok": True,
        "ttl_sec": ttl,
        "total_entries": len(entries),
        "items": rows,
        "path": str(_cache_dir()),
    }


def search_cache_clear(only_expired: bool = False) -> dict[str, Any]:
    idx = _load_index()
    entries = idx.get("entries") or {}
    ttl = get_ttl()
    now = time.time()
    removed = 0
    keep = {}
    for k, ent in entries.items():
        age = now - float(ent.get("ts") or 0)
        if only_expired and age <= ttl:
            keep[k] = ent
            continue
        try:
            (_cache_dir() / f"{k}.json").unlink(missing_ok=True)
        except Exception:
            pass
        removed += 1
    idx["entries"] = keep if only_expired else {}
    if not only_expired:
        # wipe any leftover json except index
        for fp in _cache_dir().glob("*.json"):
            if fp.name == "_index.json":
                continue
            try:
                fp.unlink()
            except Exception:
                pass
        idx["entries"] = {}
    _save_index(idx)
    if not only_expired:
        _MEM_CACHE.clear()
    return {"ok": True, "removed": removed, "only_expired": only_expired, "remaining": len(idx.get("entries") or {})}


def search_cache_stats() -> dict[str, Any]:
    listing = search_cache_list(limit=500)
    total = listing.get("total_entries") or 0
    expired = sum(1 for x in listing.get("items") or [] if x.get("expired"))
    size = 0
    try:
        for fp in _cache_dir().glob("*.json"):
            size += fp.stat().st_size
    except Exception:
        pass
    return {
        "ok": True,
        "entries": total,
        "expired": expired,
        "ttl_sec": get_ttl(),
        "size_bytes": size,
        "path": str(_cache_dir()),
    }


CACHE_TOOLS = {
    "search_cache_list": search_cache_list,
    "search_cache_clear": lambda only_expired=False: search_cache_clear(only_expired=bool(only_expired)),
    "search_cache_stats": search_cache_stats,
    "search_cache_set_ttl": lambda seconds=86400: set_ttl(int(seconds)),
}
