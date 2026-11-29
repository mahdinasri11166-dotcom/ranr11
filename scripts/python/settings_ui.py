"""
settings_ui.py — تنظیمات و پروفایل
Team:  · 
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

try:
    import customtkinter as ctk
    _HAS_CTK = True
except Exception:
    ctk = None  # type: ignore
    _HAS_CTK = False

try:
    from tkinter import messagebox, filedialog, simpledialog
except Exception:
    messagebox = filedialog = simpledialog = None  # type: ignore


UI: dict = {"card": "#151c2c", "panel": "#0b1220", "accent": "#a3e635", "muted": "#9ca3af", "border": "#1f2937", "danger": "#ef4444", "nav_active": "#1a2332", "nav_hover": "#1e293b"}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


class SettingsUIMixin:
    def _build_settings_page(self):
        # note: mode buttons injected after frame create — see below

        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["settings"] = fr
        ctk.CTkLabel(fr, text="تنظیمات", font=ui_font(18, "bold")).pack(anchor="w", pady=8)
        ctk.CTkLabel(fr, text=f"مسیر نصب:\n{ROOT}", justify="left").pack(anchor="w", pady=4)
        ctk.CTkLabel(fr, text=f"Workspace:\n{workspace_dir()}", justify="left").pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="باز کردن workspace", command=lambda: self._open_path(workspace_dir())).pack(anchor="w", pady=6)
        ctk.CTkButton(fr, text="باز کردن models", command=lambda: self._open_path(ROOT / "models")).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="باز کردن bin", command=lambda: self._open_path(ROOT / "bin")).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="ویزارد اولین اجرا", command=self._launch_wizard).pack(anchor="w", pady=6)
        ctk.CTkButton(fr, text="پشتیبان سشن‌ها", command=self._backup_sessions).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="بازیابی بکاپ سشن", command=self._restore_backup).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="بررسی به‌روزرسانی", command=self._check_update).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="دانلود Setup جدید", command=self._download_update).pack(anchor="w", pady=4)
        ctk.CTkButton(fr, text="لاگ Audit ابزارها", command=self._show_audit).pack(anchor="w", pady=4)
        ctk.CTkLabel(fr, text="Router دو‌مدله", font=ctk.CTkFont(weight="bold")).pack(anchor="e", pady=(12, 2))
        self.router_sw = ctk.CTkSwitch(fr, text="فعال", command=self._toggle_router)
        self.router_sw.pack(anchor="e", pady=2)
        self.router_tool_var = ctk.StringVar(value=str(load_router_config().get("tool_model") or ""))
        ctk.CTkEntry(fr, textvariable=self.router_tool_var, placeholder_text="نام فایل مدل ابزار در models", width=320).pack(anchor="e", pady=4)
        ctk.CTkButton(fr, text="ذخیره Router", command=self._save_router_ui).pack(anchor="e", pady=4)
        ctk.CTkLabel(fr, text="تم ظاهر (فارسی RTL در برچسب‌ها)").pack(anchor="e", pady=(12, 2))
        self.theme_var = ctk.StringVar(value="dark")
        
        ctk.CTkOptionMenu(fr, variable=self.theme_var, values=["dark", "light", "system"], command=lambda m: ctk.set_appearance_mode(m)).pack(anchor="w", pady=4)

        ctk.CTkLabel(fr, text="یادگیری پیوسته", font=ui_font(14, "bold")).pack(anchor="e", pady=(16, 4))
        try:
            from continuous_learn import is_enabled, status as cl_status
            _cl_on = is_enabled()
            _cl_st = cl_status()
        except Exception:
            _cl_on, _cl_st = True, {}
        self.cl_var = ctk.BooleanVar(value=_cl_on)
        def _toggle_cl():
            try:
                from continuous_learn import set_enabled, status, refresh_rag, maybe_prepare_finetune
                set_enabled(bool(self.cl_var.get()))
                st = status()
                messagebox.showinfo("یادگیری", f"فعال={st.get('enabled')} | جفت‌ها={st.get('pairs')}\n{st.get('note')}")
            except Exception as e:
                messagebox.showerror("یادگیری", str(e))
        ctk.CTkSwitch(fr, text="ثبت هر چت/ابزار/فایل در دیتاست + دانش", variable=self.cl_var, command=_toggle_cl).pack(anchor="e", pady=4)
        ctk.CTkButton(fr, text="بازسازی RAG از دانش", command=lambda: messagebox.showinfo("RAG", str(__import__('continuous_learn').refresh_rag()))).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="پاک‌سازی کش", command=self._clear_all_cache).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="آمار کش / حافظه موقت", command=self._cache_stats_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="جدول Quant / GGUF", command=self._quant_guide_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="محاسبه alpha دقیق LoRA", command=self._alpha_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="پیشنهاد پارامتر LoRA", command=self._lora_recommend_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="وضعیت بسته‌های پایتون", command=self._pkg_status_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="وضعیت سیستم (Health)", command=self._show_system_health).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="گزارش Audit HTML", command=self._export_audit_report).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="آماده‌سازی QLoRA (4-bit)", command=self._prepare_qlora_ui).pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="آماده‌سازی LoRA (وقتی دیتاست کافی است)", command=lambda: messagebox.showinfo("LoRA", str(__import__('continuous_learn').maybe_prepare_finetune())[:2000])).pack(anchor="e", pady=2)
        ctk.CTkLabel(fr, text=f"جفت‌های آموزشی فعلی: {_cl_st.get('pairs', 0)}", text_color=UI["muted"]).pack(anchor="e")
        ctk.CTkLabel(fr, text="تاریخچه گفتگو (قابل تنظیم)", font=ui_font(14, "bold")).pack(anchor="e", pady=(16, 4))
        try:
            from session_store import session_prefs
            pref = session_prefs()
        except Exception:
            pref = {"max_sessions": 80, "max_messages_display": 400}
        self.max_sess_var = ctk.StringVar(value=str(pref.get("max_sessions", 80)))
        self.max_msg_var = ctk.StringVar(value=str(pref.get("max_messages_display", 400)))
        rowp = ctk.CTkFrame(fr, fg_color="transparent")
        rowp.pack(anchor="e", pady=4)
        ctk.CTkLabel(rowp, text="حداکثر تعداد چت").pack(side="right", padx=6)
        ctk.CTkEntry(rowp, textvariable=self.max_sess_var, width=80).pack(side="right")
        rowp2 = ctk.CTkFrame(fr, fg_color="transparent")
        rowp2.pack(anchor="e", pady=4)
        ctk.CTkLabel(rowp2, text="حداکثر پیام در نمایش").pack(side="right", padx=6)
        ctk.CTkEntry(rowp2, textvariable=self.max_msg_var, width=80).pack(side="right")
        ctk.CTkButton(fr, text="ذخیره تنظیمات تاریخچه", command=self._save_session_prefs).pack(anchor="e", pady=6)
        ctk.CTkButton(fr, text="کپی لاگ پشتیبانی", command=self._copy_support_log).pack(anchor="e", pady=4)

        ctk.CTkLabel(fr, text="API ابری (Grok / DeepSeek / Gemini / OpenAI)", font=ui_font(14, "bold")).pack(anchor="e", pady=(16, 4))
        try:
            from cloud_llm import load_cloud_cfg, PROVIDERS
            _cc = load_cloud_cfg()
        except Exception:
            _cc, PROVIDERS = {"provider": "openai", "model": "", "api_key": ""}, {"openai": {}, "grok": {}, "deepseek": {}, "gemini": {}}
        self.cloud_provider = ctk.StringVar(value=str(_cc.get("provider") or "openai"))
        ctk.CTkOptionMenu(fr, variable=self.cloud_provider, values=list(PROVIDERS.keys()) if PROVIDERS else ["openai", "grok", "deepseek", "gemini"]).pack(anchor="e", pady=2)
        self.cloud_model = ctk.CTkEntry(fr, placeholder_text="model id (خالی = پیش‌فرض)", width=320)
        self.cloud_model.pack(anchor="e", pady=2)
        if _cc.get("model"):
            self.cloud_model.insert(0, str(_cc.get("model")))
        self.cloud_key = ctk.CTkEntry(fr, placeholder_text="API Key (محلی ذخیره می‌شود)", width=320, show="*")
        self.cloud_key.pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="ذخیره تنظیمات ابری", command=self._save_cloud_cfg).pack(anchor="e", pady=4)
        ctk.CTkButton(fr, text="تست یک پیام ابری", command=self._test_cloud).pack(anchor="e", pady=2)
        ctk.CTkLabel(fr, text="دانلود GGUF از Hugging Face", font=ui_font(14, "bold")).pack(anchor="e", pady=(16, 4))
        self.hf_repo = ctk.CTkEntry(fr, placeholder_text="org/model", width=320)
        self.hf_repo.pack(anchor="e", pady=2)
        self.hf_file = ctk.CTkEntry(fr, placeholder_text="file.gguf", width=320)
        self.hf_file.pack(anchor="e", pady=2)
        ctk.CTkButton(fr, text="دانلود در models\\", command=self._hf_download_ui).pack(anchor="e", pady=4)
        self.hf_progress = ctk.CTkProgressBar(fr, width=320)
        self.hf_progress.pack(anchor="e", pady=4)
        self.hf_progress.set(0)
        self.hf_status = ctk.CTkLabel(fr, text="", text_color=UI["muted"])
        self.hf_status.pack(anchor="e")
        ctk.CTkLabel(fr, text="پیشنهاد quant بر اساس RAM", font=ui_font(14, "bold")).pack(anchor="e", pady=(16, 4))
        try:
            from memory_defaults import quant_advice_text
            from engine import is_legacy_windows
            tip = quant_advice_text(is_legacy_windows())
        except Exception:
            tip = "Q4_K_M برای اکثر سیستم‌ها مناسب است"
        ctk.CTkLabel(fr, text=tip, justify="right", text_color=UI["muted"]).pack(anchor="e", pady=4)


        
        ctk.CTkLabel(fr, text="حالت چت (ویندوز ۸/۱۰/۱۱ و همه)", font=ui_font(14, "bold")).pack(anchor="e", pady=(12, 4))
        mode_row = ctk.CTkFrame(fr, fg_color="transparent")
        mode_row.pack(anchor="e", pady=4)
        ctk.CTkButton(mode_row, text="خودکار", width=90, command=lambda: self._set_chat_mode("auto")).pack(side="right", padx=4)
        ctk.CTkButton(mode_row, text="با مدل", width=90, fg_color=UI["accent"], text_color="#0a0a0a",
                      command=lambda: self._set_chat_mode("model")).pack(side="right", padx=4)
        ctk.CTkButton(mode_row, text="بدون مدل", width=100, command=lambda: self._set_chat_mode("no_model")).pack(side="right", padx=4)
        ctk.CTkLabel(fr, text="خودکار: اگر مدل لود باشد با مدل، وگرنه RAG+وب+ابزار", text_color=UI["muted"], font=ui_font(12)).pack(anchor="e")

        ctk.CTkLabel(fr, text="پروفایل چت (دکمه‌ای)").pack(anchor="e", pady=(12, 2))
        prow = ctk.CTkFrame(fr, fg_color="transparent")
        prow.pack(anchor="e", pady=4)
        for pn in ("default", "coder", "trader", "osint"):
            ctk.CTkButton(prow, text=pn, width=80, command=lambda n=pn: self._apply_profile(n)).pack(side="left", padx=3)
        profiles = ["default", "coder", "trader", "osint"]
        for pp in (ROOT / "profiles").glob("*.json"):
            if pp.stem not in profiles and pp.stem not in ("approval_policy", "models_map", "router_config", "identity"):
                profiles.append(pp.stem)
        self.profile_var = ctk.StringVar(value="default")
        ctk.CTkOptionMenu(fr, variable=self.profile_var, values=profiles, command=self._apply_profile).pack(anchor="w", pady=4)
        ctk.CTkLabel(
            fr,
            text="هویت پیش‌فرض: profiles/identity.json — سازنده → توسعه نو",
            text_color="gray",
        ).pack(anchor="w", pady=12)


    def _open_path(self, p: Path):
        import os
        import subprocess
        p.mkdir(parents=True, exist_ok=True)
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(p))
            else:
                subprocess.Popen(["xdg-open", str(p)])
        except Exception as e:
            messagebox.showerror("خطا", str(e))


    def _apply_profile(self, name: str):
        try:
            prof = load_profile(name)
            self.system_prompt = prof.get("system") or self.system_prompt
            if prof.get("temperature") is not None:
                self.cfg["temperature"] = prof.get("temperature")
            if prof.get("max_tokens") is not None:
                self.cfg["max_tokens"] = prof.get("max_tokens")
            self.set_status(f"پروفایل: {name}")
            messagebox.showinfo("پروفایل", f"اعمال شد: {name}")
        except Exception as e:
            messagebox.showerror("پروفایل", str(e))


    def _launch_wizard(self):

        try:
            from first_run_wizard import FirstRunWizard
            w = FirstRunWizard(force=True)
            w.grab_set()
        except Exception as e:
            messagebox.showerror("ویزارد", str(e))

    # ---------- DOCTOR ----------



    def _copy_support_log(self):
        try:
            from config_loader import ROOT
            log = ROOT / "logs" / "launch.log"
            text = log.read_text(encoding="utf-8", errors="ignore")[-8000:] if log.exists() else "no log"
            self.clipboard_clear()
            self.clipboard_append(text)
            messagebox.showinfo("پشتیبانی", "لاگ در کلیپ‌بورد کپی شد")
        except Exception as e:
            messagebox.showerror("لاگ", str(e))


    def _show_system_health(self):
        try:
            from system_health import health_snapshot
            eng = getattr(self, "engine", None)
            h = health_snapshot(eng)
            import json
            messagebox.showinfo("وضعیت سیستم", json.dumps(h, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("Health", str(e))

    def _export_audit_report(self):
        try:
            from audit_log import recent
            from report_export import export_report
            rows = recent(30).get("rows") or []
            body = "\n".join(str(r) for r in rows)
            res = export_report("Audit Trail", [{"heading": "Recent tools", "body": body}], "html")
            messagebox.showinfo("گزارش", str(res))
        except Exception as e:
            messagebox.showerror("گزارش", str(e))


    def _save_cloud_cfg(self):
        try:
            from cloud_llm import load_cloud_cfg, save_cloud_cfg
            cfg = load_cloud_cfg()
            cfg["provider"] = self.cloud_provider.get()
            cfg["model"] = (self.cloud_model.get() or "").strip()
            key = (self.cloud_key.get() or "").strip()
            if key:
                cfg["api_key"] = key
            save_cloud_cfg(cfg)
            messagebox.showinfo("Cloud", f"ذخیره شد: {cfg.get('provider')}")
        except Exception as e:
            messagebox.showerror("Cloud", str(e))

    def _test_cloud(self):
        def work():
            try:
                from cloud_llm import chat_cloud
                r = chat_cloud([{"role": "user", "content": "بگو فقط: OK"}], provider=self.cloud_provider.get())
                self.after(0, lambda: messagebox.showinfo("Cloud test", str(r)[:1500]))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("Cloud", str(e)))
        __import__("threading").Thread(target=work, daemon=True).start()


    def _clear_all_cache(self):
        try:
            from cache_manager import clear_cache
            r = clear_cache("all")
            messagebox.showinfo("کش", f"حذف فایل‌ها: {r.get('removed_count')}\nحجم باقی: {r.get('stats',{}).get('total_mb')} MB")
        except Exception as e:
            messagebox.showerror("کش", str(e))

    def _cache_stats_ui(self):
        try:
            from cache_manager import cache_stats, purge_old
            import json
            st = cache_stats()
            messagebox.showinfo("کش", json.dumps(st, ensure_ascii=False, indent=2)[:3000])
        except Exception as e:
            messagebox.showerror("کش", str(e))

    def _lora_recommend_ui(self):
        try:
            from lora_params import recommend_lora
            import json
            messagebox.showinfo("LoRA", json.dumps(recommend_lora(goal="balanced"), ensure_ascii=False, indent=2)[:3000])
        except Exception as e:
            messagebox.showerror("LoRA", str(e))


    def _quant_guide_ui(self):
        try:
            from quantization_guide import recommend_quant, list_quants
            from engine import is_legacy_windows
            import json
            r = recommend_quant(legacy=is_legacy_windows())
            messagebox.showinfo("Quant", json.dumps(r, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("Quant", str(e))

    def _alpha_ui(self):
        try:
            from lora_params import recommend_lora
            from lora_alpha import alpha_from_rank, recommend_alpha_with_data
            import json
            base = recommend_lora(goal="balanced")
            r = int(base.get("lora_rank") or 16)
            pairs = int(base.get("pairs") or 0)
            detail = {
                "from_data": recommend_alpha_with_data(r, pairs),
                "equal": alpha_from_rank(r, strategy="equal"),
                "double": alpha_from_rank(r, strategy="double"),
                "fixed16": alpha_from_rank(r, strategy="fixed16"),
            }
            messagebox.showinfo("LoRA alpha", json.dumps(detail, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("alpha", str(e))


    def _prepare_qlora_ui(self):
        def work():
            try:
                from qlora_pipeline import qlora_prepare, recommend_qlora
                r = qlora_prepare()
                self.after(0, lambda: messagebox.showinfo("QLoRA", str(r)[:2500]))
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("QLoRA", str(e)))
        __import__("threading").Thread(target=work, daemon=True).start()


    def _pkg_status_ui(self):
        try:
            from package_manager import status, ensure_core
            import json
            st = status()
            messagebox.showinfo("بسته‌ها", json.dumps(st, ensure_ascii=False, indent=2)[:3000])
        except Exception as e:
            messagebox.showerror("بسته‌ها", str(e))
