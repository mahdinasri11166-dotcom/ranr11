# -*- coding: utf-8 -*-
"""
Browser cache management for Windows 7 / 8 / 10 / 11.

Detects Chrome, Edge, Firefox, Opera, Brave profiles under classic paths.
Lists size, optionally clears Cache folders (with approval via tool policy).

Does NOT steal cookies/passwords — only cache/media/code_cache style dirs.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def _dir_size(path: Path, limit_files: int = 8000) -> int:
    total = 0
    n = 0
    try:
        for root, dirs, files in os.walk(path):
            # skip heavy nested if too many
            for f in files:
                try:
                    total += (Path(root) / f).stat().st_size
                except Exception:
                    pass
                n += 1
                if n >= limit_files:
                    return total
    except Exception:
        pass
    return total


def _browser_roots() -> list[dict[str, Any]]:
    la = _local_appdata()
    ap = _appdata()
    candidates = [
        {"name": "Chrome", "root": la / "Google" / "Chrome" / "User Data"},
        {"name": "Edge", "root": la / "Microsoft" / "Edge" / "User Data"},
        {"name": "Brave", "root": la / "BraveSoftware" / "Brave-Browser" / "User Data"},
        {"name": "Opera", "root": ap / "Opera Software" / "Opera Stable"},
        {"name": "Firefox", "root": ap / "Mozilla" / "Firefox" / "Profiles"},
        # Win7-era IE / legacy paths rarely useful for cache clear
        {"name": "IE_Cache", "root": la / "Microsoft" / "Windows" / "INetCache"},
        {"name": "Temp_Internet", "root": la / "Microsoft" / "Windows" / "Temporary Internet Files"},
    ]
    return candidates


# Chromium profile cache relative folders
_CHROMIUM_CACHE_PARTS = (
    "Cache",
    "Code Cache",
    "GPUCache",
    "Service Worker" + os.sep + "CacheStorage",
    "Media Cache",
    "ShaderCache",
)


def _chromium_cache_dirs(user_data: Path) -> list[Path]:
    out = []
    if not user_data.is_dir():
        return out
    # Default + Profile *
    profiles = [user_data / "Default"]
    try:
        profiles += [p for p in user_data.iterdir() if p.is_dir() and p.name.startswith("Profile")]
    except Exception:
        pass
    for prof in profiles:
        for part in _CHROMIUM_CACHE_PARTS:
            d = prof / part
            if d.is_dir():
                out.append(d)
    return out


def _firefox_cache_dirs(profiles_root: Path) -> list[Path]:
    out = []
    if not profiles_root.is_dir():
        return out
    try:
        for p in profiles_root.iterdir():
            if not p.is_dir():
                continue
            for name in ("cache2", "startupCache", "thumbnails"):
                d = p / name
                if d.is_dir():
                    out.append(d)
    except Exception:
        pass
    return out


def browser_cache_scan() -> dict[str, Any]:
    """Scan installed browsers and estimate cache sizes (Windows 7–11 paths)."""
    items = []
    total = 0
    for b in _browser_roots():
        root = b["root"]
        if not root.exists():
            items.append({"name": b["name"], "installed": False, "path": str(root)})
            continue
        caches: list[Path] = []
        if b["name"] == "Firefox":
            caches = _firefox_cache_dirs(root)
        elif b["name"] in ("IE_Cache", "Temp_Internet"):
            caches = [root] if root.is_dir() else []
        elif b["name"] == "Opera":
            # Opera structure similar to chromium under nested path
            caches = _chromium_cache_dirs(root) if root.is_dir() else []
            if not caches and (root / "Cache").is_dir():
                caches = [root / "Cache"]
        else:
            caches = _chromium_cache_dirs(root)
        entries = []
        size_sum = 0
        for c in caches:
            sz = _dir_size(c)
            size_sum += sz
            entries.append({"path": str(c), "size_bytes": sz})
        total += size_sum
        items.append({
            "name": b["name"],
            "installed": True,
            "path": str(root),
            "cache_dirs": entries,
            "size_bytes": size_sum,
            "size_mb": round(size_sum / (1024 * 1024), 2),
        })
    return {
        "ok": True,
        "platform": sys.platform,
        "windows_note": "Paths valid for Win7/8/10/11 when browsers use default install",
        "total_bytes": total,
        "total_mb": round(total / (1024 * 1024), 2),
        "browsers": items,
    }


def _rm_tree_contents(path: Path) -> tuple[int, int]:
    """Delete contents of path; return (files_removed, bytes_freed approx)."""
    files = 0
    freed = 0
    if not path.is_dir():
        return 0, 0
    for root, dirs, filenames in os.walk(path, topdown=False):
        for name in filenames:
            fp = Path(root) / name
            try:
                freed += fp.stat().st_size
                fp.unlink()
                files += 1
            except Exception:
                pass
        for name in dirs:
            dp = Path(root) / name
            try:
                dp.rmdir()
            except Exception:
                pass
    return files, freed


def browser_cache_clear(
    browser: str = "all",
    confirm: bool = False,
) -> dict[str, Any]:
    """
    Clear cache folders for a browser or all detected.

    Args:
        browser: chrome|edge|brave|firefox|opera|ie|all
        confirm: must be True to delete
    """
    if not confirm:
        return {
            "ok": False,
            "error": "confirm=true required",
            "hint": "Close browsers first. This only clears Cache folders, not passwords.",
        }
    scan = browser_cache_scan()
    name_map = {
        "chrome": "Chrome",
        "edge": "Edge",
        "brave": "Brave",
        "firefox": "Firefox",
        "opera": "Opera",
        "ie": "IE_Cache",
        "all": None,
    }
    target = name_map.get((browser or "all").strip().lower(), browser)
    results = []
    total_files = 0
    total_freed = 0
    for b in scan.get("browsers") or []:
        if not b.get("installed"):
            continue
        if target and b.get("name") != target and not (
            target == "IE_Cache" and b.get("name") in ("IE_Cache", "Temp_Internet")
        ):
            continue
        for ent in b.get("cache_dirs") or []:
            p = Path(ent["path"])
            files, freed = _rm_tree_contents(p)
            total_files += files
            total_freed += freed
            results.append({"path": str(p), "files": files, "freed_bytes": freed})
    return {
        "ok": True,
        "browser": browser,
        "cleared": results,
        "files_removed": total_files,
        "freed_bytes": total_freed,
        "freed_mb": round(total_freed / (1024 * 1024), 2),
        "note": "Close the browser before clearing for best results. Win7–11 supported.",
    }


BROWSER_CACHE_TOOLS = {
    "browser_cache_scan": browser_cache_scan,
    "browser_cache_clear": browser_cache_clear,
}
