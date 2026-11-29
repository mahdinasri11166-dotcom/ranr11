# -*- coding: utf-8 -*-
"""
Win7-safe model backend via llama-server.exe / llama-cli.exe (subprocess + HTTP).

On Windows 7, in-process llama-cpp-python wheels often fail (KERNEL32 / WinError 127).
A Win7-compatible llama.cpp build (e.g. Amengh/llama.cpp-windows7) produces
llama-server.exe that can load GGUF without the Python DLL.

Place binaries in:
  <install>/bin/llama-server.exe
  <install>/bin/llama-cli.exe
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from app_logging import get_logger
from config_loader import ROOT

log = get_logger("engine_server")

_PROC: subprocess.Popen | None = None
_PORT: int = 8080
_MODEL: str = ""


def find_llama_server() -> Path | None:
    # Prefer Win7 build on legacy OS when both are present
    try:
        from engine import is_legacy_windows
        legacy = is_legacy_windows()
    except Exception:
        legacy = False
    if legacy:
        candidates = [
            ROOT / "bin" / "llama-server-win7.exe",
            ROOT / "bin" / "llama-server.exe",
            ROOT / "bin" / "llama-server",
            ROOT / "llama-server.exe",
            Path(os.environ.get("GGUF_LLAMA_SERVER", "")),
        ]
    else:
        candidates = [
            ROOT / "bin" / "llama-server.exe",
            ROOT / "bin" / "llama-server-win10.exe",
            ROOT / "bin" / "llama-server-win7.exe",
            ROOT / "bin" / "llama-server",
            ROOT / "llama-server.exe",
            Path(os.environ.get("GGUF_LLAMA_SERVER", "")),
        ]
    for p in candidates:
        if p and str(p) != "." and p.is_file():
            return p
    return None


def server_status() -> dict:
    return {
        "running": _PROC is not None and _PROC.poll() is None,
        "pid": getattr(_PROC, "pid", None) if _PROC else None,
        "port": _PORT,
        "model": _MODEL,
        "exe": str(find_llama_server() or ""),
        "healthy": health(_PORT) if _PROC is not None else False,
        "base": server_base(_PORT),
    }


def find_llama_cli() -> Path | None:
    for p in (
        ROOT / "bin" / "llama-cli.exe",
        ROOT / "bin" / "llama-cli",
        ROOT / "bin" / "main.exe",
        ROOT / "llama-cli.exe",
    ):
        if p.is_file():
            return p
    return None


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except Exception:
        return False


def _pick_port(preferred: int = 8080) -> int:
    for p in range(preferred, preferred + 20):
        if not _port_open(p):
            return p
    return preferred


def server_base(port: int | None = None) -> str:
    return f"http://127.0.0.1:{port or _PORT}"


def health(port: int | None = None, timeout: float = 2.0) -> bool:
    base = server_base(port)
    for path in ("/health", "/v1/models"):
        try:
            req = urllib.request.Request(base + path, headers={"User-Agent": "Elf-Ranr"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if 200 <= int(getattr(resp, "status", 200) or 200) < 500:
                    return True
        except Exception:
            continue
    return False


def stop_server() -> None:
    global _PROC, _MODEL
    if _PROC is not None:
        try:
            _PROC.terminate()
            try:
                _PROC.wait(timeout=5)
            except Exception:
                _PROC.kill()
        except Exception:
            pass
        _PROC = None
    _MODEL = ""


def start_server(
    model_path: Path | str,
    n_ctx: int = 2048,
    n_threads: int = 4,
    n_gpu_layers: int = 0,
    port: int | None = None,
) -> dict[str, Any]:
    """Start llama-server.exe with the given GGUF model."""
    global _PROC, _PORT, _MODEL
    model_path = Path(model_path)
    if not model_path.is_file():
        return {"ok": False, "error": f"model not found: {model_path}"}

    exe = find_llama_server()
    if not exe:
        return {
            "ok": False,
            "error": "llama-server.exe not found",
            "hint": (
                "Place a Windows-7-compatible llama-server.exe in bin\\ "
                "(build from Amengh/llama.cpp-windows7 with CMake 3.19 + MinGW/VS2019)."
            ),
            "bin_dir": str(ROOT / "bin"),
        }

    # reuse if same model already healthy
    if _PROC is not None and _MODEL == str(model_path.resolve()) and health(_PORT):
        return {"ok": True, "reused": True, "port": _PORT, "base": server_base(_PORT), "exe": str(exe)}

    stop_server()
    _PORT = int(port or _pick_port(8080))
    n_ctx = max(512, min(int(n_ctx or 2048), 8192))
    n_threads = max(1, min(int(n_threads or 4), 16))
    n_gpu_layers = int(n_gpu_layers or 0)

    # Try multiple CLI dialects (older/newer llama.cpp server)
    base_args = [str(exe), "-m", str(model_path)]
    variants = [
        base_args + ["-c", str(n_ctx), "-t", str(n_threads), "--port", str(_PORT), "--host", "127.0.0.1", "-ngl", str(n_gpu_layers)],
        base_args + ["--ctx-size", str(n_ctx), "--threads", str(n_threads), "--port", str(_PORT), "--host", "127.0.0.1"],
        base_args + ["-c", str(n_ctx), "-t", str(n_threads), "-ngl", "0", "--port", str(_PORT)],
        base_args + ["-c", str(n_ctx), "--port", str(_PORT)],
    ]

    log_dir = ROOT / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    out_log = log_dir / "llama-server.log"
    last_start_err = None
    _PROC = None
    for args in variants:
        err_f = open(out_log, "a", encoding="utf-8", errors="replace")
        err_f.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')} model={model_path.name} port={_PORT} ---\n")
        err_f.write("cmd: " + " ".join(args) + "\n")
        err_f.flush()
        try:
            creation = 0
            if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
                creation = subprocess.CREATE_NO_WINDOW
            _PROC = subprocess.Popen(
                args,
                cwd=str(exe.parent),
                stdout=err_f,
                stderr=subprocess.STDOUT,
                creationflags=creation,
            )
            # if process dies in first 1.2s, try next dialect
            time.sleep(1.2)
            if _PROC.poll() is None:
                break
            last_start_err = f"exited early code={_PROC.returncode}"
            _PROC = None
        except Exception as e:
            last_start_err = str(e)
            _PROC = None
            continue
    if _PROC is None:
        return {"ok": False, "error": f"failed to start server: {last_start_err}", "exe": str(exe), "log": str(out_log)}

    _MODEL = str(model_path.resolve())
    # wait for health up to ~90s (model load)
    deadline = time.time() + 90
    while time.time() < deadline:
        if _PROC.poll() is not None:
            return {
                "ok": False,
                "error": f"llama-server exited early code={_PROC.returncode}",
                "log": str(out_log),
                "hint": "Binary may not be Win7-compatible, or model path invalid. See logs/llama-server.log",
            }
        if health(_PORT, timeout=1.5):
            return {
                "ok": True,
                "port": _PORT,
                "base": server_base(_PORT),
                "exe": str(exe),
                "pid": _PROC.pid,
                "model": model_path.name,
            }
        time.sleep(0.6)

    return {
        "ok": False,
        "error": "timeout waiting for llama-server /health",
        "log": str(out_log),
        "port": _PORT,
        "exe": str(exe),
    }


def chat_http(
    messages: list,
    port: int | None = None,
    temperature: float = 0.7,
    max_tokens: int = 512,
    top_p: float = 0.9,
    model: str = "local",
) -> Any:
    base = server_base(port or _PORT)
    url = base + "/v1/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "top_p": float(top_p),
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json", "User-Agent": "Elf-Ranr"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        body = json.loads(resp.read().decode("utf-8", errors="replace"))

    content = ""
    try:
        content = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    except Exception:
        content = str(body)[:4000]

    def gen():
        yield {"choices": [{"delta": {"content": content}}]}

    return gen()


def cli_complete(
    model_path: Path | str,
    prompt: str,
    n_ctx: int = 2048,
    n_predict: int = 256,
    n_threads: int = 4,
) -> dict[str, Any]:
    """One-shot completion via llama-cli.exe (fallback if server missing)."""
    exe = find_llama_cli()
    if not exe:
        return {"ok": False, "error": "llama-cli.exe not found in bin/"}
    model_path = Path(model_path)
    args = [
        str(exe),
        "-m", str(model_path),
        "-p", prompt,
        "-n", str(int(n_predict)),
        "-c", str(int(n_ctx)),
        "-t", str(int(n_threads)),
        "-ngl", "0",
        "--no-display-prompt",
    ]
    try:
        r = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=600,
            encoding="utf-8",
            errors="replace",
            cwd=str(exe.parent),
        )
        text = (r.stdout or "").strip() or (r.stderr or "").strip()
        return {"ok": r.returncode == 0, "text": text[-20000:], "returncode": r.returncode}
    except Exception as e:
        return {"ok": False, "error": str(e)}
