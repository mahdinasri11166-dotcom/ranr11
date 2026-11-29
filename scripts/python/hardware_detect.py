# -*- coding: utf-8 -*-
"""Auto hardware detection for GGUF load tuning (CPU / RAM / GPU)."""
from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
from typing import Any


def _ram_gb() -> dict[str, float | None]:
    total = avail = None
    try:
        import psutil
        vm = psutil.virtual_memory()
        total = round(vm.total / (1024**3), 2)
        avail = round(vm.available / (1024**3), 2)
        return {"total_gb": total, "available_gb": avail}
    except Exception:
        pass
    try:
        if hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page = os.sysconf("SC_PAGE_SIZE")
            total = round(pages * page / (1024**3), 2)
    except Exception:
        pass
    if sys.platform.startswith("win"):
        try:
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            total = round(st.ullTotalPhys / (1024**3), 2)
            avail = round(st.ullAvailPhys / (1024**3), 2)
        except Exception:
            pass
    return {"total_gb": total, "available_gb": avail}


def _cpu_info() -> dict[str, Any]:
    logical = os.cpu_count() or 4
    physical = None
    name = platform.processor() or ""
    try:
        import psutil
        physical = psutil.cpu_count(logical=False) or logical
        freq = psutil.cpu_freq()
        freq_mhz = round(freq.current, 0) if freq else None
    except Exception:
        physical = max(1, logical // 2)
        freq_mhz = None
    # recommended inference threads: leave 1–2 cores free
    if logical <= 2:
        threads = logical
    elif logical <= 6:
        threads = max(2, logical - 1)
    else:
        threads = max(4, min(16, logical - 2))
    return {
        "logical_cores": logical,
        "physical_cores": physical,
        "name": name,
        "freq_mhz": freq_mhz,
        "recommended_threads": int(threads),
    }


def _gpu_info() -> dict[str, Any]:
    """Best-effort NVIDIA / Windows GPU detection (no heavy deps)."""
    gpus: list[dict[str, Any]] = []
    # NVIDIA-SMI
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            encoding="utf-8",
            errors="replace",
        )
        if r.returncode == 0 and r.stdout.strip():
            for line in r.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    try:
                        vram_total = float(parts[1]) / 1024.0 if float(parts[1]) > 64 else float(parts[1])
                        # nvidia-smi nounits is MiB
                        vram_total_gb = round(float(parts[1]) / 1024.0, 2)
                        vram_free_gb = round(float(parts[2]) / 1024.0, 2) if len(parts) > 2 else None
                    except Exception:
                        vram_total_gb, vram_free_gb = None, None
                    gpus.append({
                        "vendor": "NVIDIA",
                        "name": parts[0],
                        "vram_total_gb": vram_total_gb,
                        "vram_free_gb": vram_free_gb,
                        "driver": parts[3] if len(parts) > 3 else None,
                    })
    except Exception:
        pass
    # Windows WMI fallback (name only)
    if not gpus and sys.platform.startswith("win"):
        try:
            r = subprocess.run(
                ["wmic", "path", "win32_VideoController", "get", "Name,AdapterRAM"],
                capture_output=True,
                text=True,
                timeout=8,
                encoding="utf-8",
                errors="replace",
            )
            lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip() and not ln.startswith("Name")]
            for ln in lines:
                # rough parse
                m = re.match(r"(.+?)\s+(\d+)$", ln)
                if m:
                    name, ram_b = m.group(1).strip(), int(m.group(2))
                    gpus.append({
                        "vendor": "Unknown",
                        "name": name,
                        "vram_total_gb": round(ram_b / (1024**3), 2) if ram_b > 0 else None,
                        "vram_free_gb": None,
                        "driver": None,
                    })
                elif ln and ln.lower() not in ("adapterram",):
                    gpus.append({"vendor": "Unknown", "name": ln, "vram_total_gb": None, "vram_free_gb": None, "driver": None})
        except Exception:
            pass
    cuda = any(g.get("vendor") == "NVIDIA" for g in gpus)
    best_vram = max((g.get("vram_total_gb") or 0 for g in gpus), default=0)
    return {
        "gpus": gpus,
        "cuda_available": cuda,
        "best_vram_gb": best_vram or None,
        "count": len(gpus),
    }


def detect_hardware() -> dict[str, Any]:
    ram = _ram_gb()
    cpu = _cpu_info()
    gpu = _gpu_info()
    legacy = False
    try:
        from engine import is_legacy_windows
        legacy = is_legacy_windows()
    except Exception:
        if sys.platform.startswith("win"):
            try:
                v = sys.getwindowsversion()
                legacy = (v.major, v.minor) <= (6, 1)
            except Exception:
                pass
    profile = "low"
    total = ram.get("total_gb") or 0
    if total >= 32:
        profile = "high"
    elif total >= 16:
        profile = "medium_high"
    elif total >= 8:
        profile = "medium"
    elif total >= 4:
        profile = "low"
    else:
        profile = "very_low"
    if legacy:
        profile = "legacy_" + profile
    return {
        "ok": True,
        "os": platform.platform(),
        "machine": platform.machine(),
        "legacy_windows": legacy,
        "ram": ram,
        "cpu": cpu,
        "gpu": gpu,
        "profile": profile,
    }


def optimize_for_model(
    model_size_bytes: int = 0,
    model_size_gb: float | None = None,
    prefer_gpu: bool = True,
    preset: str = "balanced",
) -> dict[str, Any]:
    """
    Return recommended llama load params from hardware + model size.

    preset: fast | balanced | quality
    """
    hw = detect_hardware()
    ram_total = (hw.get("ram") or {}).get("total_gb") or 8.0
    ram_avail = (hw.get("ram") or {}).get("available_gb") or max(2.0, ram_total * 0.4)
    cpu = hw.get("cpu") or {}
    gpu = hw.get("gpu") or {}
    legacy = bool(hw.get("legacy_windows"))

    if model_size_gb is None:
        model_size_gb = round((model_size_bytes or 0) / (1024**3), 2)
    model_size_gb = float(model_size_gb or 0)

    threads = int(cpu.get("recommended_threads") or 4)
    if preset == "fast":
        threads = min(threads + 1, int(cpu.get("logical_cores") or threads))
    if legacy:
        threads = min(threads, 4)

    # Context window
    ctx = 4096
    if preset == "fast":
        ctx = 2048
    elif preset == "quality":
        ctx = 8192
    # model size pressure
    if model_size_gb >= 10:
        ctx = min(ctx, 2048)
    elif model_size_gb >= 6:
        ctx = min(ctx, 4096)
    elif model_size_gb >= 3:
        ctx = min(ctx, 6144 if preset == "quality" else 4096)
    # RAM pressure (weights + KV roughly)
    # leave ~2GB OS + headroom
    budget = max(1.5, min(ram_avail, ram_total - 1.5) - model_size_gb * 0.15)
    if ram_total < 6 or legacy:
        ctx = min(ctx, 2048)
    if ram_total < 4:
        ctx = min(ctx, 1024)
    if ram_total >= 24 and model_size_gb < 5 and preset == "quality":
        ctx = max(ctx, 8192)
    if ram_total >= 32 and model_size_gb < 8 and preset == "quality":
        ctx = max(ctx, 16384)
    # shrink ctx if budget tight
    if budget < 2:
        ctx = min(ctx, 1024)
    elif budget < 4:
        ctx = min(ctx, 2048)

    # batch
    if ctx <= 1024:
        n_batch = 128
    elif ctx <= 2048:
        n_batch = 256
    elif ctx <= 4096:
        n_batch = 512
    else:
        n_batch = 512 if preset != "fast" else 1024
    if legacy:
        n_batch = min(n_batch, 256)

    # GPU layers
    n_gpu_layers = 0
    vram = gpu.get("best_vram_gb") or 0
    cuda = bool(gpu.get("cuda_available"))
    if prefer_gpu and cuda and not legacy and vram:
        # rough: layers offload scales with free VRAM vs model size
        free = (gpu.get("gpus") or [{}])[0].get("vram_free_gb") or vram * 0.7
        if free >= model_size_gb + 1.5:
            n_gpu_layers = -1  # all
        elif free >= model_size_gb * 0.7:
            n_gpu_layers = 40
        elif free >= 4:
            n_gpu_layers = 25
        elif free >= 2:
            n_gpu_layers = 12
        else:
            n_gpu_layers = 0
    if legacy:
        n_gpu_layers = 0

    use_mmap = True
    use_mlock = bool(ram_avail >= model_size_gb + 3 and not legacy and preset == "quality")
    flash_attn = bool(not legacy and n_gpu_layers != 0)

    return {
        "ok": True,
        "hardware": hw,
        "model_size_gb": model_size_gb,
        "preset": preset,
        "recommended": {
            "n_ctx": int(ctx),
            "n_threads": int(threads),
            "n_batch": int(n_batch),
            "n_gpu_layers": int(n_gpu_layers),
            "use_mmap": use_mmap,
            "use_mlock": use_mlock,
            "flash_attn": flash_attn,
        },
        "notes": _notes(hw, model_size_gb, ctx, n_gpu_layers, legacy),
    }


def _notes(hw: dict, model_gb: float, ctx: int, ngl: int, legacy: bool) -> list[str]:
    notes = []
    ram = (hw.get("ram") or {}).get("total_gb")
    if legacy:
        notes.append("ویندوز ۷: فقط CPU، ctx محدود، بک‌اند llama-server ترجیح داده می‌شود")
    if ram and ram < 8:
        notes.append("RAM کم — مدل کوچک‌تر یا ctx پایین‌تر پایدارتر است")
    if model_gb >= 8 and ram and model_gb > ram * 0.7:
        notes.append("حجم مدل نزدیک سقف RAM است — خطر کندی/تبادل با دیسک")
    if ngl == 0:
        notes.append("آفلود GPU غیرفعال (بدون CUDA یا VRAM ناکافی یا Win7)")
    elif ngl < 0:
        notes.append("تمام لایه‌ها روی GPU")
    else:
        notes.append(f"آفلود جزئی GPU: {ngl} لایه")
    notes.append(f"ctx پیشنهادی: {ctx}")
    return notes
