# -*- coding: utf-8 -*-
"""System health dashboard data."""
from __future__ import annotations
import os, sys, shutil
from pathlib import Path
from typing import Any
from config_loader import ROOT

def health_snapshot(engine=None) -> dict[str, Any]:
    ram = disk = None
    try:
        import psutil
        vm = psutil.virtual_memory()
        ram = {"total_gb": round(vm.total/1024**3, 2), "used_gb": round(vm.used/1024**3, 2), "percent": vm.percent}
        d = psutil.disk_usage(str(ROOT))
        disk = {"total_gb": round(d.total/1024**3, 2), "used_percent": d.percent}
    except Exception:
        pass
    model = None
    backend = None
    if engine is not None:
        model = getattr(engine, "model_path", None)
        model = str(model) if model else None
        backend = getattr(engine, "backend", None)
    tools = {}
    for name in ("nmap", "frida", "r2", "afl-fuzz", "python"):
        tools[name] = bool(shutil.which(name) or shutil.which(name + ".exe"))
    return {
        "ok": True,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "ram": ram,
        "disk": disk,
        "model_loaded": model,
        "backend": backend,
        "tools_on_path": tools,
        "legacy": os.environ.get("GGUF_OS_CLASS"),
    }
