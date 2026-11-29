# -*- coding: utf-8 -*-
"""
Legal penetration-testing tool wrappers for Elf Ranr.

Policy:
  - Only run against targets on the local WHITELIST
  - Require explicit approval (approval gate) before each scan
  - Structured JSON output for LLM analysis (not raw walls of text)
  - Tools must already be installed on the host (or under tools/)

Do NOT use these against systems you do not own or lack written authorization to test.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from config_loader import ROOT, workspace_dir

# ---------------------------------------------------------------------------
# Whitelist — only these hosts/CIDRs/domains may be scanned
# Edit workspace/pentest_whitelist.json or profiles/pentest_whitelist.json
# ---------------------------------------------------------------------------
DEFAULT_WHITELIST: list[str] = [
    "127.0.0.1",
    "localhost",
    "::1",
]

_APPROVAL_CALLBACK: Callable[[str, str], bool] | None = None


def set_approval_callback(cb: Callable[[str, str], bool] | None) -> None:
    """Register UI callback(tool_name, target) -> bool."""
    global _APPROVAL_CALLBACK
    _APPROVAL_CALLBACK = cb


def _whitelist_paths() -> list[Path]:
    return [
        workspace_dir() / "pentest_whitelist.json",
        ROOT / "profiles" / "pentest_whitelist.json",
        ROOT / "workspace" / "pentest_whitelist.json",
    ]


def load_whitelist() -> list[str]:
    items = list(DEFAULT_WHITELIST)
    for p in _whitelist_paths():
        try:
            if p.is_file():
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    items.extend(str(x).strip() for x in data if str(x).strip())
                elif isinstance(data, dict) and isinstance(data.get("targets"), list):
                    items.extend(str(x).strip() for x in data["targets"] if str(x).strip())
        except Exception:
            continue
    # unique preserve order
    seen = set()
    out = []
    for x in items:
        k = x.lower()
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def save_whitelist(targets: list[str]) -> dict[str, Any]:
    path = workspace_dir() / "pentest_whitelist.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = []
    seen = set()
    for t in targets:
        t = str(t).strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            clean.append(t)
    path.write_text(json.dumps({"targets": clean, "updated": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "path": str(path), "count": len(clean)}


def _target_matches_whitelist(target: str, whitelist: list[str]) -> bool:
    t = (target or "").strip().lower()
    if not t:
        return False
    # strip URL scheme/path
    t_host = t
    t_host = re.sub(r"^https?://", "", t_host)
    t_host = t_host.split("/")[0].split(":")[0]
    for w in whitelist:
        w = w.strip().lower()
        if not w:
            continue
        if t == w or t_host == w:
            return True
        if w.startswith("*.") and (t_host.endswith(w[1:]) or t_host == w[2:]):
            return True
        # simple CIDR-ish prefix match for /24 style entries like 192.168.1.
        if w.endswith(".") and t_host.startswith(w):
            return True
        if "/" in w and t_host.startswith(w.split("/")[0].rsplit(".", 1)[0]):
            # weak prefix allow for documented lab nets only
            base = w.split("/")[0]
            if t_host == base or t_host.startswith(base.rsplit(".", 1)[0] + "."):
                return True
    return False


def check_approval_and_whitelist(target: str, tool_name: str = "pentest") -> dict[str, Any]:
    """
    Enforce whitelist + approval gate before any scan tool runs.

    Returns {"ok": True} when allowed, or {"ok": False, "error": ...}.
    """
    target = (target or "").strip()
    if not target:
        return {"ok": False, "error": "target is empty"}
    wl = load_whitelist()
    if not _target_matches_whitelist(target, wl):
        return {
            "ok": False,
            "error": "target not in whitelist",
            "target": target,
            "whitelist": wl,
            "hint": "Add the target to workspace/pentest_whitelist.json (authorized hosts only).",
        }
    # approval gate
    approved = False
    if _APPROVAL_CALLBACK is not None:
        try:
            approved = bool(_APPROVAL_CALLBACK(tool_name, target))
        except Exception as e:
            return {"ok": False, "error": f"approval callback failed: {e}"}
    else:
        # file-based one-shot approval token (CLI / agent)
        token_path = workspace_dir() / "pentest_approve.json"
        try:
            if token_path.is_file():
                tok = json.loads(token_path.read_text(encoding="utf-8"))
                if tok.get("approve") is True and str(tok.get("target", "")).strip().lower() in (
                    target.lower(),
                    re.sub(r"^https?://", "", target.lower()).split("/")[0],
                    "*",
                ):
                    approved = True
                    # consume one-shot unless persistent
                    if not tok.get("persistent"):
                        try:
                            token_path.unlink()
                        except Exception:
                            pass
        except Exception:
            approved = False
    if not approved:
        return {
            "ok": False,
            "error": "approval required",
            "target": target,
            "tool": tool_name,
            "hint": (
                "Confirm in UI, or write workspace/pentest_approve.json "
                '{\"approve\": true, \"target\": \"127.0.0.1\"} for one run.'
            ),
        }
    return {"ok": True, "target": target, "tool": tool_name, "whitelist_ok": True, "approved": True}


def _which_or(path_candidates: list[str], names: list[str]) -> str | None:
    for c in path_candidates:
        if c and Path(c).is_file():
            return str(Path(c))
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _run(cmd: list[str], timeout: int = 300, cwd: str | None = None) -> dict[str, Any]:
    t0 = time.time()
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(30, int(timeout)),
            cwd=cwd or str(workspace_dir()),
            encoding="utf-8",
            errors="replace",
        )
        return {
            "ok": r.returncode == 0,
            "returncode": r.returncode,
            "stdout": (r.stdout or "")[-200_000:],
            "stderr": (r.stderr or "")[-50_000:],
            "seconds": round(time.time() - t0, 2),
            "cmd": cmd,
        }
    except subprocess.TimeoutExpired as e:
        return {
            "ok": False,
            "error": "timeout",
            "timeout": timeout,
            "stdout": (e.stdout or "")[-50_000:] if isinstance(e.stdout, str) else "",
            "stderr": (e.stderr or "")[-20_000:] if isinstance(e.stderr, str) else "",
            "cmd": cmd,
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "cmd": cmd}


def _out_dir(name: str) -> Path:
    d = workspace_dir() / "pentest_results" / name
    d.mkdir(parents=True, exist_ok=True)
    return d


# ========================= Nmap =========================

def _find_nmap() -> str | None:
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    return _which_or(
        [
            os.environ.get("NMAP_EXE", ""),
            str(ROOT / "tools" / "nmap" / "nmap.exe"),
            str(Path(pf) / "Nmap" / "nmap.exe"),
            str(Path(pf86) / "Nmap" / "nmap.exe"),
            r"C:\Program Files\Nmap\nmap.exe",
            r"C:\Program Files (x86)\Nmap\nmap.exe",
        ],
        ["nmap", "nmap.exe"],
    )


def _parse_nmap_xml(xml_text: str) -> dict[str, Any]:
    hosts = []
    try:
        root = ET.fromstring(xml_text)
    except Exception as e:
        return {"parse_error": str(e), "hosts": []}
    for host in root.findall("host"):
        status = host.find("status")
        addr_el = host.find("address")
        addr = addr_el.get("addr") if addr_el is not None else None
        hostnames = [hn.get("name") for hn in host.findall("hostnames/hostname") if hn.get("name")]
        ports = []
        for port in host.findall("ports/port"):
            state_el = port.find("state")
            svc_el = port.find("service")
            ports.append({
                "port": int(port.get("portid") or 0),
                "protocol": port.get("protocol"),
                "state": state_el.get("state") if state_el is not None else None,
                "service": svc_el.get("name") if svc_el is not None else None,
                "product": svc_el.get("product") if svc_el is not None else None,
                "version": svc_el.get("version") if svc_el is not None else None,
            })
        hosts.append({
            "address": addr,
            "status": status.get("state") if status is not None else None,
            "hostnames": hostnames,
            "open_ports": [p for p in ports if p.get("state") == "open"],
            "ports": ports,
        })
    return {
        "hosts": hosts,
        "summary": {
            "host_count": len(hosts),
            "open_port_count": sum(len(h.get("open_ports") or []) for h in hosts),
        },
    }


def run_nmap(target: str, ports: str = "1-1024", arguments: str = "-sV -T4") -> dict[str, Any]:
    """
    Run Nmap port/service scan against an authorized target.

    Args:
        target: Hostname or IP (must be on whitelist).
        ports: Port list/range, e.g. "22,80,443" or "1-1024".
        arguments: Extra safe Nmap flags (default -sV -T4). Dangerous scan types may be stripped.

    Returns:
        Structured dict with open ports/services parsed from Nmap XML (-oX).
    """
    gate = check_approval_and_whitelist(target, "run_nmap")
    if not gate.get("ok"):
        return gate
    exe = _find_nmap()
    if not exe:
        return {
            "ok": False,
            "error": "nmap not found",
            "hint": "Install Nmap or set NMAP_EXE / place tools/nmap/nmap.exe",
        }
    # strip obviously dangerous / noisy flags from free-form args
    args_extra = [a for a in (arguments or "").split() if a and a not in ("-sS", "--script=exploit")]
    out_dir = _out_dir("nmap")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    xml_path = out_dir / f"nmap_{stamp}.xml"
    cmd = [exe, "-p", str(ports or "1-1024"), *args_extra, "-oX", str(xml_path), target]
    run = _run(cmd, timeout=600)
    parsed: dict[str, Any] = {}
    if xml_path.is_file():
        parsed = _parse_nmap_xml(xml_path.read_text(encoding="utf-8", errors="replace"))
    return {
        "ok": run.get("ok") or bool(parsed.get("hosts")),
        "tool": "nmap",
        "target": target,
        "ports_arg": ports,
        "xml_path": str(xml_path) if xml_path.is_file() else None,
        "result": parsed,
        "stderr_tail": (run.get("stderr") or "")[-2000:],
        "seconds": run.get("seconds"),
        "returncode": run.get("returncode"),
    }


# ========================= sqlmap =========================

def _find_sqlmap() -> list[str] | None:
    """Return argv prefix to invoke sqlmap."""
    # python -m sqlmap / sqlmap.py / sqlmap.exe
    for cand in (
        ROOT / "tools" / "sqlmap" / "sqlmap.py",
        Path(os.environ.get("SQLMAP_PATH", "")),
    ):
        if cand and Path(cand).is_file():
            return [os.environ.get("PYTHON", shutil.which("python") or "python"), str(cand)]
    if shutil.which("sqlmap"):
        return [shutil.which("sqlmap")]  # type: ignore
    # try import module path
    try:
        import sqlmap  # type: ignore
        return [shutil.which("python") or "python", "-m", "sqlmap"]
    except Exception:
        pass
    py = shutil.which("python") or shutil.which("python3")
    if py:
        # may still fail if not installed
        return [py, "-m", "sqlmap"]
    return None


def run_sqlmap(url: str, level: int = 1, risk: int = 1, extra_args: str = "") -> dict[str, Any]:
    """
    Run sqlmap SQL injection test against an authorized URL only.

    Args:
        url: Target URL including parameter (must be whitelist host).
        level: sqlmap level 1-3 (capped at 3).
        risk: sqlmap risk 1-2 (capped at 2 for safety default).
        extra_args: Additional sqlmap CLI args (batch mode always on).

    Returns:
        Structured summary (findings paths, key stdout lines) — not full dump.
    """
    gate = check_approval_and_whitelist(url, "run_sqlmap")
    if not gate.get("ok"):
        return gate
    inv = _find_sqlmap()
    if not inv:
        return {"ok": False, "error": "sqlmap not found", "hint": "pip install sqlmap or clone sqlmap into tools/sqlmap"}
    level = max(1, min(int(level or 1), 3))
    risk = max(1, min(int(risk or 1), 2))
    out_dir = _out_dir("sqlmap")
    cmd = [
        *inv,
        "-u", url,
        "--batch",
        "--level", str(level),
        "--risk", str(risk),
        "--output-dir", str(out_dir),
        "--answers", "follow=N",
    ]
    # never pass --os-shell / --sql-shell by default from free text
    for a in (extra_args or "").split():
        if a.lower() in ("--os-shell", "--os-cmd", "--sql-shell", "--priv-esc"):
            continue
        cmd.append(a)
    run = _run(cmd, timeout=900)
    # parse lightweight signals from stdout
    out = run.get("stdout") or ""
    findings = {
        "injectable": bool(re.search(r"is vulnerable|injectable", out, re.I)),
        "dbms": None,
        "parameter": None,
        "titles": re.findall(r"\[.*?\]\s+(.+)", out)[:30],
    }
    m = re.search(r"back-end DBMS:\s*(.+)", out, re.I)
    if m:
        findings["dbms"] = m.group(1).strip()[:120]
    m = re.search(r"Parameter:\s*(\S+)", out, re.I)
    if m:
        findings["parameter"] = m.group(1).strip()
    return {
        "ok": run.get("ok") or findings["injectable"],
        "tool": "sqlmap",
        "url": url,
        "level": level,
        "risk": risk,
        "findings": findings,
        "output_dir": str(out_dir),
        "stdout_tail": out[-4000:],
        "stderr_tail": (run.get("stderr") or "")[-1500:],
        "seconds": run.get("seconds"),
        "returncode": run.get("returncode"),
        "error": run.get("error"),
    }


# ========================= Nuclei =========================

def _find_nuclei() -> str | None:
    return _which_or(
        [
            os.environ.get("NUCLEI_EXE", ""),
            str(ROOT / "tools" / "nuclei" / "nuclei.exe"),
            str(ROOT / "tools" / "nuclei" / "nuclei"),
        ],
        ["nuclei", "nuclei.exe"],
    )


def run_nuclei(target: str, templates: str = "", severity: str = "info,low,medium") -> dict[str, Any]:
    """
    Run Nuclei template-based scanner against an authorized target.

    Args:
        target: URL or host on the whitelist.
        templates: Optional template path/tag (empty = default installed templates).
        severity: Comma list e.g. info,low,medium,high,critical.

    Returns:
        List of parsed JSON finding objects (capped).
    """
    gate = check_approval_and_whitelist(target, "run_nuclei")
    if not gate.get("ok"):
        return gate
    exe = _find_nuclei()
    if not exe:
        return {
            "ok": False,
            "error": "nuclei not found",
            "hint": "Install nuclei (ProjectDiscovery) or place tools/nuclei/nuclei.exe",
        }
    out_dir = _out_dir("nuclei")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    jsonl_path = out_dir / f"nuclei_{stamp}.jsonl"
    cmd = [exe, "-u", target, "-json", "-o", str(jsonl_path), "-severity", severity or "info,low,medium"]
    if templates:
        cmd += ["-t", templates]
    # non-interactive
    cmd += ["-silent"]
    run = _run(cmd, timeout=900)
    findings = []
    if jsonl_path.is_file():
        for line in jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                findings.append({
                    "template": obj.get("template-id") or obj.get("templateID") or obj.get("template"),
                    "name": obj.get("info", {}).get("name") if isinstance(obj.get("info"), dict) else obj.get("name"),
                    "severity": (obj.get("info") or {}).get("severity") if isinstance(obj.get("info"), dict) else obj.get("severity"),
                    "host": obj.get("host") or obj.get("matched-at"),
                    "matched": obj.get("matched-at") or obj.get("matcher-name"),
                })
            except Exception:
                continue
            if len(findings) >= 200:
                break
    return {
        "ok": run.get("ok") or bool(findings),
        "tool": "nuclei",
        "target": target,
        "findings_count": len(findings),
        "findings": findings[:100],
        "jsonl_path": str(jsonl_path) if jsonl_path.is_file() else None,
        "stderr_tail": (run.get("stderr") or "")[-2000:],
        "seconds": run.get("seconds"),
        "returncode": run.get("returncode"),
        "error": run.get("error"),
    }


# ========================= Nikto =========================

def _find_nikto() -> list[str] | None:
    nikto_pl = None
    for c in (
        os.environ.get("NIKTO_PATH", ""),
        str(ROOT / "tools" / "nikto" / "program" / "nikto.pl"),
        str(ROOT / "tools" / "nikto" / "nikto.pl"),
    ):
        if c and Path(c).is_file():
            nikto_pl = c
            break
    if shutil.which("nikto"):
        return [shutil.which("nikto")]  # type: ignore
    if nikto_pl:
        perl = shutil.which("perl") or shutil.which("perl.exe")
        if not perl:
            return None
        return [perl, nikto_pl]
    return None


def _parse_nikto_text(text: str) -> dict[str, Any]:
    findings = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("+"):
            continue
        findings.append(line.lstrip("+ ").strip())
    return {
        "finding_count": len(findings),
        "findings": findings[:150],
        "server_lines": [ln for ln in text.splitlines() if "Server:" in ln or "Target IP" in ln][:20],
    }


def run_nikto(target: str, port: int = 80, ssl: bool = False) -> dict[str, Any]:
    """
    Run Nikto web server scanner against an authorized host.

    Args:
        target: Hostname/IP/URL on whitelist.
        port: TCP port (default 80).
        ssl: Use HTTPS/SSL when True.

    Returns:
        Structured findings list parsed from Nikto text output.
    Note:
        On Windows, Nikto typically needs Perl installed.
    """
    gate = check_approval_and_whitelist(target, "run_nikto")
    if not gate.get("ok"):
        return gate
    inv = _find_nikto()
    if not inv:
        return {
            "ok": False,
            "error": "nikto not found (or perl missing on Windows)",
            "hint": "Install Nikto + Perl, or place tools/nikto and ensure perl is on PATH",
        }
    host = re.sub(r"^https?://", "", target).split("/")[0]
    cmd = [*inv, "-h", host, "-p", str(int(port or 80)), "-Format", "txt"]
    if ssl or target.lower().startswith("https://"):
        cmd.append("-ssl")
    run = _run(cmd, timeout=900)
    parsed = _parse_nikto_text(run.get("stdout") or "")
    return {
        "ok": run.get("ok") or bool(parsed.get("findings")),
        "tool": "nikto",
        "target": host,
        "port": int(port or 80),
        "ssl": bool(ssl),
        "result": parsed,
        "stderr_tail": (run.get("stderr") or "")[-1500:],
        "seconds": run.get("seconds"),
        "returncode": run.get("returncode"),
        "error": run.get("error"),
    }


# ========================= helpers for agent/UI =========================

def pentest_list_tools() -> dict[str, Any]:
    """Report which external binaries are available on this host."""
    return {
        "ok": True,
        "nmap": _find_nmap(),
        "sqlmap": _find_sqlmap(),
        "nuclei": _find_nuclei(),
        "nikto": _find_nikto(),
        "whitelist": load_whitelist(),
    }


def pentest_whitelist_add(target: str) -> dict[str, Any]:
    """Add a host to the local authorized whitelist (does not run a scan)."""
    t = (target or "").strip()
    if not t:
        return {"ok": False, "error": "target empty"}
    wl = load_whitelist()
    if t.lower() not in [x.lower() for x in wl]:
        wl.append(t)
    return save_whitelist(wl)


# OpenAI-style function schemas for the LLM
TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "run_nmap",
            "description": "Authorized Nmap port/service scan. Target must be on whitelist; requires approval. Returns parsed open ports JSON.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "IP or hostname on whitelist"},
                    "ports": {"type": "string", "description": "Port list/range, default 1-1024"},
                    "arguments": {"type": "string", "description": "Extra nmap flags, default -sV -T4"},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_sqlmap",
            "description": "Authorized sqlmap SQLi test on a whitelisted URL only. Requires approval. Returns structured findings summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full URL with parameter"},
                    "level": {"type": "integer", "description": "1-3"},
                    "risk": {"type": "integer", "description": "1-2"},
                    "extra_args": {"type": "string"},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_nuclei",
            "description": "Authorized Nuclei template scan. Whitelist + approval required. Returns JSON findings list.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string"},
                    "templates": {"type": "string"},
                    "severity": {"type": "string", "description": "e.g. info,low,medium"},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_nikto",
            "description": "Authorized Nikto web server scan. Whitelist + approval required. Parses text findings to JSON.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string"},
                    "port": {"type": "integer"},
                    "ssl": {"type": "boolean"},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pentest_list_tools",
            "description": "List availability of nmap/sqlmap/nuclei/nikto and current whitelist.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pentest_whitelist_add",
            "description": "Add an authorized target to the local whitelist (no scan).",
            "parameters": {
                "type": "object",
                "properties": {"target": {"type": "string"}},
                "required": ["target"],
            },
        },
    },
]


PENTEST_TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "run_nmap": run_nmap,
    "run_sqlmap": run_sqlmap,
    "run_nuclei": run_nuclei,
    "run_nikto": run_nikto,
    "pentest_list_tools": pentest_list_tools,
    "pentest_whitelist_add": pentest_whitelist_add,
    "check_approval_and_whitelist": check_approval_and_whitelist,
}

# alias file name expectation
TOOLS = PENTEST_TOOLS


# Re-export extended suite
try:
    from security_suite_tools import SUITE_TOOLS, SUITE_SCHEMA, security_suite_status
    TOOLS = {**TOOLS, **SUITE_TOOLS}
    TOOLS_SCHEMA = list(TOOLS_SCHEMA) + list(SUITE_SCHEMA)
except Exception:
    pass
