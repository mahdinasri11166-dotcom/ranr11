# -*- coding: utf-8 -*-
"""
Zero-day research / fuzzing tool integrations (optional external binaries).
All dangerous ops must go through Approval Gate in agent_tools.
Team:  · 
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from config_loader import ROOT, workspace_dir

# Tool id -> (display name, platform, binary candidates)
CATALOG: list[dict[str, Any]] = [
    # Windows
    {"id": "winafl", "name": "WinAFL", "platform": "windows",
     "binaries": ["afl-fuzz.exe", "afl-fuzz"], "desc": "فازینگ اپلیکیشن ویندوز (DynamoRIO/PT)"},
    {"id": "deepzero", "name": "DeepZero", "platform": "windows",
     "binaries": ["deepzero", "deepzero.py"], "desc": "تحلیل درایور کرنل / IOCTL با LLM"},
    {"id": "snafuzz", "name": "SNAFUzz", "platform": "windows",
     "binaries": ["snafuzz", "snafuzz.exe"], "desc": "فازینگ کرنل از Snapshot حافظه (.DMP)"},
    {"id": "exploitable", "name": "!exploitable", "platform": "windows",
     "binaries": ["msec", "exploitable", "!exploitable"], "desc": "Triage کرش و Exploitability"},
    # Android / Native
    {"id": "libfuzzer", "name": "libFuzzer", "platform": "android",
     "binaries": ["clang", "clang++"], "desc": "فازینگ .so با -fsanitize=fuzzer"},
    {"id": "aflpp", "name": "AFL++", "platform": "android",
     "binaries": ["afl-fuzz", "afl-fuzz.exe"], "desc": "فازینگ Native / coverage-guided"},
    {"id": "aflpp_qemu", "name": "AFL++ QEMU", "platform": "android",
     "binaries": ["afl-fuzz", "afl-fuzz.exe"], "desc": "فازینگ black-box با -Q"},
    {"id": "frida", "name": "Frida", "platform": "android",
     "binaries": ["frida", "frida.exe"], "desc": "Hook و تحلیل داینامیک"},
    {"id": "mobsf", "name": "MobSF", "platform": "android",
     "binaries": [], "desc": "تحلیل APK از API محلی MobSF"},
    {"id": "syzkaller", "name": "Syzkaller", "platform": "android",
     "binaries": ["syz-manager", "syz-executor"], "desc": "فازینگ کرنل coverage-guided"},
    {"id": "ghidra", "name": "Ghidra", "platform": "both",
     "binaries": ["analyzeHeadless", "analyzeHeadless.bat"], "desc": "مهندسی معکوس headless"},
    {"id": "radare2", "name": "Radare2", "platform": "both",
     "binaries": ["r2", "radare2", "r2.exe"], "desc": "تحلیل باینری سبک"},
]


def _which_any(names: list[str]) -> str | None:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    # project tools/ bin
    for base in (ROOT / "tools", ROOT / "bin", ROOT / "tools" / "fuzz"):
        if not base.is_dir():
            continue
        for n in names:
            cand = base / n
            if cand.is_file():
                return str(cand)
    return None


def zero_day_status() -> dict[str, Any]:
    items = []
    for t in CATALOG:
        path = _which_any(list(t.get("binaries") or []))
        if t["id"] == "mobsf":
            path = os.environ.get("MOBSF_URL") or "http://127.0.0.1:8000"
            present = True  # API may or may not be up
        else:
            present = bool(path)
        items.append({
            "id": t["id"],
            "name": t["name"],
            "platform": t["platform"],
            "desc": t["desc"],
            "present": present if t["id"] != "mobsf" else None,
            "path": path,
        })
    return {"ok": True, "tools": items, "count": len(items)}


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 120) -> dict[str, Any]:
    try:
        r = subprocess.run(
            cmd,
            cwd=str(cwd or workspace_dir()),
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
        )
        return {
            "ok": r.returncode == 0,
            "code": r.returncode,
            "stdout": (r.stdout or "")[-8000:],
            "stderr": (r.stderr or "")[-4000:],
            "cmd": cmd,
        }
    except FileNotFoundError:
        return {"ok": False, "error": "binary not found", "cmd": cmd}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"timeout {timeout}s", "cmd": cmd}
    except Exception as e:
        return {"ok": False, "error": str(e), "cmd": cmd}


def run_winafl(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    exe = _which_any(["afl-fuzz.exe", "afl-fuzz"])
    if not exe:
        return {"ok": False, "error": "WinAFL/afl-fuzz پیدا نشد. در PATH یا tools\\ بگذارید."}
    # Safe default: only show help unless target explicitly given + approved upstream
    target = args.get("target")
    if not target:
        return _run([exe, "-h"], timeout=30)
    work = Path(args.get("out_dir") or (workspace_dir() / "fuzz" / "winafl"))
    work.mkdir(parents=True, exist_ok=True)
    cmd = [exe, "-i", str(args.get("in_dir") or work / "in"), "-o", str(work)]
    extra = args.get("extra_args") or []
    if isinstance(extra, str):
        extra = extra.split()
    cmd += list(extra) + ["--", str(target)]
    return _run(cmd, cwd=work, timeout=int(args.get("timeout") or 300))


def run_deepzero(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    script = _which_any(["deepzero", "deepzero.py"])
    driver = args.get("driver") or args.get("sys_path")
    if not script:
        return {"ok": False, "error": "DeepZero یافت نشد (deepzero / deepzero.py)"}
    if not driver:
        return {"ok": False, "error": "مسیر درایور (.sys) لازم است: driver="}
    cmd = [script if script.endswith(".py") else script]
    if script.endswith(".py"):
        cmd = [os.environ.get("PYTHON", "python"), script]
    cmd += ["--driver", str(driver)]
    if args.get("out"):
        cmd += ["--out", str(args["out"])]
    return _run(cmd, timeout=int(args.get("timeout") or 600))


def run_snafuzz(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    exe = _which_any(["snafuzz", "snafuzz.exe"])
    if not exe:
        return {"ok": False, "error": "SNAFUzz یافت نشد"}
    dmp = args.get("dmp") or args.get("dump")
    if not dmp:
        return {"ok": False, "error": "فایل .DMP لازم است: dmp="}
    cmd = [exe, "--dump", str(dmp)]
    if args.get("extra_args"):
        ex = args["extra_args"]
        cmd += ex.split() if isinstance(ex, str) else list(ex)
    return _run(cmd, timeout=int(args.get("timeout") or 600))


def run_exploitable(args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Crash triage — expects crash dump or report path."""
    args = args or {}
    crash = args.get("crash") or args.get("dump")
    if not crash:
        return {"ok": False, "error": "مسیر کرش/dump لازم است"}
    # Prefer !exploitable via cdb if available
    cdb = _which_any(["cdb.exe", "cdb"])
    if cdb:
        cmd = [cdb, "-z", str(crash), "-c", "!exploitable;q"]
        return _run(cmd, timeout=120)
    return {
        "ok": False,
        "error": "cdb.exe (!exploitable) یافت نشد. Windows Debugging Tools را نصب کنید.",
        "hint": "پس از WinAFL کرش‌ها را با cdb + !exploitable triage کنید.",
    }


def run_aflpp(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    exe = _which_any(["afl-fuzz", "afl-fuzz.exe"])
    if not exe:
        return {"ok": False, "error": "afl-fuzz (AFL++) یافت نشد"}
    qemu = bool(args.get("qemu") or args.get("mode") == "qemu")
    target = args.get("target")
    if not target:
        return _run([exe, "-h"], timeout=30)
    work = Path(args.get("out_dir") or (workspace_dir() / "fuzz" / "aflpp"))
    work.mkdir(parents=True, exist_ok=True)
    cmd = [exe]
    if qemu:
        cmd.append("-Q")
    cmd += ["-i", str(args.get("in_dir") or work / "in"), "-o", str(work), "--", str(target)]
    return _run(cmd, cwd=work, timeout=int(args.get("timeout") or 300))


def run_libfuzzer_hint(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    clang = _which_any(["clang++", "clang"])
    if not clang:
        return {"ok": False, "error": "clang/clang++ یافت نشد"}
    harness = args.get("harness")
    if not harness:
        return {
            "ok": True,
            "hint": "کامپایل harness: clang++ -fsanitize=fuzzer,address harness.cc -o fuzz.exe سپس اجرا",
            "clang": clang,
        }
    out = args.get("out") or str(workspace_dir() / "fuzz" / "libfuzzer_out")
    cmd = [clang, "-fsanitize=fuzzer,address", str(harness), "-o", out]
    return _run(cmd, timeout=180)


def run_frida(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    frida = _which_any(["frida", "frida.exe"])
    if not frida:
        return {"ok": False, "error": "frida-tools نصب نیست (pip install frida-tools)"}
    target = args.get("target") or args.get("package")
    script = args.get("script")
    if not target:
        return _run([frida, "--version"], timeout=30)
    cmd = [frida, "-U", "-f", str(target)] if args.get("usb", True) else [frida, "-n", str(target)]
    if script:
        cmd += ["-l", str(script)]
    return _run(cmd, timeout=int(args.get("timeout") or 120))


def run_mobsf(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    base = (args.get("url") or os.environ.get("MOBSF_URL") or "http://127.0.0.1:8000").rstrip("/")
    apk = args.get("apk")
    try:
        import requests
    except Exception:
        return {"ok": False, "error": "requests نصب نیست"}
    try:
        if not apk:
            r = requests.get(base + "/api_docs", timeout=15)
            return {"ok": r.status_code < 500, "status_code": r.status_code, "url": base}
        # Upload requires API key in many MobSF setups
        key = args.get("api_key") or os.environ.get("MOBSF_API_KEY") or ""
        headers = {"Authorization": key} if key else {}
        with open(apk, "rb") as f:
            r = requests.post(base + "/api/v1/upload", files={"file": f}, headers=headers, timeout=120)
        return {"ok": r.status_code < 400, "status_code": r.status_code, "body": r.text[:4000]}
    except Exception as e:
        return {"ok": False, "error": str(e), "url": base}


def run_syzkaller(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    mgr = _which_any(["syz-manager"])
    if not mgr:
        return {"ok": False, "error": "syz-manager یافت نشد"}
    cfg = args.get("config")
    if not cfg:
        return {"ok": False, "error": "فایل config سی‌زکالر لازم است"}
    return _run([mgr, "-config", str(cfg)], timeout=int(args.get("timeout") or 300))


def run_ghidra_headless(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    ah = _which_any(["analyzeHeadless", "analyzeHeadless.bat"])
    if not ah:
        return {"ok": False, "error": "Ghidra analyzeHeadless یافت نشد"}
    project_dir = args.get("project_dir") or str(workspace_dir() / "ghidra_projects")
    project_name = args.get("project_name") or "runner"
    binary = args.get("binary")
    if not binary:
        return {"ok": False, "error": "binary لازم است"}
    Path(project_dir).mkdir(parents=True, exist_ok=True)
    cmd = [ah, str(project_dir), str(project_name), "-import", str(binary), "-deleteProject"]
    return _run(cmd, timeout=int(args.get("timeout") or 600))


def run_radare2(args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    r2 = _which_any(["r2", "radare2", "r2.exe"])
    if not r2:
        return {"ok": False, "error": "radare2 یافت نشد"}
    binary = args.get("binary")
    if not binary:
        return _run([r2, "-v"], timeout=30)
    cmds = args.get("commands") or "iI;iz;q"
    return _run([r2, "-q", "-c", str(cmds), str(binary)], timeout=int(args.get("timeout") or 120))


DISPATCH: dict[str, Callable[..., dict]] = {
    "zero_day_status": lambda a=None: zero_day_status(),
    "winafl_run": run_winafl,
    "deepzero_run": run_deepzero,
    "snafuzz_run": run_snafuzz,
    "exploitable_triage": run_exploitable,
    "aflpp_run": run_aflpp,
    "libfuzzer_build": run_libfuzzer_hint,
    "frida_run": run_frida,
    "mobsf_scan": run_mobsf,
    "syzkaller_run": run_syzkaller,
    "ghidra_analyze": run_ghidra_headless,
    "radare2_analyze": run_radare2,
}

ZERO_DAY_TOOLS = {k: v for k, v in DISPATCH.items()}


def execute_zero_day(name: str, arguments: dict | None = None) -> dict[str, Any]:
    fn = DISPATCH.get(name)
    if not fn:
        return {"ok": False, "error": f"unknown zero-day tool: {name}"}
    return fn(arguments or {})
