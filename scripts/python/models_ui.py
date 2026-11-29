"""
models_ui.py — صفحه مدل‌ها و لود
Team:  · 
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path
from typing import Any

try:
    import customtkinter as ctk
except Exception:
    ctk = None  # type: ignore

try:
    from tkinter import messagebox, filedialog, simpledialog
except Exception:
    messagebox = filedialog = simpledialog = None  # type: ignore

from agent_tools import execute_tool
from config_loader import ROOT, list_models, load_ini, save_ini, models_dir, workspace_dir
try:
    from memory_defaults import recommended_load_params
except Exception:
    def recommended_load_params(legacy=False):
        return {"n_ctx": 2048 if legacy else 4096, "n_gpu_layers": 0}
from pathlib import Path as _P


def _ui(key, default="#151c2c"):
    return (UI or {}).get(key, default)

UI: dict = {"card": "#151c2c", "panel": "#0b1220", "accent": "#a3e635", "muted": "#9ca3af", "border": "#1f2937", "danger": "#ef4444", "nav_active": "#1a2332", "nav_hover": "#1e293b"}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


class ModelsUIMixin:
    def _build_models_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["models"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(2, weight=1)

        hdr = ctk.CTkFrame(fr, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkLabel(hdr, text="مدیریت مدل‌ها", font=ui_font(18, "bold")).pack(anchor="w")
        ctk.CTkLabel(hdr, text="GGUF · SafeTensors · ONNX · PT/PTH — در models بگذارید، سپس «لود». Win7: ترجیحاً GGUF، ctx=2048", text_color=_ui("muted"), font=ui_font(12)).pack(anchor="w")
        row = ctk.CTkFrame(fr, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=4)
        ctk.CTkButton(row, text="➕  افزودن مدل…", fg_color=_ui("accent"), command=self._add_model).pack(side="left", padx=4)
        ctk.CTkButton(row, text="📂  باز کردن پوشه models", command=self._open_models_folder).pack(side="left", padx=4)
        ctk.CTkButton(row, text="🔄  تازه‌سازی", command=self._refresh_models_ui).pack(side="left", padx=4)
        ctk.CTkButton(row, text="تعمیر Win7", fg_color=_ui("warn"), text_color="#111", command=self._repair_llama_win7).pack(side="left", padx=4)
        ctk.CTkButton(row, text="تخلیه مدل", fg_color="#555", command=self._unload_model).pack(side="left", padx=4)
        ctk.CTkButton(row, text="اطلاعات مدل", command=self._inspect_selected).pack(side="left", padx=4)
        ctk.CTkButton(row, text="پیشنهاد لود", command=self._advise_load_btn).pack(side="left", padx=4)
        ctk.CTkButton(row, text="تشخیص سخت‌افزار", command=self._show_hardware).pack(side="left", padx=4)
        ctk.CTkButton(row, text="بهینه خودکار", fg_color=UI["accent2"], command=self._auto_tune_load).pack(side="left", padx=4)
        self.models_filter = ctk.CTkEntry(row, placeholder_text="جستجو: gguf / safetensors / onnx…", width=180)
        self.models_filter.pack(side="right", padx=4)
        self._filter_after = None
        self.models_filter.bind("<KeyRelease>", self._on_models_filter_key)

        self.models_list = ctk.CTkScrollableFrame(fr)
        self.models_list.grid(row=2, column=0, sticky="nsew", pady=8)

        row2 = ctk.CTkFrame(fr, fg_color="transparent")
        row2.grid(row=3, column=0, sticky="ew")
        ctk.CTkLabel(row2, text="ctx").pack(side="left")
        self.ctx_var = ctk.StringVar(value=str(self.cfg.get("ctx_size") or 4096))
        ctk.CTkEntry(row2, textvariable=self.ctx_var, width=80).pack(side="left", padx=4)
        ctk.CTkLabel(row2, text="GPU layers").pack(side="left", padx=(12, 0))
        self.ngl_var = ctk.StringVar(value=str(self.cfg.get("n_gpu_layers") or 0))
        ctk.CTkEntry(row2, textvariable=self.ngl_var, width=60).pack(side="left", padx=4)
        ctk.CTkButton(row2, text="CPU", width=50, fg_color="#555", command=lambda: self.ngl_var.set("0")).pack(side="left", padx=2)
        ctk.CTkButton(row2, text="GPU ۲۰", width=60, command=lambda: self.ngl_var.set("20")).pack(side="left", padx=2)
        ctk.CTkButton(row2, text="GPU ۳۵", width=60, command=lambda: self.ngl_var.set("35")).pack(side="left", padx=2)
        ctk.CTkButton(row2, text="همه GPU (-1)", width=100, fg_color="#6c5ce7", command=lambda: self.ngl_var.set("-1")).pack(side="left", padx=2)
        self.load_status = ctk.CTkLabel(fr, text="", text_color="gray")
        self.load_status.grid(row=4, column=0, sticky="w", pady=6)


    def _refresh_models_ui(self):
        for w in self.models_list.winfo_children():
            w.destroy()
        models = list_models()
        q = ""
        try:
            q = (self.models_filter.get() or "").strip().lower()
        except Exception:
            pass
        if q:
            models = [m for m in models if q in m.name.lower()]
        if not models:
            ctk.CTkLabel(
                self.models_list,
                text="هنوز مدلی نیست. «افزودن مدل» را بزنید یا فایل .gguf را در models\\ بگذارید.",
                text_color="#e94560",
            ).pack(anchor="w", pady=8)
            self.model_label.configure(text="مدل: —")
            self._refresh_topbar()
            return
        for p in models:
            mb = p.stat().st_size / (1024 * 1024)
            row = ctk.CTkFrame(self.models_list)
            row.pack(fill="x", pady=4, padx=4)
            # display name from sidecar if any
            try:
                from model_editor import load_meta
                _m = load_meta(p)
                label = f"{_m.get('display_name') or p.stem}  ·  {p.name}  ({mb:.1f} MB)"
            except Exception:
                label = f"{p.name}  ({mb:.1f} MB)"
            ctk.CTkLabel(row, text=label, anchor="w").pack(side="left", padx=8)
            ctk.CTkButton(row, text="لود", width=70, command=lambda path=p: self._load_model(path)).pack(side="right", padx=4)
            ctk.CTkButton(row, text="ویرایش", width=70, fg_color="#6c5ce7", command=lambda path=p: self._open_model_editor(path)).pack(side="right", padx=4)
            ctk.CTkButton(row, text="حذف", width=70, fg_color="#555", command=lambda path=p: self._delete_model(path)).pack(
                side="right", padx=4
            )
        if self.engine.model_path:
            self.model_label.configure(text=f"مدل: {self.engine.model_path.name}")
            self._refresh_topbar()


    def _add_model(self):
        paths = filedialog.askopenfilenames(
            title="انتخاب فایل‌های GGUF",
            filetypes=[("GGUF models", "*.gguf *.safetensors *.onnx *.pt *.pth"), ("All files", "*.*")],
        )
        if not paths:
            return
        dest_dir = ROOT / "models"
        dest_dir.mkdir(parents=True, exist_ok=True)
        copied = []
        for src in paths:
            src_p = Path(src)
            dest = dest_dir / src_p.name
            try:
                shutil.copy2(src_p, dest)
                copied.append(src_p.name)
            except Exception as e:
                messagebox.showerror("خطا", f"کپی ناموفق {src_p.name}:\n{e}")
        self._refresh_models_ui()
        if copied:
            messagebox.showinfo("افزودن مدل", "کپی شد:\n" + "\n".join(copied))
            self.load_status.configure(text=f"{len(copied)} فایل اضافه شد")


    def _open_models_folder(self):
        import os
        import subprocess
        d = ROOT / "models"
        d.mkdir(parents=True, exist_ok=True)
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(d))
            else:
                subprocess.Popen(["xdg-open", str(d)])
        except Exception as e:
            messagebox.showerror("خطا", str(e))


    def _delete_model(self, path: Path):
        if not messagebox.askyesno("حذف", f"حذف شود؟\n{path.name}"):
            return
        try:
            if self.engine.model_path and self.engine.model_path.resolve() == path.resolve():
                self.engine.unload()
                self.model_label.configure(text="مدل: —")
                self._refresh_topbar()
            path.unlink()
            self._refresh_models_ui()
        except Exception as e:
            messagebox.showerror("خطا", str(e))


    def _load_model(self, path: Path):
        try:
            from model_meta import read_gguf_metadata
            meta = read_gguf_metadata(path)
            self.set_status(f"لود… {Path(path).name} ({meta.get('size_gb')} GB)")
            self._selected_model = Path(path)
        except Exception:
            self._selected_model = Path(path)
        if self._model_loading:
            return
        self._model_loading = True
        # apply per-model sidecar settings if present
        try:
            from model_editor import load_meta, meta_path_for
            if meta_path_for(path).exists():
                m = load_meta(path)
                if hasattr(self, "ctx_var") and m.get("n_ctx"):
                    self.ctx_var.set(str(m.get("n_ctx")))
                if hasattr(self, "ngl_var") and m.get("n_gpu_layers") is not None:
                    self.ngl_var.set(str(m.get("n_gpu_layers")))
                if m.get("system_prompt"):
                    self.system_prompt = str(m.get("system_prompt"))
                for key, attr in (("temperature", "temperature"), ("max_tokens", "max_tokens"), ("top_p", "top_p")):
                    if m.get(key) is not None:
                        self.cfg[key] = str(m.get(key))
        except Exception:
            pass
        # auto-advise ctx/ngl if still defaults
        try:
            from load_advisor import suggest_load
            from engine import is_legacy_windows
            adv = suggest_load(path, prefer_gpu=True, preset="balanced")
            if hasattr(self, "ctx_var") and str(self.ctx_var.get()) in ("", "4096"):
                self.ctx_var.set(str(adv.get("suggested_ctx") or 4096))
            if hasattr(self, "ngl_var") and str(self.ngl_var.get()) in ("", "0"):
                self.ngl_var.set(str(adv.get("suggested_ngl") if adv.get("suggested_ngl") is not None else 0))
            # Windows 7: force safe CPU load
            if is_legacy_windows():
                if hasattr(self, "ngl_var"):
                    self.ngl_var.set("0")
                if hasattr(self, "ctx_var"):
                    try:
                        cur = int(str(self.ctx_var.get() or "2048"))
                    except Exception:
                        cur = 2048
                    self.ctx_var.set(str(min(cur, 2048)))
                self.cfg["n_batch"] = "128"
                self._adv_batch = 128
            self._adv_threads = adv.get("suggested_threads")
            self._adv_batch = adv.get("suggested_batch") if not is_legacy_windows() else 128
            if adv.get("suggested_threads"):
                self.cfg["threads"] = str(min(int(adv.get("suggested_threads") or 4), 4) if is_legacy_windows() else adv.get("suggested_threads"))
            if adv.get("suggested_batch") and not is_legacy_windows():
                self.cfg["n_batch"] = str(adv.get("suggested_batch"))
            est = (adv.get("estimate") or {})
            leg = " | Win7-safe" if is_legacy_windows() else ""
            self.load_status.configure(
                text=f"لود {path.name} | ctx={self.ctx_var.get()} ngl={self.ngl_var.get()}{leg}"
            )
        except Exception:
            self.load_status.configure(text=f"در حال لود {path.name}…")
        self.set_status(f"لود مدل: {path.name}")
        self.update_idletasks()

        def work():
            try:
                from engine import is_legacy_windows
                legacy = is_legacy_windows()
            except Exception:
                legacy = False
            err = self.engine.load(
                path,
                n_ctx=_safe_int(self.ctx_var.get(), int(recommended_load_params(legacy).get("n_ctx", 2048 if legacy else 4096)), 512, 131072),
                n_gpu_layers=0 if legacy else _safe_int(self.ngl_var.get(), 0, -1, 999),
                n_threads=_safe_int(self.cfg.get("threads") or getattr(self, "_adv_threads", None) or 0, 0, 0, 64) or None,
                n_batch=_safe_int(self.cfg.get("n_batch") or getattr(self, "_adv_batch", None) or 0, 0, 0, 4096) or None,
                use_mmap=True,
                use_mlock=False,
                flash_attn=False,
            )
            self.after(0, lambda: self._after_load(path, err))

        threading.Thread(target=work, daemon=True).start()


    def _after_load(self, path: Path, err: str):
        self._model_loading = False
        self._last_send_ts = 0.0
        self.term_cwd = workspace_dir()
        self._restored_session = False
        if err:
            self.load_status.configure(text=f"خطا: {err[:200]}")
            tip = err
            low = err.lower()
            win7_dll = any(
                x in low
                for x in (
                    "setthreadinformation", "kernel32", "entry point",
                    "0xc000001d", "c000001d", "-1073741795", "illegal instruction",
                )
            )
            if win7_dll:
                tip = (
                    err
                    + "\n\n────────\n"
                    + "تعمیر خودکار Win7: دکمه Yes را بزنید تا scripts\\fix_llama_win7.bat / pip 0.2.20 اجرا شود."
                )
                try:
                    if messagebox.askyesno(
                        "لود مدل — ناسازگاری Win7",
                        tip[:2200] + "\n\nتعمیر خودکار الان اجرا شود؟",
                    ):
                        self._repair_llama_win7()
                        return
                except Exception:
                    pass
                messagebox.showerror("لود مدل", tip[:2500])
            elif "حافظه" in err or "memory" in low or "cuda" in low:
                tip = err + "\n\nپیشنهاد: GPU layers = 0 و ctx=2048"
                messagebox.showerror("لود مدل", tip[:2500])
            else:
                messagebox.showerror("لود مدل", tip[:2500])
        else:
            ngl = getattr(self.engine, "n_gpu_layers", 0)
            gpu_txt = "CPU" if ngl == 0 else ("همه GPU" if ngl < 0 else f"{ngl} لایه GPU")
            self.load_status.configure(text=f"لود شد: {path.name} | {gpu_txt}")
            self.model_label.configure(text=f"مدل: {path.name}")
            self._refresh_topbar()
            try:
                self.set_status(self.engine.performance_summary())
            except Exception:
                pass
            cfg = load_ini()
            cfg["model"] = path.name
            try:
                if hasattr(self, "ctx_var"):
                    cfg["ctx_size"] = str(_safe_int(self.ctx_var.get(), 4096, 512, 131072))
                if hasattr(self, "ngl_var"):
                    cfg["n_gpu_layers"] = str(_safe_int(self.ngl_var.get(), 0, -1, 999))
                self.cfg = cfg
                save_ini(cfg)
            except Exception:
                pass
            self.show_page("chat")
            self.set_status(f"مدل فعال: {path.name}")
            backend = getattr(self.engine, "backend", "")
            extra = ""
            if backend == "server":
                extra = "\nحالت: llama-server (مناسب Win7) · " + str(getattr(self.engine, "http_base", ""))
            elif backend == "llama_cpp":
                extra = "\nحالت: llama-cpp-python (داخل‌پردازه‌ای)"
            self._log_chat("system", f"مدل آماده است: {path.name}{extra}\nمی‌توانید در چت پیام بفرستید.")


    def _open_model_editor(self, path: Path):
        """ویرایش تنظیمات مدل (فایل جانبی JSON؛ وزن GGUF تغییر نمی‌کند)."""
        try:
            from model_editor import load_meta, save_meta, rename_model, meta_path_for
        except Exception as e:
            messagebox.showerror("ویرایش مدل", f"ماژول model_editor نیست:\n{e}")
            return
        path = Path(path)
        meta = load_meta(path)
        win = ctk.CTkToplevel(self)
        win.title(f"ویرایش مدل — {path.name}")
        win.geometry("720x640")
        win.transient(self)
        try:
            win.grab_set()
        except Exception:
            pass
        ctk.CTkLabel(win, text=f"فایل: {path.name}", font=ui_font(14, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        gg = meta.get("gguf") or {}
        ctk.CTkLabel(
            win,
            text=f"معماری: {gg.get('architecture') or '—'} | حجم: {gg.get('size_gb') or '—'} GB | ctx: {gg.get('context_length') or '—'}",
            text_color="gray",
        ).pack(anchor="w", padx=16)
        form = ctk.CTkScrollableFrame(win)
        form.pack(fill="both", expand=True, padx=12, pady=8)

        def add_entry(label, value):
            ctk.CTkLabel(form, text=label).pack(anchor="w", padx=4, pady=(8, 0))
            var = ctk.StringVar(value=str(value if value is not None else ""))
            ctk.CTkEntry(form, textvariable=var).pack(fill="x", padx=4)
            return var

        def add_text(label, value, height=90):
            ctk.CTkLabel(form, text=label).pack(anchor="w", padx=4, pady=(8, 0))
            box = ctk.CTkTextbox(form, height=height)
            box.pack(fill="x", padx=4)
            box.insert("1.0", str(value or ""))
            return box

        v_name = add_entry("نام نمایشی", meta.get("display_name"))
        v_ctx = add_entry("n_ctx", meta.get("n_ctx"))
        v_ngl = add_entry("n_gpu_layers", meta.get("n_gpu_layers"))
        v_thr = add_entry("n_threads (0=خودکار)", meta.get("n_threads"))
        v_temp = add_entry("temperature", meta.get("temperature"))
        v_max = add_entry("max_tokens", meta.get("max_tokens"))
        v_top = add_entry("top_p", meta.get("top_p"))
        v_rep = add_entry("repeat_penalty", meta.get("repeat_penalty"))
        v_sys = add_text("System Prompt این مدل", meta.get("system_prompt"), 100)
        v_notes = add_text("یادداشت", meta.get("notes"), 70)
        v_rename = add_entry("تغییر نام فایل .gguf", path.name)
        fav_var = ctk.BooleanVar(value=bool(meta.get("favorite")))
        ctk.CTkCheckBox(form, text="علاقه‌مندی", variable=fav_var).pack(anchor="w", padx=4, pady=8)
        ctk.CTkLabel(
            form,
            text="وزن باینری GGUF تغییر نمی‌کند؛ تنظیمات در *.gguf *.safetensors *.onnx *.pt *.pth.meta.json ذخیره می‌شود.",
            text_color="#e94560",
            wraplength=640,
        ).pack(anchor="w", padx=4, pady=6)

        def g(x):
            if isinstance(x, ctk.CTkTextbox):
                return x.get("1.0", "end").strip()
            return x.get()

        def on_save(close=True):
            data = {
                "display_name": g(v_name),
                "n_ctx": g(v_ctx),
                "n_gpu_layers": g(v_ngl),
                "n_threads": g(v_thr),
                "temperature": g(v_temp),
                "max_tokens": g(v_max),
                "top_p": g(v_top),
                "repeat_penalty": g(v_rep),
                "system_prompt": g(v_sys),
                "notes": g(v_notes),
                "favorite": bool(fav_var.get()),
            }
            res = save_meta(path, data)
            if not res.get("ok"):
                messagebox.showerror("ذخیره", res.get("error") or "خطا")
                return None
            new_name = (g(v_rename) or "").strip()
            final = path
            if new_name and new_name != path.name:
                r2 = rename_model(path, new_name)
                if not r2.get("ok"):
                    messagebox.showerror("تغییر نام", r2.get("error") or "خطا")
                    return None
                final = Path(r2.get("path") or path)
            try:
                self._refresh_models_ui()
            except Exception:
                pass
            if close:
                messagebox.showinfo("ذخیره", f"ذخیره شد\n{res.get('path')}")
                win.destroy()
            return final

        def on_save_load():
            final = on_save(close=False)
            if final is None:
                return
            win.destroy()
            self._load_model(Path(final))

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=10)
        ctk.CTkButton(bar, text="ذخیره", fg_color="#22c55e", command=lambda: on_save(True)).pack(side="right", padx=4)
        ctk.CTkButton(bar, text="ذخیره و لود", fg_color="#6c5ce7", command=on_save_load).pack(side="right", padx=4)
        ctk.CTkButton(bar, text="انصراف", fg_color="#555", command=win.destroy).pack(side="right", padx=4)
        ctk.CTkLabel(bar, text=str(meta_path_for(path)), text_color="gray").pack(side="left")

    # ---------- AGENT ----------

    def _try_autoload_model(self):
        """Load last model from config.ini if present."""
        name = (self.cfg.get("model") or "").strip()
        if not name:
            self.set_status("مدلی انتخاب نشده — از کشو «مدل‌ها» اضافه کنید")
            return
        path = ROOT / "models" / name
        if not path.exists():
            models = list_models()
            if models:
                path = models[0]
            else:
                self.set_status("هیچ فایل .gguf در models نیست")
                return
        self.set_status(f"لود خودکار: {path.name}…")
        self._load_model(path)


    def _on_models_filter_key(self, event=None):
        if self._filter_after is not None:
            try:
                self.after_cancel(self._filter_after)
            except Exception:
                pass
        self._filter_after = self.after(180, self._refresh_models_ui)

    

    def _unload_model(self):
        self.engine.unload()
        self.model_label.configure(text="مدل: —")
        self._refresh_topbar()
        self.set_status("مدل تخلیه شد")
        self.load_status.configure(text="مدل تخلیه شد")


    def _inspect_selected(self):
        """Preview GGUF metadata + RAM estimate without loading weights."""
        path = getattr(self, "_selected_model", None)
        if path is None:
            try:
                from config_loader import list_models
                models = list_models()
                if models:
                    path = models[0]
            except Exception:
                path = None
        if path is None:
            messagebox.showinfo("مدل", "مدلی انتخاب/موجود نیست")
            return
        path = Path(path)
        try:
            from model_meta import read_gguf_metadata, estimate_ram_gb
            from memory_defaults import recommended_load_params
            from engine import is_legacy_windows
            meta = read_gguf_metadata(path)
            legacy = is_legacy_windows()
            rec = recommended_load_params(legacy)
            est = estimate_ram_gb(meta.get("size_bytes") or 0, int(rec.get("n_ctx") or 2048), 0)
            lines = [
                f"نام: {path.name}",
                f"حجم: {meta.get('size_gb')} GB",
                f"معماری: {meta.get('architecture') or '—'}",
                f"context (متا): {meta.get('context_length') or '—'}",
                f"GGUF ver: {meta.get('gguf_version') or '—'}",
                "",
                f"پیشنهاد لود: ctx={rec.get('n_ctx')} | GPU layers={rec.get('n_gpu_layers')} | threads={rec.get('n_threads')}",
                f"برآورد RAM: {est}",
                f"حالت: {'Win7/8 امن' if legacy else 'مدرن'}",
                f"quant پیشنهادی: {(rec.get('quant_tip') or {}).get('prefer', 'Q4_K_M')}",
            ]
            if meta.get("error"):
                lines.append(f"خطا: {meta.get('error')}")
            messagebox.showinfo("اطلاعات مدل (بدون لود)", "\n".join(lines))
            try:
                if hasattr(self, "load_status"):
                    self.load_status.configure(text=f"متا: {path.name} | {meta.get('size_gb')}GB | ctx≈{rec.get('n_ctx')}")
            except Exception:
                pass
        except Exception as e:
            messagebox.showerror("اطلاعات مدل", str(e))

    def _advise_load_btn(self):
        models = list_models()
        path = self.engine.model_path or (models[0] if models else None)
        if not path:
            messagebox.showinfo("پیشنهاد", "مدلی نیست")
            return
        res = execute_tool("load_advise", {"path": str(path), "prefer_gpu": False})
        if res.get("ok"):
            self.ctx_var.set(str(res.get("suggested_ctx") or 4096))
            self.ngl_var.set(str(res.get("suggested_ngl") if res.get("suggested_ngl") is not None else 0))
        messagebox.showinfo("پیشنهاد لود", json.dumps(res, ensure_ascii=False, indent=2)[:1800])



    def _show_hardware(self):
        try:
            res = execute_tool("detect_hardware", {})
            messagebox.showinfo("سخت‌افزار", json.dumps(res, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("سخت‌افزار", str(e))


    def _auto_tune_load(self):
        models = list_models()
        if not models and not self.engine.model_path:
            messagebox.showinfo("بهینه", "اول یک مدل اضافه کنید")
            return
        path = self.engine.model_path or models[0]
        try:
            adv = execute_tool("optimize_model_load", {"path": str(path), "preset": "balanced", "prefer_gpu": True})
            rec = adv if adv.get("suggested_ctx") else adv
            # advisor tool returns suggest_load shape
            if hasattr(self, "ctx_var") and adv.get("suggested_ctx"):
                self.ctx_var.set(str(adv.get("suggested_ctx")))
            if hasattr(self, "ngl_var") and adv.get("suggested_ngl") is not None:
                self.ngl_var.set(str(adv.get("suggested_ngl")))
            msg = json.dumps(adv, ensure_ascii=False, indent=2)[:3000]
            messagebox.showinfo("بهینه خودکار", "مقادیر ctx/GPU روی فرم اعمال شد.\n\n" + msg)
            self.set_status("تنظیمات سخت‌افزاری اعمال شد")
        except Exception as e:
            messagebox.showerror("بهینه", str(e))


