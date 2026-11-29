# -*- coding: utf-8 -*-
"""Download a single GGUF file from Hugging Face into models/ with progress."""
from __future__ import annotations

import urllib.request
from pathlib import Path
from typing import Any, Callable

from config_loader import models_dir

ProgressCb = Callable[[float, str], None]  # fraction 0..1, message


def download_gguf(
    repo_id: str,
    filename: str,
    *,
    progress: ProgressCb | Callable[[str], None] | None = None,
) -> dict[str, Any]:
    repo_id = (repo_id or "").strip().strip("/")
    filename = (filename or "").strip()
    if not repo_id or not filename.lower().endswith(".gguf"):
        return {"ok": False, "error": "فقط فایل .gguf — repo_id و filename لازم است"}
    dest = models_dir() / Path(filename).name
    url = f"https://huggingface.co/{repo_id}/resolve/main/{filename}"
    # also try /resolve/main/ with URL-encoded path segments
    try:
        def _report(frac: float, msg: str) -> None:
            if not progress:
                return
            try:
                # support old signature progress(str)
                import inspect
                if callable(progress):
                    try:
                        progress(frac, msg)  # type: ignore
                    except TypeError:
                        progress(msg)  # type: ignore
            except Exception:
                pass

        _report(0.0, f"اتصال… {filename}")
        req = urllib.request.Request(url, headers={"User-Agent": "Elf-Ranr/4.26"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            total = resp.headers.get("Content-Length")
            total_i = int(total) if total and str(total).isdigit() else 0
            tmp = dest.with_suffix(dest.suffix + ".part")
            read = 0
            chunk = 1024 * 256
            with open(tmp, "wb") as out:
                while True:
                    buf = resp.read(chunk)
                    if not buf:
                        break
                    out.write(buf)
                    read += len(buf)
                    if total_i > 0:
                        frac = min(0.99, read / total_i)
                        mb = read / (1024 * 1024)
                        tot_mb = total_i / (1024 * 1024)
                        _report(frac, f"{mb:.1f} / {tot_mb:.1f} MB")
                    else:
                        _report(0.5, f"{read / (1024 * 1024):.1f} MB …")
            tmp.replace(dest)
        sz = dest.stat().st_size
        if sz < 1_000_000:
            dest.unlink(missing_ok=True)
            return {"ok": False, "error": f"فایل خیلی کوچک است ({sz} bytes) — نام یا ریپو اشتباه؟"}
        _report(1.0, f"تمام — {sz / (1024 * 1024):.1f} MB")
        return {"ok": True, "path": str(dest), "bytes": sz}
    except Exception as e:
        return {"ok": False, "error": str(e)}
