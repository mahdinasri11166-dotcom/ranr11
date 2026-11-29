# -*- coding: utf-8 -*-
"""Minimal SemVer helpers for Elf Ranr (MAJOR.MINOR.PATCH)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config_loader import ROOT

_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$")


def parse(version: str) -> tuple[int, int, int, str, str]:
    m = _SEMVER.match((version or "").strip())
    if not m:
        raise ValueError(f"invalid semver: {version!r}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4) or "", m.group(5) or ""


def format_version(major: int, minor: int, patch: int, pre: str = "", build: str = "") -> str:
    v = f"{major}.{minor}.{patch}"
    if pre:
        v += f"-{pre}"
    if build:
        v += f"+{build}"
    return v


def read_version() -> str:
    p = ROOT / "version.json"
    try:
        return str(json.loads(p.read_text(encoding="utf-8")).get("version") or "0.0.0")
    except Exception:
        return "0.0.0"


def bump(part: str = "patch") -> dict[str, Any]:
    """part: major | minor | patch — updates version.json and returns new version."""
    cur = read_version()
    major, minor, patch, pre, build = parse(cur.split("+")[0] if "+" in cur else cur)
    # ignore pre for bump base
    major, minor, patch, _, _ = parse(f"{major}.{minor}.{patch}")
    if part == "major":
        major, minor, patch = major + 1, 0, 0
    elif part == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    new = format_version(major, minor, patch)
    data = {}
    vp = ROOT / "version.json"
    if vp.is_file():
        try:
            data = json.loads(vp.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    data["version"] = new
    data["name"] = data.get("name") or "Elf Ranr"
    data["team"] = data.get("team") or "توسعه نو"
    data["email"] = data.get("email") or "newdevelopmentir@gmail.com"
    vp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # sync NSI if present
    nsi = ROOT / "installer" / "GGUF-Runner.nsi"
    if nsi.is_file():
        txt = nsi.read_text(encoding="utf-8", errors="replace")
        txt = re.sub(r'!define APP_VERSION ".*?"', f'!define APP_VERSION "{new}"', txt)
        nsi.write_text(txt, encoding="utf-8")
    return {"ok": True, "old": cur, "version": new}


def compare(a: str, b: str) -> int:
    """-1 if a<b, 0 if equal, 1 if a>b (ignores pre/build for simplicity)."""
    pa = parse(a if _SEMVER.match(a) else f"{a}.0.0" if a.count('.')==1 else a)
    pb = parse(b if _SEMVER.match(b) else b)
    ta, tb = pa[:3], pb[:3]
    return (ta > tb) - (ta < tb)
