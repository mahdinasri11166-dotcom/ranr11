# -*- coding: utf-8 -*-
"""Manage Python packages for Elf Ranr (check / install core)."""
from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from config_loader import ROOT

CORE = [
    ("customtkinter", "customtkinter"),
    ("requests", "requests"),
    ("PIL", "Pillow"),
    ("numpy", "numpy"),
    ("psutil", "psutil"),
]
OPTIONAL = [
    ("llama_cpp", "llama-cpp-python"),
    ("pypdf", "pypdf"),
]


def _pip(*args: str) -> dict[str, Any]:
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", *args],
            capture_output=True, text=True, timeout=600,
        )
        return {
            "ok": r.returncode == 0,
            "code": r.returncode,
            "stdout": (r.stdout or "")[-2000:],
            "stderr": (r.stderr or "")[-1000:],
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def status() -> dict[str, Any]:
    rows = []
    for mod, pip_name in CORE + OPTIONAL:
        try:
            importlib.import_module(mod)
            rows.append({"module": mod, "package": pip_name, "ok": True})
        except Exception as e:
            rows.append({"module": mod, "package": pip_name, "ok": False, "error": str(e)[:120]})
    return {"ok": True, "python": sys.version.split()[0], "packages": rows}


def ensure_core(online: bool = True) -> dict[str, Any]:
    st = status()
    missing = [p["package"] for p in st["packages"] if not p["ok"] and p["package"] in {x[1] for x in CORE}]
    if not missing:
        return {"ok": True, "installed": [], "status": st}
    if not online:
        return {"ok": False, "error": "offline and packages missing", "missing": missing}
    res = _pip("install", "--disable-pip-version-check", *missing)
    return {"ok": res.get("ok"), "installed": missing, "pip": res, "status": status()}


def install_from_file(which: str = "core") -> dict[str, Any]:
    names = {
        "core": "requirements-core.txt",
        "inference": "requirements-inference.txt",
        "win7": "requirements-win7.txt",
        "optional": "requirements-optional.txt",
        "all": "requirements.txt",
    }
    path = ROOT / names.get(which, "requirements-core.txt")
    if not path.is_file():
        return {"ok": False, "error": f"missing {path}"}
    return _pip("install", "-r", str(path), "--disable-pip-version-check")
