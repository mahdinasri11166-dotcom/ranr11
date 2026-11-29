# -*- coding: utf-8 -*-
"""
Authorized lab wrappers: BeEF, sqlmap (alias), Mimikatz, NetExec, SearchSploit,
DroidHunter, Empire.

Policy (mandatory):
  - whitelist + approval gate (same as pentest_tools)
  - structured JSON for the LLM
  - no silent destructive defaults

Only use on systems you own or have written permission to test.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from config_loader import ROOT, workspace_dir

try:
    from pentest_tools import check_approval_and_whitelist, _run, _out_dir, load_whitelist
except ImportError:
    from tools import check_approval_and_whitelist, _run, _out_dir, load_whitelist  # type: ignore


def _which_or(cands: list[str], names: list[str]) -> str | None:
    for c in cands:
        if c and Path(c).is_file():
            return str(Path(c))
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _tools(*parts: str) -> Path:
    return ROOT / "tools" / Path(*parts)


def _gate(target: str, tool: str) -> dict[str, Any]:
    return check_approval_and_whitelist(target or "127.0.0.1", tool)


def _missing(tool: str, hint: str) -> dict[str, Any]:
    return {"ok": False, "tool": tool, "error": f"{tool} not found", "hint": hint, "status": "missing_binary"}


# -------------------- BeEF --------------------
def run_beef(action: str = "status", host: str = "127.0.0.1", port: int = 3000) -> dict[str, Any]:
    """
    Browser Exploitation Framework (BeEF) lab helper.

    Args:
        action: status | version | launch_hint
        host/port: UI address when running locally

    BeEF is typically started via `beef` / `ruby beef` — this wrapper detects install and reports status.
    """
    gate = _gate(host, "run_beef")
    if not gate.get("ok"):
        return gate
    beef = _which_or(
        [str(_tools("beef", "beef")), str(_tools("BeEF", "beef"))],
        ["beef", "beef-xss"],
    )
    # HTTP probe if expected local UI
    http_ok = False
    try:
        from urllib.request import Request, urlopen
        req = Request(f"http://{host}:{int(port)}/ui/panel", headers={"User-Agent": "Elf-Ranr"})
        with urlopen(req, timeout=3) as resp:
            http_ok = 200 <= int(getattr(resp, "status", 200) or 200) < 500
    except Exception:
        http_ok = False
    return {
        "ok": bool(beef) or http_ok,
        "tool": "beef",
        "path": beef,
        "ui_reachable": http_ok,
        "ui": f"http://{host}:{port}/ui/panel",
        "action": action,
        "hint": "Install BeEF (Ruby). Start with: beef  then open UI panel. Authorized lab only.",
        "download": "https://github.com/beefproject/beef",
    }


# -------------------- sqlmap alias (already in pentest) --------------------
def run_sqlmap_lab(url: str, level: int = 1, risk: int = 1, extra_args: str = "") -> dict[str, Any]:
    """Authorized sqlmap SQLi test (alias to run_sqlmap). Whitelist + approval required."""
    try:
        from pentest_tools import run_sqlmap
        return run_sqlmap(url=url, level=level, risk=risk, extra_args=extra_args)
    except Exception as e:
        return {"ok": False, "tool": "sqlmap", "error": str(e)}


# -------------------- Mimikatz --------------------
def run_mimikatz(action: str = "version", script: str = "") -> dict[str, Any]:
    """
    Mimikatz detection/wrapper for authorized Windows security labs only.

    Args:
        action: version | status | run_script
        script: optional path to a .txt command script (never default to credential dump)

    Many AV products block Mimikatz. Prefer official lab images. Requires admin context on the lab host.
    """
    gate = _gate("127.0.0.1", "run_mimikatz")
    if not gate.get("ok"):
        return gate
    exe = _which_or(
        [
            str(_tools("mimikatz", "mimikatz.exe")),
            str(_tools("mimikatz", "x64", "mimikatz.exe")),
            str(_tools("mimikatz", "Win32", "mimikatz.exe")),
        ],
        ["mimikatz", "mimikatz.exe"],
    )
    if not exe:
        return _missing(
            "mimikatz",
            "Place mimikatz.exe under tools/mimikatz/ (authorized lab only). "
            "https://github.com/gentilkiwi/mimikatz",
        )
    if action in ("version", "status"):
        # mimikatz is interactive; -- / help may not work — just report presence
        return {
            "ok": True,
            "tool": "mimikatz",
            "path": exe,
            "action": action,
            "warning": "Credential tooling — authorized isolated lab only. AV may quarantine.",
            "download": "https://github.com/gentilkiwi/mimikatz",
        }
    if action == "run_script" and script:
        if not Path(script).is_file():
            return {"ok": False, "error": "script file not found"}
        # Non-interactive batch is environment-specific; capture what we can
        run = _run([exe, script], timeout=120)
        return {
            "ok": run.get("ok"),
            "tool": "mimikatz",
            "stdout_tail": (run.get("stdout") or "")[-4000:],
            "stderr_tail": (run.get("stderr") or "")[-1500:],
            "returncode": run.get("returncode"),
            "warning": "Authorized lab only",
        }
    return {"ok": True, "tool": "mimikatz", "path": exe, "hint": "Use action=status or provide a lab script path"}


# -------------------- NetExec / CrackMapExec --------------------
def run_netexec(
    target: str,
    protocol: str = "smb",
    username: str = "",
    password: str = "",
    module: str = "",
    extra_args: str = "",
) -> dict[str, Any]:
    """
    NetExec (nxc) / CrackMapExec-style network auth testing — authorized targets only.

    Args:
        target: host/CIDR on whitelist
        protocol: smb, winrm, ssh, mssql, ...
        username/password: optional auth
        module: optional -M module name
        extra_args: extra CLI flags (dangerous destructive flags stripped)
    """
    gate = _gate(target, "run_netexec")
    if not gate.get("ok"):
        return gate
    exe = _which_or(
        [str(_tools("netexec", "nxc.exe")), str(_tools("netexec", "nxc"))],
        ["nxc", "netexec", "cme", "crackmapexec"],
    )
    if not exe:
        return _missing("netexec", "pip install netexec  OR  https://github.com/Pennyw0rth/NetExec")
    protocol = (protocol or "smb").strip().lower()
    cmd = [exe, protocol, target]
    if username:
        cmd += ["-u", username]
    if password:
        cmd += ["-p", password]
    if module:
        cmd += ["-M", module]
    blocked = {"--local-auth-wipe", "--remove", "format"}
    for a in (extra_args or "").split():
        if a.lower() in blocked:
            continue
        cmd.append(a)
    run = _run(cmd, timeout=600)
    out = run.get("stdout") or ""
    # light parse of hosts/success lines
    hits = [ln.strip() for ln in out.splitlines() if re.search(r"\[\+\]|Pwn3d|SUCCESS", ln, re.I)][:40]
    return {
        "ok": run.get("ok") or bool(hits),
        "tool": "netexec",
        "target": target,
        "protocol": protocol,
        "hits": hits,
        "stdout_tail": out[-5000:],
        "stderr_tail": (run.get("stderr") or "")[-1500:],
        "returncode": run.get("returncode"),
        "download": "https://github.com/Pennyw0rth/NetExec",
    }


def run_crackmapexec(target: str, protocol: str = "smb", username: str = "", password: str = "") -> dict[str, Any]:
    """Alias for NetExec (CrackMapExec successor)."""
    return run_netexec(target=target, protocol=protocol, username=username, password=password)


# -------------------- SearchSploit --------------------
def run_searchsploit(query: str, json_out: bool = True) -> dict[str, Any]:
    """
    SearchSploit — local Exploit-DB search (no remote exploit execution).

    Args:
        query: search terms (CVE, product, keyword)
        json_out: request JSON when supported
    """
    # searchsploit is read-only search — still gate on localhost for policy consistency
    gate = _gate("127.0.0.1", "run_searchsploit")
    if not gate.get("ok"):
        return gate
    query = (query or "").strip()
    if not query:
        return {"ok": False, "error": "query required"}
    exe = _which_or(
        [str(_tools("exploitdb", "searchsploit")), str(_tools("searchsploit", "searchsploit"))],
        ["searchsploit"],
    )
    if not exe:
        return _missing(
            "searchsploit",
            "Install exploitdb/searchsploit (Kali package or https://gitlab.com/exploit-database/exploitdb)",
        )
    cmd = [exe, query]
    if json_out:
        cmd.append("-j")
    run = _run(cmd, timeout=120)
    out = run.get("stdout") or ""
    results = []
    if json_out and out.strip().startswith("{"):
        try:
            data = json.loads(out)
            # searchsploit json structure varies
            for key in ("RESULTS_EXPLOIT", "RESULTS_SHELLCODE", "results_exploit", "results"):
                arr = data.get(key) if isinstance(data, dict) else None
                if isinstance(arr, list):
                    for row in arr[:50]:
                        if isinstance(row, dict):
                            results.append({
                                "title": row.get("Title") or row.get("title"),
                                "edb_id": row.get("EDB-ID") or row.get("id"),
                                "path": row.get("Path") or row.get("path"),
                                "type": row.get("Type") or row.get("type"),
                                "platform": row.get("Platform") or row.get("platform"),
                            })
                    break
        except Exception:
            results = [{"raw_line": ln} for ln in out.splitlines()[:40]]
    else:
        for ln in out.splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("-") and "Exploit Title" not in ln:
                results.append({"line": ln})
            if len(results) >= 40:
                break
    return {
        "ok": True,
        "tool": "searchsploit",
        "query": query,
        "count": len(results),
        "results": results[:40],
        "returncode": run.get("returncode"),
        "download": "https://gitlab.com/exploit-database/exploitdb",
    }


# -------------------- DroidHunter / roidHunter --------------------
def run_droidhunter(apk_path: str = "", action: str = "status") -> dict[str, Any]:
    """
    DroidHunter / Android APK static helper (name variants: droidhunter, roidHunter).

    Args:
        apk_path: path to .apk under workspace when scanning
        action: status | analyze

    If classic DroidHunter binary is absent, falls back to reporting MobSF path or aapt presence.
    """
    gate = _gate("127.0.0.1", "run_droidhunter")
    if not gate.get("ok"):
        return gate
    exe = _which_or(
        [
            str(_tools("droidhunter", "droidhunter.exe")),
            str(_tools("DroidHunter", "DroidHunter.exe")),
            str(_tools("roidhunter", "roidhunter.exe")),
        ],
        ["droidhunter", "DroidHunter", "roidhunter"],
    )
    aapt = _which_or([], ["aapt", "aapt2"])
    if action == "status" or not apk_path:
        return {
            "ok": bool(exe or aapt),
            "tool": "droidhunter",
            "path": exe,
            "aapt": aapt,
            "hint": "Place DroidHunter under tools/droidhunter/ or use MobSF for APK analysis",
            "related": "run_mobsf",
        }
    if not Path(apk_path).is_file():
        return {"ok": False, "error": "apk_path not found"}
    if exe:
        run = _run([exe, apk_path], timeout=600)
        return {
            "ok": run.get("ok"),
            "tool": "droidhunter",
            "apk": apk_path,
            "stdout_tail": (run.get("stdout") or "")[-5000:],
            "returncode": run.get("returncode"),
        }
    if aapt:
        run = _run([aapt, "dump", "badging", apk_path], timeout=120)
        return {
            "ok": run.get("ok"),
            "tool": "droidhunter_fallback_aapt",
            "apk": apk_path,
            "badging_tail": (run.get("stdout") or "")[-4000:],
        }
    return _missing("droidhunter", "Install DroidHunter or use MobSF / Android SDK aapt")


# -------------------- Empire --------------------
def run_empire(action: str = "status", host: str = "127.0.0.1", port: int = 1337) -> dict[str, Any]:
    """
    PowerShell Empire / BC-Security Empire lab helper (detect / status).

    Args:
        action: status | version
        host/port: API/listener defaults when applicable

    Full Empire is a multi-component C2 stack — this does not auto-start agents.
    """
    gate = _gate(host, "run_empire")
    if not gate.get("ok"):
        return gate
    empire = _which_or(
        [
            str(_tools("empire", "empire")),
            str(_tools("Empire", "empire")),
            str(_tools("empire", "ps-empire")),
        ],
        ["empire", "ps-empire", "powershell-empire"],
    )
    # Starkiller / API probe optional
    api = False
    try:
        from urllib.request import Request, urlopen
        req = Request(f"http://{host}:{int(port)}/api/version", headers={"User-Agent": "Elf-Ranr"})
        with urlopen(req, timeout=3) as resp:
            api = True
    except Exception:
        api = False
    return {
        "ok": bool(empire) or api,
        "tool": "empire",
        "path": empire,
        "api_reachable": api,
        "action": action,
        "hint": "Install BC-Security Empire in a lab VM. Do not use against unauthorized hosts.",
        "download": "https://github.com/BC-SECURITY/Empire",
    }


def redteam_lab_status() -> dict[str, Any]:
    """Availability matrix for BeEF, Mimikatz, NetExec, SearchSploit, DroidHunter, Empire."""
    def row(names: list[str], tool_paths: list[str], download: str) -> dict[str, Any]:
        path = _which_or(tool_paths, names)
        return {"available": bool(path), "path": path, "download": download}

    return {
        "ok": True,
        "whitelist": load_whitelist(),
        "tools": {
            "beef": {**row(["beef", "beef-xss"], [str(_tools("beef", "beef"))], "https://github.com/beefproject/beef"), **{"ui": run_beef(action="status").get("ui_reachable")}},
            "mimikatz": row(["mimikatz.exe", "mimikatz"], [str(_tools("mimikatz", "mimikatz.exe")), str(_tools("mimikatz", "x64", "mimikatz.exe"))], "https://github.com/gentilkiwi/mimikatz"),
            "netexec": row(["nxc", "netexec", "cme", "crackmapexec"], [str(_tools("netexec", "nxc.exe"))], "https://github.com/Pennyw0rth/NetExec"),
            "searchsploit": row(["searchsploit"], [str(_tools("exploitdb", "searchsploit"))], "https://gitlab.com/exploit-database/exploitdb"),
            "droidhunter": row(["droidhunter", "roidhunter"], [str(_tools("droidhunter", "droidhunter.exe"))], "tools/droidhunter or MobSF"),
            "empire": row(["empire", "ps-empire"], [str(_tools("empire", "empire"))], "https://github.com/BC-SECURITY/Empire"),
            "sqlmap": row(["sqlmap"], [str(_tools("sqlmap", "sqlmap.py"))], "https://github.com/sqlmapproject/sqlmap"),
        },
        "policy": "whitelist+approval — authorized lab only",
    }


REDTEAM_TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "run_beef": run_beef,
    "run_sqlmap_lab": run_sqlmap_lab,
    "run_mimikatz": run_mimikatz,
    "run_netexec": run_netexec,
    "run_crackmapexec": run_crackmapexec,
    "run_searchsploit": run_searchsploit,
    "run_droidhunter": run_droidhunter,
    "run_roidhunter": run_droidhunter,  # alias for user spelling
    "run_empire": run_empire,
    "redteam_lab_status": redteam_lab_status,
}
