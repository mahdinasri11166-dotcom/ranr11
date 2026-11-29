# -*- coding: utf-8 -*-
"""
Extended authorized security-tool wrappers for Elf Ranr.

Same policy as pentest_tools:
  - whitelist + approval gate
  - structured JSON for the LLM
  - host binaries under PATH or tools/<name>/

Many of these are heavy GUI/frameworks (MobSF, Ghidra, Burp, BloodHound, Wireshark).
Wrappers detect install, optionally launch, or run CLI modes when available.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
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


def _tools_root(*parts: str) -> Path:
    return ROOT / "tools" / Path(*parts)


def _gate(target: str, tool: str) -> dict[str, Any]:
    return check_approval_and_whitelist(target or "127.0.0.1", tool)


def _not_found(tool: str, hint: str) -> dict[str, Any]:
    return {"ok": False, "tool": tool, "error": f"{tool} not found", "hint": hint, "status": "missing_binary"}


def _launch_gui(exe: str, args: list[str] | None = None) -> dict[str, Any]:
    try:
        subprocess.Popen([exe, *(args or [])], cwd=str(Path(exe).parent))
        return {"ok": True, "launched": True, "exe": exe, "args": args or []}
    except Exception as e:
        return {"ok": False, "error": str(e), "exe": exe}


# -------------------- MobSF --------------------
def run_mobsf(action: str = "status", file_path: str = "", server: str = "http://127.0.0.1:8000") -> dict[str, Any]:
    """
    Mobile Security Framework (MobSF) helper.

    Args:
        action: status | launch | api_status
        file_path: reserved for future upload API (requires running MobSF)
        server: MobSF base URL

    MobSF is typically Docker/web UI — this wrapper checks/launches and returns structured status.
    """
    gate = _gate("127.0.0.1", "run_mobsf")
    if not gate.get("ok"):
        return gate
    # docker-based common
    docker = shutil.which("docker")
    if action == "launch" and docker:
        run = _run([docker, "ps", "--format", "{{.Names}}"], timeout=60)
        return {"ok": True, "tool": "mobsf", "action": "launch", "hint": "Use official MobSF docker image; UI usually :8000", "docker": bool(docker), "note": "Full scan API needs running MobSF instance"}
    # HTTP status
    try:
        import urllib.request
        req = urllib.request.Request(server.rstrip("/") + "/", headers={"User-Agent": "Elf-Ranr"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return {"ok": True, "tool": "mobsf", "server": server, "http_status": getattr(resp, "status", 200), "action": action}
    except Exception as e:
        return {"ok": False, "tool": "mobsf", "server": server, "error": str(e), "hint": "Start MobSF (docker/web) first", "status": "unreachable"}


# -------------------- Frida --------------------
def run_frida(action: str = "version", target: str = "", script: str = "") -> dict[str, Any]:
    """
    Frida dynamic instrumentation CLI wrapper (authorized lab devices only).

    Args:
        action: version | processes | available
        target: device/app identifier when applicable
        script: path to JS script (not auto-executed without approval target)
    """
    gate = _gate(target or "127.0.0.1", "run_frida")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("frida", "frida.exe"))], ["frida", "frida.exe"])
    frida_ps = _which_or([], ["frida-ps", "frida-ps.exe"])
    if action == "version":
        if not exe and not frida_ps:
            return _not_found("frida", "pip install frida-tools")
        cmd = [exe or frida_ps, "--version"]
        run = _run(cmd, timeout=30)
        return {"ok": run.get("ok"), "tool": "frida", "version": (run.get("stdout") or "").strip(), "stderr": run.get("stderr")}
    if action == "processes" and frida_ps:
        run = _run([frida_ps, "-U"] if target == "usb" else [frida_ps], timeout=60)
        lines = [ln.strip() for ln in (run.get("stdout") or "").splitlines() if ln.strip()][:80]
        return {"ok": True, "tool": "frida", "processes": lines}
    return {"ok": False, "tool": "frida", "error": "unsupported action or binary missing", "hint": "pip install frida-tools"}


# -------------------- BloodHound --------------------
def run_bloodhound(action: str = "status") -> dict[str, Any]:
    """
    BloodHound AD path analysis — usually GUI + collectors (SharpHound).

    Args:
        action: status | launch
    """
    gate = _gate("127.0.0.1", "run_bloodhound")
    if not gate.get("ok"):
        return gate
    exe = _which_or(
        [str(_tools_root("BloodHound", "BloodHound.exe")), str(_tools_root("bloodhound", "BloodHound.exe"))],
        ["BloodHound", "BloodHound.exe"],
    )
    if action == "launch" and exe:
        return {**_launch_gui(exe), "tool": "bloodhound"}
    return {
        "ok": bool(exe),
        "tool": "bloodhound",
        "exe": exe,
        "status": "found" if exe else "missing_binary",
        "hint": "Install BloodHound CE/Legacy GUI; collectors (SharpHound) are separate",
        "mode": "gui_framework",
    }


# -------------------- Wireshark --------------------
def run_wireshark(action: str = "status", pcap: str = "", display_filter: str = "") -> dict[str, Any]:
    """
    Wireshark / tshark wrapper. Prefer tshark for structured JSON.

    Args:
        action: status | launch | tshark_info
        pcap: path to pcap for tshark
        display_filter: optional filter
    """
    gate = _gate("127.0.0.1", "run_wireshark")
    if not gate.get("ok"):
        return gate
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    wireshark = _which_or(
        [str(Path(pf) / "Wireshark" / "Wireshark.exe"), str(_tools_root("wireshark", "Wireshark.exe"))],
        ["wireshark", "Wireshark.exe"],
    )
    tshark = _which_or(
        [str(Path(pf) / "Wireshark" / "tshark.exe"), str(_tools_root("wireshark", "tshark.exe"))],
        ["tshark", "tshark.exe"],
    )
    if action == "launch" and wireshark:
        return {**_launch_gui(wireshark, [pcap] if pcap else None), "tool": "wireshark"}
    if action == "tshark_info" and tshark and pcap:
        cmd = [tshark, "-r", pcap, "-q", "-z", "io,stat,0"]
        if display_filter:
            cmd += ["-Y", display_filter]
        run = _run(cmd, timeout=120)
        return {"ok": run.get("ok"), "tool": "tshark", "summary": (run.get("stdout") or "")[-5000:], "pcap": pcap}
    return {
        "ok": bool(wireshark or tshark),
        "tool": "wireshark",
        "wireshark": wireshark,
        "tshark": tshark,
        "status": "found" if (wireshark or tshark) else "missing_binary",
        "hint": "Install Wireshark (includes tshark)",
    }


# -------------------- Hydra --------------------
def run_hydra(target: str, service: str = "ssh", user: str = "", userlist: str = "", passlist: str = "", tasks: int = 4) -> dict[str, Any]:
    """
    THC Hydra online credential tester — ONLY on whitelisted lab targets you own.

    Args:
        target: host on whitelist
        service: protocol module (ssh, ftp, http-get, ...)
        user / userlist / passlist: credentials sources (paths under workspace preferred)
        tasks: parallel tasks (capped)
    """
    gate = _gate(target, "run_hydra")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("hydra", "hydra.exe"))], ["hydra", "hydra.exe"])
    if not exe:
        return _not_found("hydra", "Install hydra or place tools/hydra/hydra.exe")
    tasks = max(1, min(int(tasks or 4), 16))
    cmd = [exe, "-t", str(tasks), "-f"]
    if user:
        cmd += ["-l", user]
    elif userlist:
        cmd += ["-L", userlist]
    else:
        return {"ok": False, "error": "user or userlist required"}
    if passlist:
        cmd += ["-P", passlist]
    else:
        return {"ok": False, "error": "passlist required"}
    cmd += [target, service]
    run = _run(cmd, timeout=600)
    out = run.get("stdout") or ""
    found = re.findall(r"login:\s*(\S+)\s+password:\s*(\S+)", out, re.I)
    return {
        "ok": run.get("ok") or bool(found),
        "tool": "hydra",
        "target": target,
        "service": service,
        "credentials_found": [{"user": a, "password": b} for a, b in found[:20]],
        "stdout_tail": out[-3000:],
        "returncode": run.get("returncode"),
        "warning": "Use only on systems you are authorized to test.",
    }


# -------------------- Hashcat --------------------
def run_hashcat(hash_file: str = "", hash_value: str = "", wordlist: str = "", mode: int = 0, attack: str = "version") -> dict[str, Any]:
    """
    Hashcat password recovery helper (authorized hashes only).

    Args:
        action: version | attack
        hash_file: path to hash file
        hash_value: single hash string
        wordlist: dictionary path
        mode: hashcat -m mode
    """
    gate = _gate("127.0.0.1", "run_hashcat")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("hashcat", "hashcat.exe"))], ["hashcat", "hashcat.exe"])
    if not exe:
        return _not_found("hashcat", "Install hashcat or tools/hashcat/hashcat.exe")
    if action == "version":
        run = _run([exe, "--version"], timeout=30)
        return {"ok": True, "tool": "hashcat", "version": (run.get("stdout") or run.get("stderr") or "")[:200]}
    out_dir = _out_dir("hashcat")
    pot = out_dir / "potfile.txt"
    cmd = [exe, "-m", str(int(mode)), "-a", "0", "--potfile-path", str(pot)]
    if hash_file:
        cmd.append(hash_file)
    elif hash_value:
        hf = out_dir / "single.hash"
        hf.write_text(hash_value.strip() + "\n", encoding="utf-8")
        cmd.append(str(hf))
    else:
        return {"ok": False, "error": "hash_file or hash_value required"}
    if not wordlist:
        return {"ok": False, "error": "wordlist required"}
    cmd.append(wordlist)
    run = _run(cmd, timeout=1200)
    cracked = []
    if pot.is_file():
        cracked = [ln.strip() for ln in pot.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()][:50]
    return {
        "ok": run.get("ok") or bool(cracked),
        "tool": "hashcat",
        "mode": mode,
        "cracked": cracked,
        "stdout_tail": (run.get("stdout") or "")[-2000:],
        "returncode": run.get("returncode"),
    }


# -------------------- Metasploit --------------------
def run_metasploit(action: str = "version", resource_script: str = "") -> dict[str, Any]:
    """
    Metasploit Framework helper (msfconsole). Authorized lab use only.

    Args:
        action: version | status | resource
        resource_script: optional .rc path for batch commands
    """
    gate = _gate("127.0.0.1", "run_metasploit")
    if not gate.get("ok"):
        return gate
    msf = _which_or([str(_tools_root("metasploit", "msfconsole.bat"))], ["msfconsole", "msfconsole.bat"])
    if not msf:
        return _not_found("metasploit", "Install Metasploit Framework and ensure msfconsole on PATH")
    if action == "version" or action == "status":
        run = _run([msf, "-v"] if not msf.endswith(".bat") else [msf, "-v"], timeout=60)
        return {"ok": True, "tool": "metasploit", "output": ((run.get("stdout") or "") + (run.get("stderr") or ""))[:1500], "exe": msf}
    if action == "resource" and resource_script:
        run = _run([msf, "-r", resource_script, "-q"], timeout=600)
        return {"ok": run.get("ok"), "tool": "metasploit", "stdout_tail": (run.get("stdout") or "")[-4000:], "returncode": run.get("returncode")}
    return {"ok": True, "tool": "metasploit", "exe": msf, "hint": "Use resource scripts for non-interactive runs"}


# -------------------- ffuf --------------------
def run_ffuf(url: str, wordlist: str, filter_codes: str = "404") -> dict[str, Any]:
    """
    ffuf web fuzzer — authorized targets only.

    Args:
        url: URL with FUZZ keyword
        wordlist: path to wordlist
        filter_codes: status codes to filter
    """
    gate = _gate(url, "run_ffuf")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("ffuf", "ffuf.exe"))], ["ffuf", "ffuf.exe"])
    if not exe:
        return _not_found("ffuf", "Install ffuf or tools/ffuf/ffuf.exe")
    if "FUZZ" not in url:
        return {"ok": False, "error": "url must contain FUZZ placeholder"}
    if not wordlist or not Path(wordlist).is_file():
        return {"ok": False, "error": "wordlist file not found"}
    out_dir = _out_dir("ffuf")
    out_json = out_dir / f"ffuf_{int(time.time())}.json"
    cmd = [exe, "-u", url, "-w", wordlist, "-fc", filter_codes, "-o", str(out_json), "-of", "json"]
    run = _run(cmd, timeout=600)
    results = []
    if out_json.is_file():
        try:
            data = json.loads(out_json.read_text(encoding="utf-8"))
            for row in (data.get("results") or [])[:100]:
                results.append({"url": row.get("url"), "status": row.get("status"), "length": row.get("length"), "words": row.get("words")})
        except Exception as e:
            return {"ok": False, "error": f"parse: {e}", "stdout": (run.get("stdout") or "")[-2000:]}
    return {"ok": True, "tool": "ffuf", "results": results, "count": len(results), "json_path": str(out_json), "returncode": run.get("returncode")}


# -------------------- OWASP ZAP --------------------
def run_owasp_zap(target: str, action: str = "baseline", zap_path: str = "") -> dict[str, Any]:
    """
    OWASP ZAP baseline/spider helper via zap-cli or docker if available.

    Args:
        target: URL on whitelist
        action: status | baseline
    """
    gate = _gate(target, "run_owasp_zap")
    if not gate.get("ok"):
        return gate
    zap = _which_or([zap_path, str(_tools_root("zap", "zap.bat")), str(_tools_root("ZAP", "zap.sh"))], ["zap.sh", "zap.bat", "zap-cli"])
    docker = shutil.which("docker")
    if action == "status":
        return {"ok": bool(zap or docker), "tool": "owasp_zap", "zap": zap, "docker": bool(docker), "hint": "Install ZAP or use zaproxy docker image"}
    if docker and action == "baseline":
        # official baseline image pattern (network required)
        cmd = [docker, "run", "--rm", "owasp/zap2docker-stable", "zap-baseline.py", "-t", target]
        run = _run(cmd, timeout=900)
        return {"ok": run.get("returncode") in (0, 1, 2), "tool": "owasp_zap", "mode": "docker-baseline", "stdout_tail": (run.get("stdout") or "")[-5000:], "returncode": run.get("returncode")}
    if zap:
        return {"ok": True, "tool": "owasp_zap", "exe": zap, "hint": "Launch ZAP GUI or configure zap-cli API"}
    return _not_found("owasp_zap", "Install OWASP ZAP or Docker image owasp/zap2docker-stable")


# -------------------- Burp Suite --------------------
def run_burp_suite(action: str = "status") -> dict[str, Any]:
    """
    Burp Suite is commercial GUI — detect/launch only (no automation of licensed scanner here).
    """
    gate = _gate("127.0.0.1", "run_burp_suite")
    if not gate.get("ok"):
        return gate
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    burp = _which_or(
        [
            str(Path(pf) / "BurpSuiteCommunity" / "BurpSuiteCommunity.exe"),
            str(Path(pf) / "BurpSuitePro" / "BurpSuitePro.exe"),
            str(_tools_root("burp", "BurpSuiteCommunity.exe")),
        ],
        ["BurpSuiteCommunity", "BurpSuitePro"],
    )
    if action == "launch" and burp:
        return {**_launch_gui(burp), "tool": "burp_suite"}
    return {
        "ok": bool(burp),
        "tool": "burp_suite",
        "exe": burp,
        "status": "found" if burp else "missing_binary",
        "mode": "gui_commercial",
        "hint": "Install Burp Suite Community/Pro; automation needs licensed API",
    }


# -------------------- Amass --------------------
def run_amass(domain: str, mode: str = "enum") -> dict[str, Any]:
    """
    OWASP Amass subdomain enumeration — authorized domains only.

    Args:
        domain: domain on whitelist
        mode: enum
    """
    gate = _gate(domain, "run_amass")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("amass", "amass.exe"))], ["amass", "amass.exe"])
    if not exe:
        return _not_found("amass", "Install OWASP Amass or tools/amass/amass.exe")
    out_dir = _out_dir("amass")
    out_json = out_dir / f"amass_{int(time.time())}.json"
    cmd = [exe, "enum", "-d", domain, "-json", str(out_json)]
    run = _run(cmd, timeout=900)
    names = []
    if out_json.is_file():
        for line in out_json.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                o = json.loads(line)
                n = o.get("name") or o.get("domain")
                if n:
                    names.append(n)
            except Exception:
                continue
            if len(names) >= 300:
                break
    return {"ok": True, "tool": "amass", "domain": domain, "names": names[:200], "count": len(names), "json_path": str(out_json), "returncode": run.get("returncode")}


# -------------------- Ghidra --------------------
def run_ghidra(action: str = "status", project_dir: str = "") -> dict[str, Any]:
    """
    Ghidra reverse-engineering suite — GUI/headless detect.
    """
    gate = _gate("127.0.0.1", "run_ghidra")
    if not gate.get("ok"):
        return gate
    ghidra_run = _which_or(
        [str(_tools_root("ghidra", "ghidraRun.bat")), str(_tools_root("ghidra", "ghidraRun"))],
        ["ghidraRun", "ghidraRun.bat"],
    )
    analyze = _which_or([str(_tools_root("ghidra", "support", "analyzeHeadless.bat"))], ["analyzeHeadless"])
    if action == "launch" and ghidra_run:
        return {**_launch_gui(ghidra_run), "tool": "ghidra"}
    return {
        "ok": bool(ghidra_run or analyze),
        "tool": "ghidra",
        "ghidraRun": ghidra_run,
        "analyzeHeadless": analyze,
        "status": "found" if (ghidra_run or analyze) else "missing_binary",
        "hint": "Install Ghidra from NSA GitHub releases",
        "mode": "gui_re",
    }


# -------------------- Unknown / not standard --------------------
def run_xalgorix(action: str = "status") -> dict[str, Any]:
    """
    Xalgorix — not a widely standardized public security tool under this name.
    Placeholder detector only.
    """
    gate = _gate("127.0.0.1", "run_xalgorix")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("xalgorix", "xalgorix.exe"))], ["xalgorix", "xalgorix.exe"])
    return {
        "ok": bool(exe),
        "tool": "xalgorix",
        "status": "found" if exe else "unknown_tool",
        "exe": exe,
        "note": "No well-known public project matched 'Xalgorix'. Place binary in tools/xalgorix if you have a private tool.",
    }


def run_artex(action: str = "status") -> dict[str, Any]:
    """
    ARTEX — not a widely standardized public security tool under this name.
    Placeholder detector only.
    """
    gate = _gate("127.0.0.1", "run_artex")
    if not gate.get("ok"):
        return gate
    exe = _which_or([str(_tools_root("artex", "artex.exe"))], ["artex", "artex.exe"])
    return {
        "ok": bool(exe),
        "tool": "artex",
        "status": "found" if exe else "unknown_tool",
        "exe": exe,
        "note": "No well-known public project matched 'ARTEX'. Place binary in tools/artex if available.",
    }


def security_suite_status() -> dict[str, Any]:
    """Return availability matrix for all suite tools (no scan)."""
    def present(path_or_none: str | None) -> dict[str, Any]:
        return {"available": bool(path_or_none), "path": path_or_none}

    pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    matrix = {
        "frida": present(_which_or([], ["frida", "frida.exe"])),
        "frida_ps": present(_which_or([], ["frida-ps"])),
        "bloodhound": present(_which_or([str(_tools_root("BloodHound", "BloodHound.exe"))], ["BloodHound.exe"])),
        "wireshark": present(_which_or([str(pf / "Wireshark" / "Wireshark.exe")], ["wireshark", "Wireshark.exe"])),
        "tshark": present(_which_or([str(pf / "Wireshark" / "tshark.exe")], ["tshark"])),
        "hydra": present(_which_or([str(_tools_root("hydra", "hydra.exe"))], ["hydra"])),
        "hashcat": present(_which_or([str(_tools_root("hashcat", "hashcat.exe"))], ["hashcat"])),
        "metasploit": present(_which_or([], ["msfconsole", "msfconsole.bat"])),
        "ffuf": present(_which_or([str(_tools_root("ffuf", "ffuf.exe"))], ["ffuf"])),
        "owasp_zap": present(_which_or([], ["zap-cli", "zap.sh", "zap.bat"])),
        "burp": present(_which_or([str(pf / "BurpSuiteCommunity" / "BurpSuiteCommunity.exe")], ["BurpSuiteCommunity"])),
        "amass": present(_which_or([str(_tools_root("amass", "amass.exe"))], ["amass"])),
        "ghidra": present(_which_or([str(_tools_root("ghidra", "ghidraRun.bat"))], ["ghidraRun"])),
        "docker": present(shutil.which("docker")),
        "xalgorix": present(_which_or([str(_tools_root("xalgorix", "xalgorix.exe"))], ["xalgorix"])),
        "artex": present(_which_or([str(_tools_root("artex", "artex.exe"))], ["artex"])),
    }
    available = sorted([k for k, v in matrix.items() if v.get("available")])
    missing = sorted([k for k, v in matrix.items() if not v.get("available")])
    return {
        "ok": True,
        "whitelist": load_whitelist(),
        "available": available,
        "missing": missing,
        "tools": matrix,
        "policy": "whitelist+approval required for scan tools",
    }


SUITE_TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "run_mobsf": run_mobsf,
    "run_frida": run_frida,
    "run_bloodhound": run_bloodhound,
    "run_wireshark": run_wireshark,
    "run_hydra": run_hydra,
    "run_hashcat": run_hashcat,
    "run_metasploit": run_metasploit,
    "run_ffuf": run_ffuf,
    "run_owasp_zap": run_owasp_zap,
    "run_burp_suite": run_burp_suite,
    "run_amass": run_amass,
    "run_ghidra": run_ghidra,
    "run_xalgorix": run_xalgorix,
    "run_artex": run_artex,
    "security_suite_status": security_suite_status,
}

def _schema(name: str, desc: str, props: dict, required: list | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required or []},
        },
    }


SUITE_SCHEMA: list[dict[str, Any]] = [
    _schema("run_ffuf", "Web fuzzer (authorized). URL must include FUZZ.", {
        "url": {"type": "string"}, "wordlist": {"type": "string"}, "filter_codes": {"type": "string"},
    }, ["url", "wordlist"]),
    _schema("run_amass", "Subdomain enum with Amass (authorized domain).", {
        "domain": {"type": "string"}, "mode": {"type": "string"},
    }, ["domain"]),
    _schema("run_hydra", "Online login tests (lab/authorized only).", {
        "target": {"type": "string"}, "service": {"type": "string"},
        "user": {"type": "string"}, "userlist": {"type": "string"}, "passlist": {"type": "string"}, "tasks": {"type": "integer"},
    }, ["target", "passlist"]),
    _schema("run_hashcat", "Offline hash recovery (authorized hashes).", {
        "action": {"type": "string"}, "hash_file": {"type": "string"}, "hash_value": {"type": "string"},
        "wordlist": {"type": "string"}, "mode": {"type": "integer"},
    }),
    _schema("run_nuclei", "Template scanner (use pentest run_nuclei if present).", {"target": {"type": "string"}}),
    _schema("security_suite_status", "List which security binaries are available.", {}),
    _schema("run_mobsf", "MobSF status/launch helper.", {"action": {"type": "string"}, "server": {"type": "string"}}),
    _schema("run_frida", "Frida tools helper.", {"action": {"type": "string"}, "target": {"type": "string"}}),
    _schema("run_wireshark", "Wireshark/tshark helper.", {"action": {"type": "string"}, "pcap": {"type": "string"}}),
    _schema("run_ghidra", "Ghidra detect/launch.", {"action": {"type": "string"}}),
    _schema("run_burp_suite", "Burp Suite detect/launch.", {"action": {"type": "string"}}),
    _schema("run_metasploit", "msfconsole helper.", {"action": {"type": "string"}, "resource_script": {"type": "string"}}),
    _schema("run_owasp_zap", "OWASP ZAP helper.", {"target": {"type": "string"}, "action": {"type": "string"}}),
    _schema("run_bloodhound", "BloodHound detect/launch.", {"action": {"type": "string"}}),
]
