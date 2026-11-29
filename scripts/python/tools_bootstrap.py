# -*- coding: utf-8 -*-
"""
Auto-detect and bootstrap optional security CLI tools into tools/.

- Only open-source tools with public GitHub release assets (Windows amd64 when possible)
- Requires explicit approval before download
- GitHub Actions can call bootstrap_ci() without GUI

Heavy/commercial tools (Burp Pro, full Metasploit, Ghidra zip multi-GB, MobSF docker)
are reported as manual/optional — not silently force-installed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tarfile
import zipfile
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

from config_loader import ROOT, workspace_dir

UA = "Elf-Ranr-Bootstrap/4.13"
TOOLS_DIR = ROOT / "tools"
DOWNLOAD_LINKS = {
    "ffuf": "https://github.com/ffuf/ffuf/releases",
    "nuclei": "https://github.com/projectdiscovery/nuclei/releases",
    "amass": "https://github.com/owasp-amass/amass/releases",
    "nmap": "https://nmap.org/download.html",
    "sqlmap": "https://github.com/sqlmapproject/sqlmap",
    "frida": "https://pypi.org/project/frida-tools/",
    "hashcat": "https://hashcat.net/hashcat/",
    "hydra": "https://github.com/vanhauser-thc/thc-hydra",
    "wireshark": "https://www.wireshark.org/download.html",
    "ghidra": "https://github.com/NationalSecurityAgency/Ghidra/releases",
    "burp": "https://portswigger.net/burp/communitydownload",
    "metasploit": "https://www.metasploit.com/download",
    "mobsf": "https://github.com/MobSF/Mobile-Security-Framework-MobSF",
    "zap": "https://www.zaproxy.org/download/",
    "nikto": "https://github.com/sullo/nikto",
    "bloodhound": "https://github.com/SpecterOps/BloodHound",
    "beef": "https://github.com/beefproject/beef",
    "mimikatz": "https://github.com/gentilkiwi/mimikatz",
    "netexec": "https://github.com/Pennyw0rth/NetExec",
    "searchsploit": "https://gitlab.com/exploit-database/exploitdb",
    "empire": "https://github.com/BC-SECURITY/Empire",

    "llama_win7": "https://github.com/Amengh/llama.cpp-windows7",
    "vc_redist": "https://aka.ms/vs/17/release/vc_redist.x64.exe"
}



def _get_json(url: str, timeout: int = 45) -> Any:
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _download(url: str, dest: Path, timeout: int = 300) -> dict[str, Any]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    dest.write_bytes(data)
    return {"ok": True, "path": str(dest), "bytes": len(data)}


def _download_retry(url: str, dest: Path, timeout: int = 300, tries: int = 3) -> dict[str, Any]:
    last = None
    for i in range(max(1, tries)):
        try:
            return _download(url, dest, timeout=timeout)
        except Exception as e:
            last = e
    return {"ok": False, "error": str(last)}


def _which(names: list[str]) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _find_local(*rel_parts: str) -> str | None:
    p = TOOLS_DIR.joinpath(*rel_parts)
    if p.is_file():
        return str(p)
    return None


# Catalog: id -> detection + install strategy
CATALOG: dict[str, dict[str, Any]] = {
    "ffuf": {
        "title": "ffuf",
        "check": lambda: _which(["ffuf", "ffuf.exe"]) or _find_local("ffuf", "ffuf.exe"),
        "github": "ffuf/ffuf",
        "asset_re": r"windows_amd64\.zip$",
        "extract_exe": "ffuf.exe",
        "dest_dir": "ffuf",
        "auto": True,
    },
    "nuclei": {
        "title": "Nuclei",
        "check": lambda: _which(["nuclei", "nuclei.exe"]) or _find_local("nuclei", "nuclei.exe"),
        "github": "projectdiscovery/nuclei",
        "asset_re": r"windows_amd64\.zip$",
        "extract_exe": "nuclei.exe",
        "dest_dir": "nuclei",
        "auto": True,
    },
    "amass": {
        "title": "OWASP Amass",
        "check": lambda: _which(["amass", "amass.exe"]) or _find_local("amass", "amass.exe"),
        "github": "owasp-amass/amass",
        "asset_re": r"windows_amd64\.(zip|tar\.gz)$",
        "extract_exe": "amass.exe",
        "dest_dir": "amass",
        "auto": True,
    },
    "nmap": {
        "title": "Nmap",
        "check": lambda: _which(["nmap", "nmap.exe"])
        or _find_local("nmap", "nmap.exe")
        or (str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Nmap" / "nmap.exe")
            if (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Nmap" / "nmap.exe").is_file()
            else None),
        "auto": False,
        "manual": "Install from https://nmap.org/download.html — not redistributed in CI.",
    },
    "sqlmap": {
        "title": "sqlmap",
        "check": lambda: _which(["sqlmap"]) or _find_local("sqlmap", "sqlmap.py"),
        "auto": True,
        "pip": "sqlmap",
        "git_zip": "https://github.com/sqlmapproject/sqlmap/archive/refs/heads/master.zip",
    },
    "frida": {
        "title": "frida-tools",
        "check": lambda: _which(["frida", "frida.exe", "frida-ps"]),
        "auto": True,
        "pip": "frida-tools",
    },
    "hashcat": {
        "title": "Hashcat",
        "check": lambda: _which(["hashcat", "hashcat.exe"]) or _find_local("hashcat", "hashcat.exe"),
        "auto": False,
        "manual": "Download from https://hashcat.net/hashcat/ (large). Place hashcat.exe under tools/hashcat/",
    },
    "hydra": {
        "title": "Hydra",
        "check": lambda: _which(["hydra", "hydra.exe"]) or _find_local("hydra", "hydra.exe"),
        "auto": False,
        "manual": "Build/install THC Hydra for Windows or use WSL. Place under tools/hydra/",
    },
    "wireshark": {
        "title": "Wireshark/tshark",
        "check": lambda: _which(["tshark", "tshark.exe"])
        or (
            str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Wireshark" / "tshark.exe")
            if (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Wireshark" / "tshark.exe").is_file()
            else None
        ),
        "auto": False,
        "manual": "Install Wireshark from https://www.wireshark.org/ (includes tshark).",
    },
    "ghidra": {
        "title": "Ghidra",
        "check": lambda: _find_local("ghidra", "ghidraRun.bat") or _which(["ghidraRun"]),
        "auto": False,
        "manual": "Download Ghidra release ZIP from NSA GitHub (large).",
    },
    "burp": {
        "title": "Burp Suite",
        "check": lambda: _which(["BurpSuiteCommunity"])
        or (
            str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "BurpSuiteCommunity" / "BurpSuiteCommunity.exe")
            if (Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "BurpSuiteCommunity" / "BurpSuiteCommunity.exe").is_file()
            else None
        ),
        "auto": False,
        "manual": "Commercial/Community installer from PortSwigger — not auto-bundled.",
    },
    "metasploit": {
        "title": "Metasploit",
        "check": lambda: _which(["msfconsole", "msfconsole.bat"]),
        "auto": False,
        "manual": "Install Metasploit Framework separately (large).",
    },
    "mobsf": {
        "title": "MobSF",
        "check": lambda: None,
        "auto": False,
        "manual": "Run via Docker: docker pull opensecurity/mobile-security-framework-mobsf",
    },
    "zap": {
        "title": "OWASP ZAP",
        "check": lambda: _which(["zap.bat", "zap.sh", "zap-cli"]),
        "auto": False,
        "manual": "Install ZAP or use docker owasp/zap2docker-stable",
    },
    "nikto": {
        "title": "Nikto",
        "check": lambda: _which(["nikto"]) or _find_local("nikto", "program", "nikto.pl") or _find_local("nikto", "nikto.pl"),
        "auto": True,
        "git_zip": "https://github.com/sullo/nikto/archive/refs/heads/master.zip",
    },
    "netexec": {
        "title": "NetExec",
        "check": lambda: _which(["nxc", "netexec", "cme"]) or _find_local("netexec", "nxc.exe"),
        "auto": True,
        "pip": "netexec",
    },
    "bloodhound": {
        "title": "BloodHound",
        "check": lambda: _find_local("BloodHound", "BloodHound.exe") or _which(["BloodHound.exe"]),
        "auto": False,
        "manual": "Install BloodHound CE from official releases.",
    },
}


def scan_tools() -> dict[str, Any]:
    rows = {}
    missing_auto = []
    missing_manual = []
    for tid, meta in CATALOG.items():
        try:
            path = meta["check"]()
        except Exception:
            path = None
        rows[tid] = {
            "title": meta.get("title"),
            "available": bool(path),
            "path": path,
            "auto": bool(meta.get("auto")),
            "manual": meta.get("manual"),
            "download": DOWNLOAD_LINKS.get(tid) or (f"https://github.com/{meta['github']}/releases" if meta.get("github") else None),
        }
        if not path:
            (missing_auto if meta.get("auto") else missing_manual).append(tid)
    return {
        "ok": True,
        "tools": rows,
        "missing_auto": missing_auto,
        "missing_manual": missing_manual,
        "tools_dir": str(TOOLS_DIR),
    }


def _latest_release_asset(repo: str, asset_re: str) -> dict[str, Any]:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    data = _get_json(url)
    pat = re.compile(asset_re, re.I)
    for asset in data.get("assets") or []:
        name = asset.get("name") or ""
        if pat.search(name):
            return {
                "ok": True,
                "tag": data.get("tag_name"),
                "name": name,
                "url": asset.get("browser_download_url"),
                "size": asset.get("size"),
            }
    return {"ok": False, "error": f"no asset matching {asset_re} in {repo}", "tag": data.get("tag_name")}


def _extract_exe_from_archive(archive: Path, exe_name: str, dest_dir: Path) -> Path | None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted = None
    member = None
    if str(archive).endswith(".tar.gz") or str(archive).endswith(".tgz"):
        with tarfile.open(archive, "r:gz") as tf:
            names = [m.name for m in tf.getmembers() if m.isfile()]
            for n in names:
                if n.replace("\\", "/").endswith(exe_name) or Path(n).name == exe_name:
                    member = n
                    break
            if not member:
                for n in names:
                    base = Path(n).name
                    if base == exe_name or base == exe_name.replace(".exe", "") or base.endswith(".exe"):
                        member = n
                        exe_name = base if base.endswith(".exe") else exe_name
                        break
            if not member:
                return None
            tf.extract(member, dest_dir)
            extracted = dest_dir / member
    else:
        with zipfile.ZipFile(archive, "r") as zf:
            for n in zf.namelist():
                if n.replace("\\", "/").endswith(exe_name) and not n.endswith("/"):
                    member = n
                    break
            if not member:
                for n in zf.namelist():
                    if n.lower().endswith(".exe"):
                        member = n
                        exe_name = Path(n).name
                        break
            if not member:
                return None
            zf.extract(member, dest_dir)
            extracted = dest_dir / member
    final = dest_dir / Path(exe_name).name
    try:
        if extracted and extracted.is_file():
            if extracted.resolve() != final.resolve():
                final.parent.mkdir(parents=True, exist_ok=True)
                if final.exists():
                    final.unlink()
                shutil.move(str(extracted), str(final))
            return final if final.is_file() else extracted
    except Exception:
        if extracted and extracted.is_file():
            return extracted
    return final if final.is_file() else None


def _extract_exe_from_zip(zip_path: Path, exe_name: str, dest_dir: Path) -> Path | None:
    return _extract_exe_from_archive(zip_path, exe_name, dest_dir)


def install_one(tool_id: str, approve: bool = False) -> dict[str, Any]:
    if not approve:
        return {"ok": False, "error": "approval required for download/install", "tool": tool_id}
    meta = CATALOG.get(tool_id)
    if not meta:
        return {"ok": False, "error": f"unknown tool {tool_id}"}
    existing = None
    try:
        existing = meta["check"]()
    except Exception:
        existing = None
    if existing:
        return {"ok": True, "tool": tool_id, "already": True, "path": existing}

    if meta.get("pip"):
        py = sys.executable
        r = subprocess.run([py, "-m", "pip", "install", meta["pip"], "--upgrade"], capture_output=True, text=True, timeout=600)
        path = None
        try:
            path = meta["check"]()
        except Exception:
            path = None
        return {
            "ok": r.returncode == 0 or bool(path),
            "tool": tool_id,
            "method": "pip",
            "path": path,
            "stdout_tail": (r.stdout or "")[-1500:],
            "stderr_tail": (r.stderr or "")[-1000:],
        }

    if meta.get("github") and meta.get("asset_re"):
        asset = _latest_release_asset(meta["github"], meta["asset_re"])
        if not asset.get("ok"):
            return {"ok": False, "tool": tool_id, "error": asset.get("error")}
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / (asset["name"] or "tool.zip")
            _download_retry(asset["url"], zpath)
            dest = TOOLS_DIR / meta.get("dest_dir", tool_id)
            exe = _extract_exe_from_zip(zpath, meta.get("extract_exe") or f"{tool_id}.exe", dest)
            if not exe:
                return {"ok": False, "tool": tool_id, "error": "exe not found in zip", "asset": asset.get("name")}
            return {"ok": True, "tool": tool_id, "method": "github_release", "path": str(exe), "tag": asset.get("tag")}

    if meta.get("git_zip"):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "src.zip"
            _download_retry(meta["git_zip"], zpath)
            dest = TOOLS_DIR / tool_id
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            dest.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zpath, "r") as zf:
                zf.extractall(dest)
            # flatten single top-level folder
            kids = [p for p in dest.iterdir()]
            if len(kids) == 1 and kids[0].is_dir():
                for p in kids[0].iterdir():
                    shutil.move(str(p), str(dest / p.name))
            path = None
            try:
                path = meta["check"]()
            except Exception:
                path = str(dest)
            return {"ok": True, "tool": tool_id, "method": "git_zip", "path": path, "dir": str(dest)}

    return {
        "ok": False,
        "tool": tool_id,
        "error": "auto-install not available",
        "manual": meta.get("manual"),
    }


def bootstrap_missing(approve: bool = False, only_auto: bool = True) -> dict[str, Any]:
    """Scan and install every missing auto tool (if approve)."""
    report = scan_tools()
    results = []
    for tid in report.get("missing_auto") or []:
        results.append(install_one(tid, approve=approve))
    if not only_auto:
        for tid in report.get("missing_manual") or []:
            results.append({"ok": False, "tool": tid, "skipped": True, "manual": CATALOG[tid].get("manual")})
    _prepend_tools_path()
    after = scan_tools()
    return {
        "ok": True,
        "approved": bool(approve),
        "installed": results,
        "before_missing_auto": report.get("missing_auto"),
        "after": after,
        "path_updated": True,
    }


def bootstrap_ci() -> dict[str, Any]:
    """Non-interactive install for GitHub Actions (auto tools only)."""
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    return bootstrap_missing(approve=True, only_auto=True)


# Agent-facing tools
def check_prereqs() -> dict[str, Any]:
    """Check Python modules + security CLIs required/optional for the app."""
    py_mods = [
        "customtkinter", "psutil", "requests", "PIL", "numpy",
        "llama_cpp", "argostranslate", "pypdf",
    ]
    mods = {}
    for m in py_mods:
        try:
            __import__(m if m != "PIL" else "PIL")
            mods[m] = {"ok": True}
        except Exception as e:
            mods[m] = {"ok": False, "error": str(e)}
    scan = scan_tools()
    return {
        "ok": True,
        "python_modules": mods,
        "python_ok": all(v.get("ok") for v in mods.values() if v),
        "scanners": scan,
        "hint": "Missing auto scanners: use GUI نصب ابزار or tools_auto_install confirm=true",
    }


def tools_scan() -> dict[str, Any]:
    """Scan which optional security binaries are present."""
    return scan_tools()


def tools_auto_install(confirm: bool = False) -> dict[str, Any]:
    """
    Download/install missing open-source CLI tools into tools/.

    Args:
        confirm: must be True to actually download (approval gate).
    """
    if not confirm:
        scan = scan_tools()
        return {
            "ok": False,
            "error": "set confirm=true after user approval",
            "would_install": scan.get("missing_auto"),
            "manual_only": scan.get("missing_manual"),
            "scan": scan,
        }
    return bootstrap_missing(approve=True, only_auto=True)


def _prepend_tools_path() -> list[str]:
    """Ensure tools/*/ is searchable in this process."""
    added = []
    if not TOOLS_DIR.is_dir():
        return added
    parts = [str(TOOLS_DIR)]
    for sub in TOOLS_DIR.iterdir():
        if sub.is_dir():
            parts.append(str(sub))
    cur = os.environ.get("PATH", "")
    for pth in parts:
        if pth and pth not in cur.split(os.pathsep):
            cur = pth + os.pathsep + cur
            added.append(pth)
    os.environ["PATH"] = cur
    return added


def refresh_path_and_scan() -> dict[str, Any]:
    added = _prepend_tools_path()
    scan = scan_tools()
    scan["path_prepended"] = added
    return scan


def tools_install_one(tool_id: str = "", confirm: bool = False) -> dict:
    """Install a single catalog tool into tools/ (confirm must be true)."""
    if not confirm:
        return {"ok": False, "error": "confirm=true required", "tool_id": tool_id}
    res = install_one(tool_id, approve=True)
    _prepend_tools_path()
    return res


BOOTSTRAP_TOOLS = {
    "refresh_path_and_scan": refresh_path_and_scan,
    "tools_scan": tools_scan,
    "tools_auto_install": tools_auto_install,
    "tools_install_one": tools_install_one,
    "check_prereqs": check_prereqs,
}
