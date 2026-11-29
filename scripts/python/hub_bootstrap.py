# -*- coding: utf-8 -*-
"""
Hub bootstrap — version, mixin binds, shared UI wiring.
Keeps app_hub thinner: one place to register UI mixins.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from config_loader import ROOT


def read_version() -> str:
    try:
        return str(json.loads((ROOT / "version.json").read_text(encoding="utf-8")).get("version") or "0")
    except Exception:
        return "0"


def safe_int(val: Any, default: int = 0, lo: int | None = None, hi: int | None = None) -> int:
    try:
        n = int(float(str(val).strip()))
    except Exception:
        return default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def safe_float(val: Any, default: float = 0.0, lo: float | None = None, hi: float | None = None) -> float:
    try:
        n = float(str(val).strip())
    except Exception:
        return default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def bind_all_ui(ui: dict, font_fn: Callable) -> None:
    """Bind theme dict + font into every UI mixin module."""
    pairs = []
    try:
        from security_tools import bind_ui as b1
        pairs.append(b1)
    except Exception:
        pass
    for mod_name, attr in (
        ("osint_ui", "bind_ui"),
        ("doctor_ui", "bind_ui"),
        ("agent_ui", "bind_ui"),
        ("git_ui", "bind_ui"),
        ("settings_ui", "bind_ui"),
        ("models_ui", "bind_ui"),
        ("chat_ui", "bind_ui"),
    ):
        try:
            m = __import__(mod_name, fromlist=[attr])
            pairs.append(getattr(m, attr))
        except Exception:
            pass
    try:
        from ui_theme import bind_theme
        bind_theme(ui, font_fn)
    except Exception:
        pass
    for fn in pairs:
        try:
            fn(ui, font_fn)
        except Exception:
            pass


def load_mixins():
    """Import mixin classes; return tuple of classes (may be empty on failure)."""
    out = []
    for mod_name, cls_name in (
        ("security_tools", "SecurityToolsMixin"),
        ("osint_ui", "OsintUIMixin"),
        ("doctor_ui", "DoctorUIMixin"),
        ("agent_ui", "AgentUIMixin"),
        ("git_ui", "GitUIMixin"),
        ("settings_ui", "SettingsUIMixin"),
        ("models_ui", "ModelsUIMixin"),
        ("chat_ui", "ChatUIMixin"),
    ):
        try:
            m = __import__(mod_name, fromlist=[cls_name])
            out.append(getattr(m, cls_name))
        except Exception:
            pass
    return tuple(out)
