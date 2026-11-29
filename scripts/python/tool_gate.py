# -*- coding: utf-8 -*-
"""
Unified tool gate for chat + agent:
  1) optional UI approval for sensitive tools
  2) whitelist check for network/offensive tools (target/url/host/domain)
  3) then execute_tool

Used so the model / intent router / slash commands share one policy path.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from agent_tools import execute_tool, needs_approval, TOOLS

# Tools that must pass whitelist on a target-like argument
WHITELIST_TOOLS = {
    "run_nmap", "run_sqlmap", "run_sqlmap_lab", "run_nuclei", "run_nikto",
    "run_ffuf", "run_amass", "run_hydra", "run_netexec", "run_crackmapexec",
    "run_owasp_zap", "run_beef", "run_metasploit", "run_frida",
    "cyber_quick_audit",
}

TARGET_KEYS = ("target", "url", "host", "domain", "u")
STATUS_OK_WITHOUT_TARGET = {
    "run_beef", "run_empire", "run_mobsf", "run_bloodhound", "run_wireshark",
    "run_burp_suite", "run_ghidra", "run_metasploit", "run_frida", "run_hashcat",
    "run_mimikatz", "run_searchsploit",
}


def _extract_target(arguments: dict[str, Any] | None) -> str | None:
    if not arguments:
        return None
    for k in TARGET_KEYS:
        v = arguments.get(k)
        if v is not None and str(v).strip():
            return str(v).strip()
    return None


def whitelist_check(tool_name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    """Return {ok:True} or error dict. Non-WHITELIST_TOOLS always ok."""
    if tool_name not in WHITELIST_TOOLS:
        return {"ok": True, "skipped": True}
    target = _extract_target(arguments)
    if not target:
        if tool_name in STATUS_OK_WITHOUT_TARGET:
            return {"ok": True, "skipped": True}
        return {
            "ok": False,
            "error": "target/url required and must be on whitelist",
            "tool": tool_name,
            "hint": "هدف را مشخص کنید و در لیست سفید workspace/pentest_whitelist.json اضافه کنید.",
        }
    try:
        from pentest_tools import check_approval_and_whitelist
        # approval file/UI is handled separately; here only whitelist portion
        from pentest_tools import load_whitelist, _target_matches_whitelist
        wl = load_whitelist()
        if not _target_matches_whitelist(target, wl):
            return {
                "ok": False,
                "error": "target not in whitelist",
                "target": target,
                "whitelist": wl,
                "hint": "با ابزار pentest_whitelist_add هدف مجاز را اضافه کنید، سپس دوباره درخواست دهید.",
            }
        return {"ok": True, "target": target, "whitelist_ok": True}
    except Exception as e:
        return {"ok": False, "error": f"whitelist check failed: {e}"}


def run_tool_gated(
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    approve_fn: Callable[[str, dict], bool] | None = None,
    skip_approval: bool = False,
) -> dict[str, Any]:
    """
    Full gate: exists → approval → whitelist → execute.

    approve_fn(name, args) -> bool  (UI dialog). If needs_approval and no approve_fn and not skip_approval → deny.
    """
    name = (name or "").strip()
    if not name:
        return {"ok": False, "error": "tool name required"}
    if name not in TOOLS:
        return {"ok": False, "error": f"unknown tool: {name}", "hint": "tools_scan / redteam_lab_status"}

    arguments = arguments if isinstance(arguments, dict) else {}

    if needs_approval(name) and not skip_approval:
        allowed = False
        if approve_fn is not None:
            try:
                allowed = bool(approve_fn(name, arguments))
            except Exception as e:
                return {"ok": False, "error": f"approval failed: {e}", "approved": False}
        if not allowed:
            return {
                "ok": False,
                "error": "user denied or approval required",
                "approved": False,
                "tool": name,
            }

    wl = whitelist_check(name, arguments)
    if not wl.get("ok"):
        return wl

    # For tools that also gate internally with check_approval_and_whitelist needing
    # approval token: pre-write one-shot approve when UI already approved
    if name in WHITELIST_TOOLS and needs_approval(name):
        try:
            from config_loader import workspace_dir
            import json
            target = _extract_target(arguments) or "127.0.0.1"
            token = workspace_dir() / "pentest_approve.json"
            token.parent.mkdir(parents=True, exist_ok=True)
            token.write_text(
                json.dumps({"approve": True, "target": target, "persistent": False}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    result = execute_tool(name, arguments)
    if isinstance(result, dict):
        result.setdefault("tool", name)
        result["gated"] = True
    return result


def format_gate_message(result: dict[str, Any]) -> str:
    """Short Persian/English status for chat log."""
    if not isinstance(result, dict):
        return str(result)
    if result.get("ok"):
        return "انجام شد."
    err = str(result.get("error") or "خطا")
    if err == "target not in whitelist":
        return (
            f"هدف در لیست سفید نیست: {result.get('target')}\n"
            f"با دستور «لیست سفید … را اضافه کن» اضافه کنید."
        )
    if "approval" in err.lower() or result.get("approved") is False:
        return "اجرا تأیید نشد."
    if err.startswith("unknown tool"):
        return f"ابزار ناشناخته. {result.get('hint') or ''}"
    return f"خطا: {err}"


def list_callable_tools() -> dict[str, Any]:
    return {
        "ok": True,
        "count": len(TOOLS),
        "names": sorted(TOOLS.keys()),
        "whitelist_tools": sorted(WHITELIST_TOOLS),
    }
