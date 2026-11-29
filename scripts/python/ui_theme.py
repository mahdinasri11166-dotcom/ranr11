# -*- coding: utf-8 -*-
"""Shared UI theme — single source for colors/fonts helpers."""
from __future__ import annotations
from typing import Any, Callable

DEFAULT_UI: dict[str, str] = {
    "bg": "#0a0a0a",
    "panel": "#0b1220",
    "card": "#151c2c",
    "border": "#1f2937",
    "text": "#e5e7eb",
    "muted": "#9ca3af",
    "accent": "#a3e635",
    "danger": "#ef4444",
    "nav_active": "#1a2332",
    "nav_hover": "#1e293b",
    "text_dim": "#6b7280",
}

_UI: dict[str, str] = dict(DEFAULT_UI)
_font: Callable[..., Any] | None = None


def bind_theme(ui_dict: dict | None, font_fn=None) -> None:
    global _UI, _font
    if ui_dict:
        _UI = {**DEFAULT_UI, **ui_dict}
    if font_fn is not None:
        _font = font_fn


def ui(key: str, default: str | None = None) -> str:
    if default is None:
        default = DEFAULT_UI.get(key, "#151c2c")
    return _UI.get(key, default)


def font(*args, **kwargs):
    if _font:
        return _font(*args, **kwargs)
    try:
        import customtkinter as ctk
        return ctk.CTkFont(*args, **kwargs)
    except Exception:
        return None
