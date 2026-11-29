# -*- coding: utf-8 -*-
"""Headless model engine — llama-cpp in-process, or llama-server.exe on Win7."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from model_meta import read_gguf_metadata, estimate_ram_gb
from app_logging import get_logger

log = get_logger("engine")


def is_legacy_windows() -> bool:
    """Win7 (6.1) + Win8.0 (6.2) = legacy (Python 3.8, server-first, small ctx).
    Win8.1 (6.3) + Win10 + Win11 = modern (Python 3.11).
    Order: env GGUF_OS_CLASS → profiles/os_class.txt → sys.getwindowsversion.
    """
    if not sys.platform.startswith("win"):
        return False
    cls = (os.environ.get("GGUF_OS_CLASS") or "").strip().lower()
    if cls == "legacy":
        return True
    if cls == "modern":
        return False
    # profiles written by install_detect_windows.bat
    try:
        from config_loader import ROOT as _ROOT
        p = _ROOT / "profiles" / "os_class.txt"
        if p.is_file():
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for line in txt.splitlines():
                if line.strip().upper().startswith("GGUF_OS_CLASS="):
                    val = line.split("=", 1)[-1].strip().lower()
                    if val == "legacy":
                        return True
                    if val == "modern":
                        return False
    except Exception:
        pass
    try:
        v = sys.getwindowsversion()
        return (int(v.major), int(v.minor)) <= (6, 2)
    except Exception:
        return False


def default_threads() -> int:
    n = os.cpu_count() or 4
    if is_legacy_windows():
        return max(1, min(4, n - 1 if n > 2 else n))
    return max(2, min(16, n - 1 if n > 2 else n))


def default_batch(n_ctx: int) -> int:
    if is_legacy_windows():
        return 128 if n_ctx <= 2048 else 256
    if n_ctx <= 2048:
        return 256
    if n_ctx <= 4096:
        return 512
    return min(1024, max(256, n_ctx // 8))


def safe_ctx_for_system(requested: int, model_size_bytes: int = 0) -> int:
    req = max(512, int(requested or 2048))
    if is_legacy_windows():
        # Hard cap for Win7/8.0 stability (RAM + old llama builds)
        return min(req, 2048)
    if model_size_bytes and model_size_bytes < 800_000_000:
        req = min(req, 4096)
    return req


class LocalEngine:
    def __init__(self):
        self.llm = None
        self.model_path: Path | None = None
        self.n_gpu_layers = 0
        self.n_ctx = 2048 if is_legacy_windows() else 4096
        self.n_threads = default_threads()
        self.n_batch = 256
        self.meta: dict[str, Any] = {}
        self.load_opts: dict[str, Any] = {}
        self.backend: str = "none"  # llama_cpp | server | http | none
        self.http_base: str = "http://127.0.0.1:8080"
        self._server_last_error: dict[str, Any] | None = None

    def inspect(self, path: Path | str) -> dict[str, Any]:
        meta = read_gguf_metadata(path)
        est = estimate_ram_gb(meta.get("size_bytes") or 0, self.n_ctx, self.n_gpu_layers)
        meta["estimate"] = est
        meta["legacy_windows"] = is_legacy_windows()
        return meta

    def load(
        self,
        path: Path,
        n_ctx: int = 4096,
        n_gpu_layers: int = 0,
        n_threads: int | None = None,
        n_batch: int | None = None,
        use_mmap: bool = True,
        use_mlock: bool = False,
        flash_attn: bool | None = None,
    ) -> str:
        path = Path(path)
        if not path.exists():
            return f"فایل/پوشه مدل پیدا نشد:\n{path}"

        # Multi-format routing
        try:
            from model_formats import detect_format
        except Exception:
            detect_format = lambda p: "gguf" if str(p).lower().endswith(".gguf") else None
        fmt = None
        if path.is_dir():
            fmt = "safetensors"  # HF-style directory
        else:
            fmt = detect_format(path) or ("gguf" if path.suffix.lower() == ".gguf" else None)
        if fmt and fmt != "gguf":
            if is_legacy_windows():
                return (
                    "روی ویندوز ۷/۸ فقط فرمت GGUF پشتیبانی می‌شود.\n"
                    "مدل .gguf را در models بگذارید (مثلاً Q4_K_M)."
                )
            return self._load_alt_format(path, fmt, n_ctx=n_ctx, n_threads=n_threads)

        if not path.is_file():
            return f"فایل مدل پیدا نشد:\n{path}"

        size_b = path.stat().st_size
        n_ctx_safe = safe_ctx_for_system(int(n_ctx or 2048), size_b)
        if n_threads is None:
            try:
                from hardware_detect import optimize_for_model
                _opt = optimize_for_model(model_size_bytes=size_b, prefer_gpu=not is_legacy_windows())
                _rec = _opt.get("recommended") or {}
                n_threads = int(_rec.get("n_threads") or default_threads())
                if not n_batch:
                    n_batch = int(_rec.get("n_batch") or 0) or None
                # only auto-fill n_gpu if caller left 0 and not legacy and cuda wants layers
                if int(n_gpu_layers or 0) == 0 and not is_legacy_windows():
                    s_ngl = int(_rec.get("n_gpu_layers") or 0)
                    if s_ngl:
                        n_gpu_layers = s_ngl
                if int(n_ctx or 0) in (0, 4096):
                    n_ctx = int(_rec.get("n_ctx") or n_ctx or 4096)
            except Exception:
                n_threads = default_threads()
        n_thr = max(1, int(n_threads if n_threads is not None else default_threads()))
        self._server_last_error = None

        # 1) Win7 / forced: external llama-server.exe (Win7-compatible builds e.g. Amengh)
        _use_srv = False
        try:
            from config_loader import ROOT as _ROOT_S
            _use_srv = (_ROOT_S / "profiles" / "use_server.flag").is_file()
        except Exception:
            pass
        if is_legacy_windows() or os.environ.get("GGUF_FORCE_SERVER") == "1" or _use_srv:
            try:
                from engine_server import start_server, find_llama_server, server_base

                if find_llama_server() is None:
                    self._server_last_error = {
                        "ok": False,
                        "error": "llama-server.exe در bin\\ پیدا نشد",
                        "hint": (
                            "از فورک سازگار با Win7 بسازید یا کپی کنید:\n"
                            "https://github.com/Amengh/llama.cpp-windows7\n"
                            "CMake 3.19.x + MinGW-w64 یا VS2019 → llama-server.exe را در bin\\ بگذارید"
                        ),
                    }
                    log.warning("llama-server.exe missing")
                else:
                    res = start_server(
                        path,
                        n_ctx=min(n_ctx_safe, 2048) if is_legacy_windows() else n_ctx_safe,
                        n_threads=n_thr,
                        n_gpu_layers=0 if is_legacy_windows() else int(n_gpu_layers or 0),
                    )
                    if res.get("ok"):
                        self.backend = "server"
                        self.http_base = res.get("base") or server_base(res.get("port"))
                        self.model_path = path
                        self.llm = object()
                        self.n_ctx = min(n_ctx_safe, 2048) if is_legacy_windows() else n_ctx_safe
                        self.n_gpu_layers = 0 if is_legacy_windows() else int(n_gpu_layers or 0)
                        self.n_threads = n_thr
                        self.meta = read_gguf_metadata(path)
                        self.load_opts = {"backend": "server", **{k: res.get(k) for k in ("port", "exe", "pid") if k in res}}
                        log.info("server backend ok port=%s model=%s", res.get("port"), path.name)
                        return ""
                    self._server_last_error = res
                    log.warning("server backend failed: %s", res.get("error"))
            except Exception as e:
                self._server_last_error = {"ok": False, "error": str(e)}
                log.warning("server backend exception: %s", e)

        # 2) Existing server already up
        if os.environ.get("GGUF_USE_EXISTING_SERVER") == "1":
            try:
                from engine_server import health, server_base
                if health():
                    self.backend = "server"
                    self.http_base = server_base()
                    self.model_path = path
                    self.llm = object()
                    self.n_ctx = n_ctx_safe
                    return ""
            except Exception:
                pass

        # 3) In-process llama-cpp-python (prefer skip on legacy when server-only flag)
        legacy = is_legacy_windows()
        force_server = False
        try:
            from config_loader import ROOT as _R
            force_server = (_R / "profiles" / "use_server.flag").is_file() or (
                _R / "bin" / "use_server.flag"
            ).is_file()
        except Exception:
            force_server = False
        if legacy and force_server:
            return self._no_backend_message(
                "حالت Win7: فقط llama-server\n"
                "llama-server-win7.exe را در bin\\ بگذارید یا use_server.flag را بردارید."
            )
        try:
            from llama_cpp import Llama
        except ImportError:
            if legacy:
                return self._no_backend_message(
                    "روی ویندوز ۷ llama-cpp در دسترس نیست.\n"
                    "llama-server سازگار Win7 را در bin\\ قرار دهید (مثلاً llama-server-win7.exe)."
                )
            return self._no_backend_message("llama-cpp-python نصب نیست")
        except Exception as e:
            return self._friendly_dll_error(e)
        try:
            # don't stop a working server unless switching
            if self.backend != "server":
                self.unload()
            self.meta = read_gguf_metadata(path)
            if legacy:
                n_gpu_layers = 0
                try:
                    from memory_defaults import recommended_load_params
                    _rp = recommended_load_params(legacy=True)
                    if not n_batch:
                        n_batch = int(_rp.get("n_batch") or 128)
                    if n_threads is None or int(n_threads or 0) <= 0:
                        n_thr = int(_rp.get("n_threads") or default_threads())
                    else:
                        n_thr = int(n_threads)
                    n_ctx = safe_ctx_for_system(
                        min(int(n_ctx or _rp.get("n_ctx") or 1024), int(_rp.get("n_ctx") or 1536)),
                        size_b,
                    )
                except Exception:
                    n_ctx = safe_ctx_for_system(min(int(n_ctx or 1024), 1536), size_b)
                    n_thr = int(n_threads) if n_threads else default_threads()
                    if not n_batch:
                        n_batch = 128
                use_mlock = False
                flash_attn = False
            else:
                n_ctx = safe_ctx_for_system(int(n_ctx or 4096), size_b)

            self.n_ctx = int(n_ctx)
            # Auto GPU layers + KV quant when not forced and not legacy
            try:
                from gpu_autotune import detect_vram_gb, auto_n_gpu_layers, kv_quant_params
                _vram = detect_vram_gb()
                if not legacy and int(n_gpu_layers or 0) == 0:
                    n_gpu_layers = auto_n_gpu_layers(size_b, _vram, legacy=False)
                self._kv_quant = kv_quant_params(_vram, legacy=legacy)
            except Exception:
                self._kv_quant = {}
            self.n_gpu_layers = int(n_gpu_layers or 0)
            self.n_threads = n_thr
            self.n_batch = int(n_batch if n_batch is not None else default_batch(self.n_ctx))

            base: dict[str, Any] = dict(
                model_path=str(path.resolve()),
                n_ctx=self.n_ctx,
                n_gpu_layers=self.n_gpu_layers,
                n_threads=self.n_threads,
                verbose=False,
            )
            if use_mmap:
                base["use_mmap"] = True

            optional_keys: list[tuple[str, Any]] = []
            if not legacy:
                optional_keys.extend(
                    [
                        ("n_batch", self.n_batch),
                        ("use_mlock", bool(use_mlock)),
                        ("logits_all", False),
                        ("embedding", False),
                    ]
                )
                if self.n_gpu_layers != 0:
                    optional_keys.append(("offload_kqv", True))
                if flash_attn is True:
                    optional_keys.append(("flash_attn", True))
                # KV cache quant (binding-dependent; TypeError falls back)
                _kv = getattr(self, "_kv_quant", None) or {}
                if _kv.get("type_k"):
                    optional_keys.append(("type_k", _kv["type_k"]))
                if _kv.get("type_v"):
                    optional_keys.append(("type_v", _kv["type_v"]))
            else:
                optional_keys.append(("n_batch", self.n_batch))

            last_err: Exception | None = None
            acc = dict(base)
            for k, val in optional_keys:
                acc[k] = val
            attempts = [dict(acc), dict(base)]

            for attempt in attempts:
                try:
                    log.info("Llama try keys=%s", sorted(attempt.keys()))
                    self.llm = Llama(**attempt)
                    self.load_opts = dict(attempt)
                    last_err = None
                    break
                except TypeError as e:
                    last_err = e
                    continue
                except OSError as e:
                    last_err = e
                    break
                except Exception as e:
                    last_err = e
                    if self._is_win_entry_error(e):
                        break
                    continue

            if self.llm is None:
                raise last_err or RuntimeError("load failed")

            self.model_path = path
            self.backend = "llama_cpp"
            log.info(
                "loaded %s ngl=%s ctx=%s threads=%s backend=llama_cpp",
                path.name, self.n_gpu_layers, self.n_ctx, self.n_threads,
            )
            return ""
        except Exception as e:
            self.llm = None
            self.model_path = None
            self.backend = "none"
            return self._friendly_dll_error(e)

    def _no_backend_message(self, extra: str = "") -> str:
        parts = [extra] if extra else []
        se = self._server_last_error
        if se:
            parts.append(f"[llama-server] {se.get('error')}")
            if se.get("hint"):
                parts.append(str(se.get("hint")))
        parts.append(
            "برای ویندوز ۷:\n"
            "۱) scripts\\fix_llama_win7.bat را اجرا کنید (نسخه 0.2.20)\n"
            "۲) یا llama-server سازگار Win7 را در bin\\ بگذارید\n"
            "۳) دوباره لود را بزنید"
        )
        return "\n".join(p for p in parts if p)

    def _is_win_entry_error(self, e: Exception) -> bool:
        msg = str(e).lower()
        return any(
            x in msg
            for x in (
                "setthreadinformation", "entry point", "kernel32",
                "procedure entry point", "0xc000001d", "c000001d",
                "-1073741795", "illegal instruction", "failed to load shared library",
                "winerror 127", "procedure could not be found",
            )
        )

    def _friendly_dll_error(self, e: Exception) -> str:
        msg = str(e)
        low = msg.lower()
        log.error("load failed: %s", msg)
        if self._is_win_entry_error(e) or "failed to load shared library" in low:
            try:
                from config_loader import ROOT
                fp = Path(ROOT) / "profiles" / "need_win7_llama.flag"
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("SetThreadInformation", encoding="utf-8")
            except Exception:
                pass
            text = (
                "ناسازگاری با ویندوز ۷ (KERNEL32 / SetThreadInformation).\n"
                "کتابخانهٔ llama-cpp-python یا DLL همراه آن برای ویندوز ۸+ ساخته شده است.\n\n"
                "راه‌حل‌ها:\n"
                "۱) یک‌بار اجرا کنید: scripts\\fix_llama_win7.bat\n"
                "   یا: python38\\python.exe -m pip install \"llama-cpp-python==0.2.20\" --force-reinstall\n"
                "۲) برنامه را کامل ببندید و RUN_GUI.bat را دوباره باز کنید\n"
                "   سپس لود با ctx=1024 و GPU layers=0\n"
                "۳) یا llama-server سازگار Win7 در bin\\ (Amengh/llama.cpp-windows7)\n"
                "۴) یا روی ویندوز ۱۰/۱۱ لود کنید\n"
            )
            se = self._server_last_error
            if se and se.get("error"):
                text += f"\n[وضعیت llama-server] {se.get('error')}\n"
            text += f"\nجزئیات: {msg}"
            return text
        if "out of memory" in low or "oom" in low:
            return "حافظه کافی نیست. ctx را کم کنید (مثلاً 1024) و GPU=0.\n" + msg
        if "cuda" in low:
            return "مشکل GPU — n_gpu_layers=0.\n" + msg
        return msg

    def unload(self) -> None:
        if self.llm is not None:
            log.info("unload %s backend=%s", self.model_path, self.backend)
        if self.backend == "server":
            try:
                from engine_server import stop_server
                stop_server()
            except Exception:
                pass
        self.llm = None
        self.model_path = None
        self.meta = {}
        self.load_opts = {}
        self.backend = "none"
        try:
            import gc
            gc.collect()
        except Exception:
            pass

    def _load_alt_format(self, path: Path, fmt: str, n_ctx: int = 2048, n_threads: int | None = None) -> str:
        """Load safetensors / pytorch / onnx via optional backends."""
        self.unload()
        n_thr = max(1, int(n_threads or default_threads()))
        self.n_threads = n_thr
        self.n_ctx = max(512, int(n_ctx or 2048))
        if fmt in ("safetensors", "pytorch"):
            return self._load_transformers(path)
        if fmt == "onnx":
            return self._load_onnx(path)
        return f"فرمت پشتیبانی‌نشده: {fmt}"

    def _load_transformers(self, path: Path) -> str:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except Exception as e:
            return (
                "برای .safetensors / .pt نیاز به بسته‌های اختیاری است:\n"
                "  pip install torch transformers accelerate sentencepiece\n"
                f"جزئیات: {e}"
            )
        try:
            model_id = str(path.resolve())
            # single weight file: use parent if config.json exists
            load_id = model_id
            if path.is_file():
                parent = path.parent
                if (parent / "config.json").is_file():
                    load_id = str(parent.resolve())
                else:
                    return (
                        "فایل .safetensors/.pt به‌تنهایی معمولاً کافی نیست.\n"
                        "پوشهٔ کامل مدل HuggingFace را بگذارید (شامل config.json و tokenizer)."
                    )
            tok = AutoTokenizer.from_pretrained(load_id, trust_remote_code=True)
            model = AutoModelForCausalLM.from_pretrained(
                load_id,
                trust_remote_code=True,
                torch_dtype=getattr(torch, "float16", torch.float32) if torch.cuda.is_available() else torch.float32,
                device_map="auto" if torch.cuda.is_available() else None,
                low_cpu_mem_usage=True,
            )
            if not torch.cuda.is_available():
                model = model.to("cpu")
            self.llm = {"type": "transformers", "model": model, "tokenizer": tok}
            self.model_path = path
            self.backend = "transformers"
            self.meta = {"format": "transformers", "path": load_id}
            log.info("loaded transformers %s", load_id)
            return ""
        except Exception as e:
            self.llm = None
            self.backend = "none"
            return f"خطا در بارگذاری Transformers:\n{e}"

    def _load_onnx(self, path: Path) -> str:
        # Prefer onnxruntime-genai when available
        try:
            import onnxruntime_genai as og  # type: ignore
            model = og.Model(str(path.parent if path.suffix.lower() == ".onnx" else path))
            self.llm = {"type": "onnx_genai", "model": model}
            self.model_path = path
            self.backend = "onnx"
            self.meta = {"format": "onnx_genai"}
            log.info("loaded onnx_genai %s", path)
            return ""
        except Exception:
            pass
        try:
            import onnxruntime as ort
            sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
            self.llm = {"type": "onnx", "session": sess}
            self.model_path = path
            self.backend = "onnx"
            self.meta = {"format": "onnxruntime", "inputs": [i.name for i in sess.get_inputs()]}
            log.info("loaded onnxruntime %s", path)
            return (
                "ONNX با onnxruntime لود شد؛ تولید متن کامل فقط برای مدل‌های genai استاندارد است.\n"
                "در صورت امکان از .gguf یا پوشه HF استفاده کنید."
            )
        except Exception as e:
            return (
                "برای .onnx نصب کنید:\n"
                "  pip install onnxruntime\n"
                "یا برای تولید متن: pip install onnxruntime-genai\n"
                f"جزئیات: {e}"
            )

    def _chat_transformers(self, messages, temperature=0.7, max_tokens=1024, stream=False):
        import torch
        pack = self.llm
        model = pack["model"]
        tok = pack["tokenizer"]
        # simple chat template
        try:
            prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        except Exception:
            parts = []
            for m in messages:
                parts.append(f"{m.get('role', 'user')}: {m.get('content', '')}")
            parts.append("assistant:")
            prompt = "\n".join(parts)
        inputs = tok(prompt, return_tensors="pt")
        if torch.cuda.is_available():
            inputs = {k: v.cuda() for k, v in inputs.items()}
        with torch.no_grad():
            out = model.generate(
                **inputs,
                max_new_tokens=int(max_tokens or 256),
                do_sample=float(temperature or 0) > 0.05,
                temperature=max(0.01, float(temperature or 0.7)),
                pad_token_id=getattr(tok, "eos_token_id", None),
            )
        gen = out[0][inputs["input_ids"].shape[-1]:]
        text = tok.decode(gen, skip_special_tokens=True)
        if stream:
            # emulate stream API used by hub
            def _gen():
                yield {"choices": [{"delta": {"content": text}}]}
            return _gen()
        return {"choices": [{"message": {"content": text}}]}


    def chat(
        self,
        messages,
        temperature=0.7,
        max_tokens=1024,
        top_p=0.9,
        top_k: int = 40,
        repeat_penalty: float = 1.08,
        stream=True,
    ):
        if self.backend == "transformers" and isinstance(self.llm, dict):
            return self._chat_transformers(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream,
            )
        if self.backend == "onnx":
            raise RuntimeError(
                "تولید متن ONNX محدود است. مدل را به GGUF تبدیل کنید یا از onnxruntime-genai با مدل سازگار استفاده کنید."
            )
        if self.backend in ("server", "http"):
            if is_legacy_windows():
                max_tokens = min(int(max_tokens or 256), 512)
            try:
                from engine_server import chat_http
                return chat_http(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    top_p=top_p,
                )
            except Exception:
                from engine_http import chat_completions
                return chat_completions(
                    messages,
                    base=self.http_base,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    top_p=top_p,
                    stream=bool(stream),
                )
        if not self.llm:
            raise RuntimeError("مدلی لود نشده")
        if is_legacy_windows():
            max_tokens = min(int(max_tokens or 256), 384)
        kwargs = dict(
            messages=messages,
            temperature=float(temperature),
            max_tokens=int(max_tokens),
            top_p=float(top_p),
            stream=stream,
        )
        for key, val in (("top_k", int(top_k)), ("repeat_penalty", float(repeat_penalty))):
            kwargs[key] = val
        try:
            return self.llm.create_chat_completion(**kwargs)
        except TypeError:
            kwargs.pop("top_k", None)
            try:
                return self.llm.create_chat_completion(**kwargs)
            except TypeError:
                kwargs.pop("repeat_penalty", None)
                return self.llm.create_chat_completion(**kwargs)

    def performance_summary(self) -> str:
        if not self.model_path:
            return "مدلی لود نشده"
        extra = f" | backend={self.backend}"
        if is_legacy_windows():
            extra += " | Win7"
        return (
            f"{self.model_path.name} | ctx={self.n_ctx} | "
            f"threads={self.n_threads} | ngl={self.n_gpu_layers}{extra}"
        )
