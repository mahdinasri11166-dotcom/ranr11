# -*- coding: utf-8 -*-
"""Cyber risk management: classify actions, score risk, require controls."""
from __future__ import annotations
from typing import Any

# risk levels: low / medium / high / critical
TOOL_RISK = {
    "web_search": "low",
    "osint_quick": "low",
    "list_dir": "low",
    "read_file": "low",
    "ltm_search": "low",
    "plan_goal": "low",
    "system_health": "low",
    "write_file": "medium",
    "shell_exec": "high",
    "run_nmap": "medium",
    "run_nikto": "medium",
    "run_sqlmap": "high",
    "run_nuclei": "high",
    "winafl_run": "high",
    "frida_run": "high",
    "snafuzz_run": "critical",
    "deepzero_run": "high",
    "syzkaller_run": "critical",
}

CONTROLS = {
    "low": ["log"],
    "medium": ["log", "approval"],
    "high": ["log", "approval", "sandbox_preferred"],
    "critical": ["log", "approval", "sandbox_required", "scope_check"],
}


def assess_tool(name: str, arguments: dict | None = None) -> dict[str, Any]:
    level = TOOL_RISK.get(name, "medium")
    args = arguments or {}
    # escalate if destructive patterns
    blob = str(args).lower()
    if any(x in blob for x in ("rm -rf", "format", "del /f", "mimikatz", "powershell -enc")):
        level = "critical"
    return {
        "ok": True,
        "tool": name,
        "risk": level,
        "controls": CONTROLS.get(level, CONTROLS["medium"]),
        "note": "فقط روی اهداف دارای مجوز قانونی اجرا کنید.",
    }


def risk_summary(events: list[dict] | None = None) -> dict[str, Any]:
    counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for e in events or []:
        r = (e.get("risk") or e.get("level") or "medium")
        if r in counts:
            counts[r] += 1
    score = counts["low"] * 1 + counts["medium"] * 3 + counts["high"] * 7 + counts["critical"] * 15
    band = "green" if score < 10 else ("yellow" if score < 30 else "red")
    return {"ok": True, "counts": counts, "score": score, "band": band}
