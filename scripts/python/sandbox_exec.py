# -*- coding: utf-8 -*-
"""Lightweight sandbox: force cwd under workspace/sandbox and strip dangerous env."""
from __future__ import annotations
import os, subprocess
from pathlib import Path
from typing import Any
from config_loader import workspace_dir

def sandbox_dir() -> Path:
    d = workspace_dir() / "sandbox"
    d.mkdir(parents=True, exist_ok=True)
    return d

def run_sandboxed(cmd: list[str], timeout: int = 120) -> dict[str, Any]:
    cwd = sandbox_dir()
    env = os.environ.copy()
    # do not inherit extra secrets
    for k in list(env):
        if k.upper() in ("AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY"):
            env.pop(k, None)
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, env=env)
        return {"ok": r.returncode == 0, "code": r.returncode, "stdout": (r.stdout or "")[-6000:], "stderr": (r.stderr or "")[-3000:], "cwd": str(cwd)}
    except Exception as e:
        return {"ok": False, "error": str(e), "cwd": str(cwd)}
