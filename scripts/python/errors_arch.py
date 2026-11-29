# -*- coding: utf-8 -*-
"""
Error management architecture (contract for tools & engine).

Layers:
  1) Boundary  — execute_tool / UI: never raise to crash the app; return envelope
  2) Domain    — engine/load: map OS/DLL errors to user-facing Persian messages
  3) Audit     — audit_log + logs/app.log for forensics
  4) Recovery  — bootstrap, fix_llama_win7, cache clear, cloud retry

Envelope:
  {"ok": bool, "error": str|None, "code": str|None, "data": Any}
"""
from __future__ import annotations
from typing import Any


def ok(data: Any = None, **extra) -> dict[str, Any]:
    out = {"ok": True, "error": None}
    if data is not None:
        out["data"] = data
    out.update(extra)
    return out


def fail(message: str, *, code: str | None = None, **extra) -> dict[str, Any]:
    out = {"ok": False, "error": str(message)}
    if code:
        out["code"] = code
    out.update(extra)
    return out


def from_exception(e: BaseException, *, code: str | None = None) -> dict[str, Any]:
    return fail(str(e), code=code or type(e).__name__)
