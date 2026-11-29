# -*- coding: utf-8 -*-
"""
Elf Ranr — Unified desktop hub
Sidebar drawer: Chat | Models | Agent | OSINT/Case | Settings | Doctor
Team: توسعه نو
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import customtkinter as ctk
    from tkinter import filedialog, messagebox
    _HAS_CTK = True
except ImportError:
    ctk = None  # type: ignore
    _HAS_CTK = False

from config_loader import (
    ROOT,
    list_models,
    load_ini,
    save_ini,
    load_profile,
    workspace_dir,
    sessions_dir,
    identity_system_suffix,
    load_approval_policy,
)
from agent_tools import execute_tool, needs_approval, tools_schema_for_prompt
from security_tools import SecurityToolsMixin, ApprovalDialog, bind_ui as bind_security_ui
from osint_ui import OsintUIMixin, bind_ui as bind_osint_ui
from doctor_ui import DoctorUIMixin, bind_ui as bind_doctor_ui
from agent_ui import AgentUIMixin, bind_ui as bind_agent_ui
from git_ui import GitUIMixin, bind_ui as bind_git_ui
from settings_ui import SettingsUIMixin, bind_ui as bind_settings_ui
from models_ui import ModelsUIMixin, bind_ui as bind_models_ui
from chat_ui import ChatUIMixin, bind_ui as bind_chat_ui
try:
    from tool_gate import run_tool_gated, list_callable_tools, format_gate_message
except ImportError:
    def run_tool_gated(name, arguments=None, **kw):
        return execute_tool(name, arguments)
    def list_callable_tools():
        return {"ok": False}

try:
    from intent_router import route_intent, persian_tool_examples
except Exception:
    def route_intent(text): return None
    def persian_tool_examples(): return ""

from app_logging import get_logger
from hub_bootstrap import read_version, bind_all_ui, safe_int as _hub_safe_int
log = get_logger("hub")

APP_VERSION = read_version()



def _safe_int(val, default=0, lo=None, hi=None):
    try:
        n = int(float(str(val).strip()))
    except Exception:
        return default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def _safe_float(val, default=0.0, lo=None, hi=None):
    try:
        n = float(str(val).strip())
    except Exception:
        return default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


from engine import LocalEngine
from model_router import DualModelRouter, load_router_config, save_router_config, resolve_model_path, extract_tool_json

# Unified visual tokens — one coherent dark shell
UI = {
    # Premium dark shell — Grok-inspired
    "bg": "#030712",
    "panel": "#0b1220",
    "panel2": "#111827",
    "card": "#151c2c",
    "card_hover": "#1e293b",
    "border": "#334155",
    "border_soft": "#1e293b",
    "accent": "#a3e635",
    "accent2": "#38bdf8",
    "accent3": "#c084fc",
    "ok": "#4ade80",
    "warn": "#fbbf24",
    "danger": "#fb7185",
    "muted": "#94a3b8",
    "text": "#f8fafc",
    "text_dim": "#cbd5e1",
    "nav_hover": "#1e293b",
    "nav_active": "#1e3a5f",
    "user_bubble": "#1e3a5f",
    "asst_bubble": "#0f172a",
    "system": "#64748b",
    "glow": "#a3e635",
    "input_bg": "#0f172a",
}

# Fonts with good Persian coverage on Windows 7+
_FA_FONT_CANDIDATES = ("Tahoma", "Segoe UI", "Arial", "B Nazanin", "Tahoma")


def ui_font(size: int = 13, weight: str = "normal"):
    if not _HAS_CTK:
        return None
    for family in _FA_FONT_CANDIDATES:
        try:
            return ctk.CTkFont(family=family, size=size, weight=weight)
        except Exception:
            continue
    try:
        return ctk.CTkFont(size=size, weight=weight)
    except Exception:
        return None


bind_all_ui(UI, ui_font)


class AppHub(SecurityToolsMixin, OsintUIMixin, DoctorUIMixin, AgentUIMixin, GitUIMixin, SettingsUIMixin, ModelsUIMixin, ChatUIMixin, ctk.CTk if _HAS_CTK else object):
    # منوی اصلی کوتاه — بقیه در «مرکز ابزار»
    NAV = [
        ("chat", "💬  چت"),
        ("models", "📦  مدل‌ها"),
        ("sessions", "🗂  گفتگوها"),
        ("tools", "🛠  مرکز ابزار"),
        ("toolbox", "🧰  نصب ابزار"),
        ("settings", "⚙  تنظیمات"),
        ("about", "ℹ  درباره"),
    ]

    def __init__(self):
        super().__init__()
        self.title(f"Elf Ranr  ·  v{APP_VERSION}")
        self.geometry("1360x880")
        self.minsize(1024, 680)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        try:
            self.configure(fg_color=UI["bg"])
        except Exception:
            pass
        self._rtl = True
        # قلم پیش‌فرض رابط برای فارسی خوانا روی ویندوز ۷
        try:
            self._ui_font = ui_font(13)
            self._ui_font_bold = ui_font(13, "bold")
            self._ui_font_title = ui_font(18, "bold")
        except Exception:
            self._ui_font = self._ui_font_bold = self._ui_font_title = None

        self.cfg = load_ini()
        self.engine = LocalEngine()
        self.router = DualModelRouter()
        self.messages: list[dict] = []
        self.attachments: list[Path] = []
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_title = f"Chat {self.session_id}"
        self.agent_mode = True
        self.osint_mode = False
        self.busy = False
        self._asst_started = False
        self._token_buf = []
        self._token_flush_id = None
        self.system_prompt = self.cfg.get("system_prompt") or ("You are a helpful assistant. When context from books (RAG) or the web is provided, read it carefully and base your final answer on those sources plus tools results.")
        self.current_page = "chat"
        self.drawer_open = True
        self._model_loading = False
        self._last_send_ts = 0.0
        self.term_cwd = workspace_dir()
        self._restored_session = False
        self._restored_session = False
        self._token_buf = []
        self._token_flush_id = None
        self._filter_after = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=0)

        # Drawer
        self.drawer = ctk.CTkFrame(self, width=248, corner_radius=0, fg_color=UI["panel"], border_width=0)
        self.drawer.grid(row=0, column=0, sticky="nsw")
        self.drawer.grid_propagate(False)

        self.brand_bar = ctk.CTkFrame(self.drawer, height=4, fg_color=UI["accent"], corner_radius=0)
        self.brand_bar.pack(fill="x", side="top")
        brand = ctk.CTkFrame(self.drawer, fg_color="transparent")
        brand.pack(fill="x", padx=10, pady=(14, 8))
        ctk.CTkLabel(brand, text="◆ GGUF", font=ui_font(22, "bold"), text_color=UI["accent"]).pack(anchor="e")
        ctk.CTkLabel(brand, text=f"Runner  ·  v{APP_VERSION}", text_color=UI["muted"], font=ui_font(12)).pack(anchor="e")
        ctk.CTkLabel(brand, text="توسعه نو", text_color=UI["text_dim"], font=ui_font(11)).pack(anchor="e", pady=(2, 0))

        self.nav_scroll = ctk.CTkScrollableFrame(self.drawer, fg_color="transparent", height=520)
        self.nav_scroll.pack(fill="both", expand=True, padx=6, pady=4)
        self.nav_btns = {}
        for key, label in self.NAV:
            b = ctk.CTkButton(
                self.nav_scroll,
                text=label,
                anchor="e",
                height=40,
                corner_radius=12,
                fg_color="transparent",
                text_color=UI["text"],
                hover_color=UI["nav_hover"],
                border_width=0,
                font=ui_font(13),
                command=lambda k=key: self.show_page(k),
            )
            b.pack(fill="x", padx=8, pady=3)
            self.nav_btns[key] = b

        ctk.CTkButton(
            self.drawer,
            text="☰  بستن/باز کردن کشو",
            height=32,
            fg_color="#333",
            command=self.toggle_drawer,
        ).pack(side="bottom", fill="x", padx=10, pady=12)

        # Main area
        self.main = ctk.CTkFrame(self, corner_radius=0, fg_color=UI["bg"])
        self.main.grid(row=0, column=1, sticky="nsew", padx=8, pady=8)
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(1, weight=1)

        # Global top bar (always visible above pages)
        self.topbar = ctk.CTkFrame(self.main, height=56, fg_color=UI["card"], corner_radius=18, border_width=1, border_color=UI["border"])
        self.topbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.topbar.grid_propagate(False)
        self.top_dot = ctk.CTkLabel(self.topbar, text="●", text_color=UI["accent"], font=ctk.CTkFont(size=12))
        self.top_dot.pack(side="left", padx=(14, 4), pady=10)
        self.top_model = ctk.CTkLabel(self.topbar, text="مدل فعال: —", font=ui_font(13, "bold"))
        self.top_model.pack(side="left", padx=4, pady=10)
        self.top_badges = ctk.CTkLabel(self.topbar, text="", text_color=UI["muted"])
        self.top_badges.pack(side="left", padx=8)
        self.top_session = ctk.CTkLabel(self.topbar, text="", text_color=UI["muted"])
        self.top_session.pack(side="left", padx=8)
        ctk.CTkButton(self.topbar, text="☰ منو", width=72, height=28, fg_color=UI["accent"],
                      text_color="#0a0a0a", command=self.toggle_drawer).pack(side="right", padx=6)
        ctk.CTkButton(self.topbar, text="ابزارها", width=72, height=28, fg_color=UI["panel"],
                      command=lambda: self.show_page("tools")).pack(side="right", padx=4)
        ctk.CTkButton(self.topbar, text="مدل‌ها", width=70, height=28, fg_color=UI["panel"],
                      command=lambda: self.show_page("models")).pack(side="right", padx=4)


        self.pages: dict[str, ctk.CTkFrame] = {}
        self._build_chat_page()
        self._build_models_page()
        self._build_sessions_page()
        self._build_term_page()
        self._build_agent_page()
        self._build_osint_page()
        self._build_git_page()
        self._build_rag_page()
        self._build_plugins_page()
        self._build_settings_page()
        self._build_doctor_page()
        self._build_api_page()
        self._build_about_page()
        self._build_tools_hub_page()
        self._build_toolbox_page()
        self._build_home_page()  # kept for compatibility but not in main nav

        # status bar
        self.status = ctk.CTkLabel(self, text="  ●  آماده به کار", anchor="w", height=34, text_color=UI["text_dim"], fg_color=UI["panel"], font=ui_font(12))
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 4))

        self.show_page("chat")

        try:
            from pentest_tools import set_approval_callback
            def _pentest_approve(tool_name, target):
                try:
                    return bool(messagebox.askyesno(
                        "تأیید تست نفوذ",
                        f"ابزار: {tool_name}\nهدف: {target}\n\n"
                        "فقط روی دارایی مجاز خودتان.\nادامه؟",
                    ))
                except Exception:
                    return False
            set_approval_callback(_pentest_approve)
        except Exception:
            pass

        # deferred startup — avoid piling UI work on first paint
        self.after(150, self._refresh_models_ui)
        self.after(350, self._try_autoload_model)
        self.after(700, self._restore_last_session_soft)
        self.after(200, self._safe_boot_status)
        self.after(450, self._sync_router_switch)
        self.after(1100, self._maybe_first_run)
        self.bind_all("<Control-Return>", lambda e: self._on_send())
        self.bind_all("<Control-n>", lambda e: self._handle_slash("/new"))
        self.bind_all("<Control-s>", lambda e: self._handle_slash("/save"))
        self.bind_all("<Control-m>", lambda e: self.show_page("models"))
        self.bind_all("<Control-b>", lambda e: self.toggle_drawer())
        self._log_chat(
            "system",
            f"Elf Ranr v{APP_VERSION}\n"
            "۱) از «مدل‌ها» فایل را لود کنید\n"
            "۲) اینجا چت کنید — ایجنت را روشن بگذارید تا ابزارها خودکار کار کنند\n"
            "۳) قابلیت‌های بیشتر: «مرکز ابزار»",
        )

    # ---------- drawer ----------

    def _open_bin_folder(self):
        import os, subprocess
        d = ROOT / "bin"
        d.mkdir(parents=True, exist_ok=True)
        readme = d / "README-WIN7.txt"
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(d))
            else:
                subprocess.Popen(["xdg-open", str(d)])
            self.set_status("llama-server.exe سازگار با Win7 را در bin بگذارید")
        except Exception as e:
            messagebox.showerror("bin", str(e))

    def _repair_llama_win7(self):
        """Reinstall older llama-cpp-python for Windows 7 compatibility."""
        import os
        import subprocess
        import sys
        from pathlib import Path as _P
        bat = _P(ROOT) / "scripts" / "repair_llama_win7.bat"
        if bat.exists():
            try:
                subprocess.Popen(["cmd", "/c", str(bat)], cwd=str(_P(ROOT)))
                messagebox.showinfo(
                    "تعمیر Win7",
                    "پنجره تعمیر باز شد.\n"
                    "بعد از اتمام، برنامه را کامل ببندید و دوباره RUN_GUI را باز کنید.\n"
                    "سپس مدل را با ctx=1024 و GPU=0 لود کنید.\n\n"
                    "اگر باز هم خطا داد: این DLL برای ویندوز ۷ ساخته نشده — روی ویندوز ۱۰/۱۱ لود مدل پایدار است.\n"
                    "OSINT و ترمینال بدون مدل روی Win7 کار می‌کنند."
                )
                return
            except Exception:
                pass
        py = sys.executable
        self.set_status("تعمیر llama برای Win7…")
        def work():
            versions = ["0.2.20", "0.2.26", "0.2.55", "0.2.11"]
            log_lines = []
            try:
                subprocess.run([py, "-m", "pip", "uninstall", "-y", "llama-cpp-python"], capture_output=True, text=True, timeout=120)
            except Exception as e:
                log_lines.append(str(e))
            ok = False
            env = dict(os.environ)
            env["CMAKE_ARGS"] = "-DLLAMA_AVX=ON -DLLAMA_AVX2=OFF -DLLAMA_AVX512=OFF -DLLAMA_FMA=OFF"
            for ver in versions:
                try:
                    r = subprocess.run(
                        [py, "-m", "pip", "install", f"llama-cpp-python=={ver}", "--prefer-binary", "--force-reinstall"],
                        capture_output=True, text=True, timeout=600, env=env,
                    )
                    log_lines.append(f"try {ver} code={r.returncode}")
                    if r.returncode == 0:
                        t2 = subprocess.run([py, "-c", "from llama_cpp import Llama; print('ok')"], capture_output=True, text=True, timeout=60)
                        if t2.returncode == 0:
                            ok = True
                            log_lines.append(f"SUCCESS {ver}")
                            break
                except Exception as e:
                    log_lines.append(f"{ver}: {e}")
            msg = "\n".join(log_lines[-12:])
            def done():
                if ok:
                    messagebox.showinfo("تعمیر Win7", "نصب انجام شد. برنامه را کامل ببندید و دوباره باز کنید.\nctx=1024 و GPU=0\n\n" + msg)
                else:
                    messagebox.showerror(
                        "تعمیر Win7",
                        "wheel سازگار پیدا نشد.\n"
                        "علت رایج: llama.dll برای ویندوز ۸+ لینک شده (WinError 127 / SetThreadInformation).\n"
                        "پیشنهاد: لود مدل روی ویندوز ۱۰/۱۱؛ ابزارها و OSINT روی Win7 بدون مدل قابل استفاده است.\n\n" + msg
                    )
                self.set_status("تعمیر Win7 تمام شد")
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()


    def _bind_clipboard(self, widget):
        """Enable Ctrl+C/V/X/A and right-click paste on text widgets."""
        if widget is None:
            return
        def _copy(e=None):
            try:
                try:
                    sel = widget.get("sel.first", "sel.last")
                except Exception:
                    return "break"
                self.clipboard_clear()
                self.clipboard_append(sel)
            except Exception:
                pass
            return "break"
        def _paste(e=None):
            try:
                txt = self.clipboard_get()
            except Exception:
                return "break"
            try:
                widget.insert("insert", txt)
            except Exception:
                try:
                    # disabled textbox: temporarily enable
                    st = str(widget.cget("state"))
                    widget.configure(state="normal")
                    widget.insert("insert", txt)
                    if st == "disabled":
                        widget.configure(state="disabled")
                except Exception:
                    pass
            return "break"
        def _cut(e=None):
            _copy()
            try:
                widget.delete("sel.first", "sel.last")
            except Exception:
                pass
            return "break"
        def _select_all(e=None):
            try:
                widget.tag_add("sel", "1.0", "end-1c")
            except Exception:
                try:
                    widget.select_range(0, "end")
                except Exception:
                    pass
            return "break"
        for seq, fn in (
            ("<Control-c>", _copy), ("<Control-C>", _copy),
            ("<Control-v>", _paste), ("<Control-V>", _paste),
            ("<Control-x>", _cut), ("<Control-X>", _cut),
            ("<Control-a>", _select_all), ("<Control-A>", _select_all),
        ):
            try:
                widget.bind(seq, fn)
            except Exception:
                pass

    def toggle_drawer(self):
        try:
            if self.drawer_open:
                self.drawer.grid_remove()
                self.drawer_open = False
                self.set_status("منو بسته شد — برای باز کردن «☰ منو» را بزنید")
            else:
                self.drawer.grid(row=0, column=0, sticky="nsw")
                self.drawer_open = True
                try:
                    self.drawer.lift()
                except Exception:
                    pass
                self.set_status("منو باز است")
        except Exception as e:
            # fail-safe: force open
            try:
                self.drawer.grid(row=0, column=0, sticky="nsw")
                self.drawer_open = True
            except Exception:
                pass
            self.set_status(f"منو: {e}")


    def _refresh_topbar(self):
        try:
            name = self.engine.model_path.name if self.engine.model_path else "—"
            self.top_model.configure(text=f"مدل: {name}")
            badges = []
            if self.agent_mode:
                badges.append("Agent ON")
            if self.osint_mode:
                badges.append("OSINT ON")
            if self.busy:
                badges.append("Busy…")
            self.top_badges.configure(text="  ·  ".join(badges) if badges else "آماده")
            try:
                st = getattr(self, "session_title", "") or ""
                self.top_session.configure(text=(f"·  {st[:36]}" if st else ""))
            except Exception:
                pass
        except Exception:
            pass

    def show_page(self, key: str, force: bool = False):
        actions = {
            "secstatus": "_show_security_status",
            "secinstall": "_auto_install_scanners",
            "searchcache": "_show_search_cache",
            "browsecache": "_show_browser_cache",
            "autolearn": "_show_auto_learn",
            "finetune": "_show_finetune",
            "redteam": "_show_redteam_status",
            "zeroday": "_show_zero_day_status",
        }
        if key in actions:
            fn = getattr(self, actions[key], None)
            if callable(fn):
                try:
                    fn()
                except Exception as e:
                    try:
                        messagebox.showerror("ابزار", str(e))
                    except Exception:
                        pass
            key = "tools" if "tools" in self.pages else key
        if key not in self.pages:
            key = "chat" if "chat" in getattr(self, "pages", {}) else ("home" if "home" in getattr(self, "pages", {}) else key)

        same = (getattr(self, "current_page", None) == key) and not force
        prev = getattr(self, "current_page", None)
        self.current_page = key

        # Page switch: only hide previous + show current (not all pages)
        if not same:
            try:
                if prev and prev in self.pages and prev != key:
                    self.pages[prev].grid_remove()
            except Exception:
                pass
            try:
                self.pages[key].grid(row=1, column=0, sticky="nsew")
            except Exception:
                for k, fr in self.pages.items():
                    try:
                        if k == key:
                            fr.grid(row=1, column=0, sticky="nsew")
                        else:
                            fr.grid_remove()
                    except Exception:
                        pass
            # Nav highlight: only prev + current
            try:
                if prev and prev in self.nav_btns:
                    self.nav_btns[prev].configure(fg_color="transparent", text_color=UI["text"], hover_color=UI["nav_hover"])
                if key in self.nav_btns:
                    self.nav_btns[key].configure(fg_color=UI["nav_active"], text_color=UI["accent"], hover_color=UI["nav_hover"])
            except Exception:
                for k, b in self.nav_btns.items():
                    try:
                        if k == key:
                            b.configure(fg_color=UI["nav_active"], text_color=UI["accent"], hover_color=UI["nav_hover"])
                        else:
                            b.configure(fg_color="transparent", text_color=UI["text"], hover_color=UI["nav_hover"])
                    except Exception:
                        pass
            try:
                self.status.configure(text=f"  ●  {key}  ·  v{APP_VERSION}")
            except Exception:
                pass
            try:
                self._refresh_topbar()
            except Exception:
                pass

        if same and key not in ("sessions", "models", "doctor", "git", "plugins"):
            return
        if key == "models":
            self._refresh_models_ui()
        elif key == "sessions":
            self._refresh_sessions_ui()
        elif key == "home":
            self._refresh_home()
        elif key == "git":
            self._refresh_git()
        elif key == "plugins":
            self._refresh_plugins()
        elif key == "doctor":
            self._run_doctor_ui()


    def _filter_tools_cards(self):
        q = ""
        try:
            q = (self._tools_filter.get() or "").strip().lower()
        except Exception:
            return
        cards = getattr(self, "_tools_cards", []) or []
        visible = []
        for card, title, desc, key in cards:
            blob = f"{title} {desc} {key}".lower()
            show = (not q) or (q in blob)
            try:
                if show:
                    visible.append((card, title, desc, key))
                    card.grid()
                else:
                    card.grid_remove()
            except Exception:
                pass
        # reflow visible in 3 columns
        for i, (card, title, desc, key) in enumerate(visible):
            r, c = divmod(i, 3)
            try:
                card.grid(row=r, column=c, sticky="nsew", padx=8, pady=8)
            except Exception:
                pass


    def _show_search_cache(self):
        try:
            stats = execute_tool("search_cache_stats", {})
            listing = execute_tool("search_cache_list", {"limit": 15})
            msg = json.dumps({"stats": stats, "recent": listing}, ensure_ascii=False, indent=2)[:3200]
            if messagebox.askyesno("کش جستجو", msg + "\n\nپاک کردن کل کش؟"):
                res = execute_tool("search_cache_clear", {"only_expired": False})
                messagebox.showinfo("کش", json.dumps(res, ensure_ascii=False))
        except Exception as e:
            messagebox.showerror("کش جستجو", str(e))


    def _show_browser_cache(self):
        try:
            stats = execute_tool("browser_cache_scan", {})
            msg = json.dumps(stats, ensure_ascii=False, indent=2)[:3000]
            if messagebox.askyesno("کش مرورگر", msg + "\n\nپاک کردن کش همه مرورگرها؟\n(مرورگر را ببندید)"):
                res = execute_tool("browser_cache_clear", {"browser": "all", "confirm": True})
                messagebox.showinfo("کش مرورگر", json.dumps(res, ensure_ascii=False, indent=2)[:2500])
        except Exception as e:
            messagebox.showerror("کش مرورگر", str(e))


    def _show_auto_learn(self):
        try:
            stats = execute_tool("auto_learn_dataset_stats", {})
            queue = execute_tool("auto_learn_list_queue", {})
            hint = execute_tool("auto_learn_finetune_hint", {})
            msg = json.dumps({"stats": stats, "queue": queue, "hint": hint}, ensure_ascii=False, indent=2)[:3200]
            if messagebox.askyesno("یادگیری خودکار", msg + "\n\nاجرای صف یادگیری (تا ۳ موضوع)؟"):
                res = execute_tool("auto_learn_run_queue", {"max_jobs": 3})
                messagebox.showinfo("یادگیری", json.dumps(res, ensure_ascii=False, indent=2)[:2500])
        except Exception as e:
            messagebox.showerror("یادگیری", str(e))


    def _show_finetune(self):
        try:
            st = execute_tool("finetune_status", {})
            if messagebox.askyesno("مسیر وزن", json.dumps(st, ensure_ascii=False, indent=2)[:2500] + "\n\nساخت اسکریپت‌های آموزش؟"):
                res = execute_tool("finetune_prepare_scripts", {})
                messagebox.showinfo("Fine-tune", json.dumps(res, ensure_ascii=False, indent=2)[:3000])
        except Exception as e:
            messagebox.showerror("Fine-tune", str(e))


    def _build_tools_hub_page(self):
        """یک صفحهٔ مرکزی به‌جای ده‌ها آیتم پراکنده در منو."""
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["tools"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=16)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(head, text="مرکز ابزار", font=ui_font(20, "bold")).pack(side="left", padx=18, pady=14)
        ctk.CTkLabel(
            head,
            text="ابزارهای پیشرفته — منوی کناری ساده مانده است",
            text_color=UI["muted"],
            font=ui_font(12),
        ).pack(side="left", padx=8)
        self._tools_filter = ctk.CTkEntry(head, width=180, height=32, placeholder_text="جستجوی ابزار…", font=ui_font(12))
        self._tools_filter.pack(side="right", padx=14, pady=12)
        self._tools_filter.bind("<KeyRelease>", lambda e: self._filter_tools_cards())

        body = ctk.CTkScrollableFrame(fr, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure((0, 1, 2), weight=1)

        cards = [
            ("ایجنت هوشمند", "اجرای خودکار ابزار با دستور فارسی", "agent", UI["accent"]),
            ("ترمینال", "دستورات سریع و شل سبک", "term", UI["accent2"]),
            ("OSINT", "بررسی دامنه، وب و منابع عمومی", "osint", "#38bdf8"),
            ("دانش / RAG", "جستجو در کتاب‌ها و knowledge", "rag", "#a78bfa"),
            ("Git", "وضعیت و عملیات مخزن", "git", "#fb923c"),
            ("پلاگین‌ها", "ابزارهای سفارشی workspace", "plugins", "#f472b6"),
            ("Doctor", "عیب‌یابی نصب و وابستگی‌ها", "doctor", "#94a3b8"),
            ("امنیت / اسکن", "وضعیت Nmap، Nuclei، ffuf و …", "secstatus", "#ef4444"),
            ("نصب اسکنرها", "دانلود خودکار ابزارهای متن‌باز", "secinstall", "#f97316"),
            ("نصب ابزار (لیست)", "هر ابزار: افزودن با یک کلیک", "toolbox", "#22c55e"),
            ("کش جستجو", "لیست / پاک‌سازی کش وب", "searchcache", "#38bdf8"),
            ("کش مرورگر", "Chrome/Edge/Firefox Win7–11", "browsecache", "#a78bfa"),
            ("یادگیری خودکار", "صف، دیتاست، آماده‌سازی fine-tune", "autolearn", "#f472b6"),
            ("مسیر وزن (LoRA)", "دیتاست → آموزش → GGUF", "finetune", "#e879f9"),
            ("آزمایشگاه", "BeEF، NetExec، SearchSploit، …", "redteam", "#a855f7"),
            ("API محلی", "وضعیت سرور OpenAI-compatible", "api", "#2dd4bf"),
        ]

        for i, (title, desc, key, color) in enumerate(cards):
            r, c = divmod(i, 3)
            card = ctk.CTkFrame(body, fg_color=UI["card"], corner_radius=16, border_width=1, border_color=UI["border"])
            card.grid(row=r, column=c, sticky="nsew", padx=8, pady=8)
            bar = ctk.CTkFrame(card, height=4, fg_color=color, corner_radius=0)
            bar.pack(fill="x")
            ctk.CTkLabel(card, text=title, font=ui_font(16, "bold"), anchor="w").pack(anchor="w", padx=16, pady=(14, 4))
            ctk.CTkLabel(card, text=desc, text_color=UI["muted"], font=ui_font(12), anchor="w", wraplength=220, justify="right").pack(anchor="w", padx=16, pady=(0, 12))
            ctk.CTkButton(
                card, text="باز کردن", height=34, corner_radius=10,
                fg_color=color, text_color="#0a0a0a",
                command=lambda k=key: self.show_page(k),
            ).pack(anchor="e", padx=16, pady=(0, 14))

        tip = ctk.CTkLabel(
            body,
            text="نکته: برای کارهای روزمره فقط «چت» کافی است. Agent را در چت روشن کنید و به فارسی دستور بدهید.",
            text_color=UI["muted"],
            font=ui_font(12),
        )
        tip.grid(row=4, column=0, columnspan=3, sticky="ew", padx=8, pady=16)

    def _build_home_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["home"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_columnconfigure(1, weight=1)

        header = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=14)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        ctk.CTkLabel(
            header,
            text="Elf Ranr",
            font=ui_font(24, "bold"),
        ).pack(anchor="w", padx=18, pady=(14, 0))
        ctk.CTkLabel(
            header,
            text="چت هوشمند · مدل محلی · ایجنت  ·  توسعه نو",
            text_color=UI["muted"],
        ).pack(anchor="w", padx=18, pady=(4, 14))

        # quick action cards
        actions = ctk.CTkFrame(fr, fg_color="transparent")
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        for text, color, cmd in [
            ("شروع چت", UI["accent"], lambda: self.show_page("chat")),
            ("افزودن مدل", UI["accent2"], lambda: (self.show_page("models"), self._add_model())),
            ("مرکز ابزار", "#38bdf8", lambda: self.show_page("tools")),
            ("تنظیمات", "#64748b", lambda: self.show_page("settings")),
        ]:
            ctk.CTkButton(
                actions, text=text, width=150, height=42, corner_radius=10,
                fg_color=color, hover_color=color, command=cmd,
            ).pack(side="left", padx=6)

        left = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=14)
        left.grid(row=2, column=0, sticky="nsew", padx=(0, 6), pady=6)
        right = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=14)
        right.grid(row=2, column=1, sticky="nsew", padx=(6, 0), pady=6)
        fr.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(left, text="وضعیت سیستم", font=ui_font(15, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        self.home_info = ctk.CTkTextbox(left, height=180, fg_color=UI["panel2"], corner_radius=10)
        self.home_info.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        ctk.CTkLabel(right, text="میانبرها و نکات", font=ui_font(15, "bold")).pack(anchor="w", padx=14, pady=(12, 6))
        tips_txt = (
            "Ctrl+Enter   ارسال پیام\n"
            "Ctrl+N         سشن جدید\n"
            "Ctrl+S         ذخیره سشن\n"
            "Ctrl+M        صفحه مدل‌ها\n"
            "Ctrl+B         باز/بسته کشو\n\n"
            "۱) مدل .gguf را در models\\ بگذارید\n"
            "۲) از صفحه مدل‌ها Load کنید\n"
            "۳) Agent/OSINT را از چت روشن کنید"
        )
        ctk.CTkLabel(right, text=tips_txt, justify="left", text_color=UI["muted"]).pack(anchor="w", padx=14, pady=8)
        ctk.CTkButton(right, text="رفتن به تنظیمات", fg_color=UI["panel"], command=lambda: self.show_page("settings")).pack(anchor="w", padx=14, pady=8)


    def _refresh_home(self):
        models = list_models()
        lines = [
            f"نسخه: {APP_VERSION}",
            f"تعداد مدل‌ها: {len(models)}",
            f"مدل فعال: {self.engine.model_path.name if self.engine.model_path else '—'}",
            f"ایجنت: {'روشن' if self.agent_mode else 'خاموش'}  |  وب: {'روشن' if self.osint_mode else 'خاموش'}",
            f"صفحه فعلی: {getattr(self, 'current_page', '—')}",
            f"Workspace: {workspace_dir()}",
            f"سشن: {getattr(self, 'session_id', '—')}",
        ]
        self._refresh_topbar()
        if not models:
            lines.append("")
            lines.append("هنوز مدلی ندارید → دکمه «افزودن مدل» را بزنید.")
        marker = ROOT / "workspace" / ".first_run_done.json"
        if not marker.exists():
            lines.append("")
            lines.append("پیشنهاد: از تنظیمات → ویزارد اولین اجرا را یک‌بار طی کنید.")
        self.home_info.configure(state="normal")
        self.home_info.delete("1.0", "end")
        self.home_info.insert("1.0", "\n".join(lines))
        self.home_info.configure(state="disabled")

    def _build_sessions_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["sessions"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(2, weight=1)
        hdr = ctk.CTkFrame(fr, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(hdr, text="گفتگوها و تاریخچه", font=ui_font(18, "bold")).pack(side="right", padx=8)
        ctk.CTkButton(hdr, text="تازه‌سازی", width=90, command=lambda: self._refresh_sessions_ui(force=True)).pack(side="left", padx=4)
        ctk.CTkButton(hdr, text="گفتگوی جدید", width=100, fg_color=UI["accent"], text_color="#111",
                      command=lambda: (self._handle_slash("/new"), self.show_page("chat"))).pack(side="left", padx=4)
        ctk.CTkButton(hdr, text="پاک‌سازی اضافه", width=110, command=self._enforce_session_limit_ui).pack(side="left", padx=4)

        filt = ctk.CTkFrame(fr, fg_color="transparent")
        filt.grid(row=1, column=0, sticky="ew", pady=6)
        self.session_search = ctk.CTkEntry(filt, placeholder_text="جستجو در عنوان / موضوع / متن…", width=280)
        self.session_search.pack(side="right", padx=4)
        self.session_search.bind("<KeyRelease>", lambda e: self._schedule_session_filter())
        self.session_topic = ctk.CTkOptionMenu(filt, values=["all", "عمومی"], command=lambda _=None: self._refresh_sessions_ui(force=True))
        self.session_topic.set("all")
        self.session_topic.pack(side="right", padx=4)
        ctk.CTkLabel(filt, text="موضوع:", text_color=UI["muted"]).pack(side="right")
        self.session_topic_edit = ctk.CTkEntry(filt, placeholder_text="موضوع سشن جاری", width=140)
        self.session_topic_edit.pack(side="left", padx=4)
        ctk.CTkButton(filt, text="اعمال موضوع", width=100, command=self._apply_current_topic).pack(side="left", padx=4)

        self.sessions_list = ctk.CTkScrollableFrame(fr)
        self.sessions_list.grid(row=2, column=0, sticky="nsew", pady=8)
        self._session_filter_after = None

    def _schedule_session_filter(self):
        try:
            if self._session_filter_after:
                self.after_cancel(self._session_filter_after)
        except Exception:
            pass
        self._session_filter_after = self.after(200, lambda: self._refresh_sessions_ui(force=False))

    def _clear_session_filter(self):
        try:
            self.session_search.delete(0, "end")
        except Exception:
            pass
        self._refresh_sessions_ui(force=True)

    def _enforce_session_limit_ui(self):
        try:
            from session_store import enforce_session_limit, session_prefs
            r = enforce_session_limit()
            messagebox.showinfo("سشن‌ها", f"نگه‌داری تا {session_prefs().get('max_sessions')} مورد.\nحذف‌شده: {len(r.get('removed') or [])}")
            self._refresh_sessions_ui(force=True)
        except Exception as e:
            messagebox.showerror("سشن‌ها", str(e))

    def _apply_current_topic(self):
        topic = ""
        try:
            topic = (self.session_topic_edit.get() or "").strip()
        except Exception:
            pass
        if not topic:
            messagebox.showinfo("موضوع", "موضوع را بنویسید")
            return
        self.session_topic_name = topic
        try:
            path = sessions_dir() / f"session_{self.session_id}.json"
            if path.exists():
                from session_store import session_set_topic
                session_set_topic(path.name, topic)
            messagebox.showinfo("موضوع", f"موضوع سشن: {topic}")
            self._refresh_sessions_ui(force=True)
        except Exception as e:
            messagebox.showerror("موضوع", str(e))

    def _refresh_sessions_ui(self, force: bool = True):
        try:
            from session_store import session_list, list_topics
            q = ""
            try:
                q = (self.session_search.get() or "").strip()
            except Exception:
                pass
            topic = "all"
            try:
                topic = self.session_topic.get()
            except Exception:
                pass
            try:
                tops = ["all"] + list_topics()
                self.session_topic.configure(values=tops)
            except Exception:
                pass
            res = session_list(query=q or None, topic=None if topic == "all" else topic)
            items = res.get("sessions") or []
            for w in self.sessions_list.winfo_children():
                w.destroy()
            if not items:
                ctk.CTkLabel(self.sessions_list, text="سشنی یافت نشد", text_color=UI["muted"]).pack(pady=12)
                return
            for it in items:
                row = ctk.CTkFrame(self.sessions_list, fg_color=UI["card"], corner_radius=10)
                row.pack(fill="x", pady=4, padx=4)
                title = it.get("title") or it.get("file")
                meta = f"{it.get('topic', 'عمومی')} · {it.get('messages', 0)} پیام · {it.get('model') or '—'}"
                ctk.CTkLabel(row, text=title, font=ui_font(13, "bold"), anchor="e").pack(anchor="e", padx=8, pady=(6, 0))
                ctk.CTkLabel(row, text=meta, text_color=UI["muted"], font=ui_font(11), anchor="e").pack(anchor="e", padx=8)
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.pack(anchor="w", padx=6, pady=6)
                path = Path(it.get("path") or (sessions_dir() / it["file"]))
                ctk.CTkButton(btns, text="باز", width=60, command=lambda p=path: self._load_session(p)).pack(side="left", padx=2)
                ctk.CTkButton(btns, text="موضوع", width=70, command=lambda p=path: self._rename_session_topic(p)).pack(side="left", padx=2)
                ctk.CTkButton(btns, text="نام", width=60, command=lambda p=path: self._rename_session(p)).pack(side="left", padx=2)
                ctk.CTkButton(btns, text="حذف", width=60, fg_color=UI["danger"], command=lambda p=path: self._delete_session(p)).pack(side="left", padx=2)
        except Exception as e:
            try:
                messagebox.showerror("سشن", str(e))
            except Exception:
                pass

    def _rename_session_topic(self, path: Path):
        try:
            from tkinter import simpledialog
            topic = simpledialog.askstring("موضوع", "موضوع این گفتگو:")
            if not topic:
                return
            from session_store import session_set_topic
            session_set_topic(path.name, topic)
            self._refresh_sessions_ui(force=True)
        except Exception as e:
            messagebox.showerror("موضوع", str(e))

    def _rename_session(self, path: Path):
        try:
            from tkinter import simpledialog
            data = json.loads(path.read_text(encoding="utf-8"))
            cur = (data.get("title") or path.stem)
            new = simpledialog.askstring("تغییر نام سشن", "عنوان جدید:", initialvalue=str(cur))
            if not new:
                return
            data["title"] = new.strip()
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self._session_cache = []
            self._refresh_sessions_ui(force=True)
        except Exception as e:
            messagebox.showerror("خطا", str(e))



    def _load_session(self, path: Path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.messages = list(data.get("messages") or [])
            self.session_id = str(data.get("session_id") or path.stem.replace("session_", "") or self.session_id)
            self.session_title = (data.get("title") or path.stem)
            # redraw transcript
            try:
                self.chat_box.configure(state="normal")
                self.chat_box.delete("1.0", "end")
                self.chat_box.configure(state="disabled")
            except Exception:
                pass
            for msg in self.messages:
                role = msg.get("role") or "assistant"
                content = msg.get("content") or ""
                if content:
                    self._log_chat(role, content)
            self.show_page("chat")
            self.set_status(f"سشن بارگذاری شد: {self.session_title}")
            self._refresh_topbar()
        except Exception as e:
            messagebox.showerror("سشن", str(e))



    def _delete_session(self, path: Path):
        if not messagebox.askyesno("حذف", f"حذف شود؟\n{path.name}"):
            return
        try:
            path.unlink()
            self._refresh_sessions_ui()
        except Exception as e:
            messagebox.showerror("خطا", str(e))

    # ---------- CHAT ----------


    def _safe_boot_status(self):
        try:
            self.set_status(f"آماده · Elf Ranr v{APP_VERSION}")
        except Exception:
            pass

    def _maybe_first_run(self):
        marker = ROOT / "workspace" / ".first_run_done.json"
        if marker.exists():
            return
        # non-blocking tip only — full wizard from settings
        try:
            if messagebox.askyesno(
                "اولین اجرا",
                "به نظر می‌رسد اولین اجراست.\nویزارد را باز کنیم؟\n(بعداً از تنظیمات هم می‌توانید)",
            ):
                self._launch_wizard()
        except Exception:
            pass

    def _server_status(self):
        import subprocess
        server = ROOT / "bin" / "llama-server.exe"
        lines = [
            f"llama-server.exe: {'موجود' if server.exists() else 'نیست'}",
            f"مسیر: {server}",
            "",
            "چت Hub از llama-cpp-python داخل‌پردازه‌ای استفاده می‌کند.",
            "llama-server برای API جدا / چند کلاینت اختیاری است.",
        ]
        if server.exists():
            try:
                lines.append(f"حجم: {server.stat().st_size / (1024*1024):.1f} MB")
            except OSError:
                pass
        # offer start if model loaded and server exists
        if not server.exists():
            messagebox.showinfo("Server", "\n".join(lines))
            return
        model = self.engine.model_path
        choice = messagebox.askyesnocancel(
            "llama-server",
            "\n".join(lines)
            + "\n\nYes = شروع سرور با مدل فعلی (اگر لود شده)"
            + "\nNo = فقط وضعیت"
            + "\nCancel = بستن",
        )
        if choice is True:
            if not model:
                messagebox.showwarning("Server", "اول یک مدل لود کنید.")
                return
            try:
                # start detached
                ngl = _safe_int(self.ngl_var.get() if hasattr(self, "ngl_var") else 0, 0, -1, 999)
                args = [str(server), "-m", str(model), "--port", "8080",
                        "-c", str(_safe_int(self.ctx_var.get() if hasattr(self, "ctx_var") else 4096, 4096, 512, 131072)),
                        "-ngl", str(ngl)]
                kwargs = {"cwd": str(ROOT)}
                if hasattr(subprocess, "CREATE_NEW_CONSOLE"):
                    kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
                subprocess.Popen(args, **kwargs)
                self.set_status("llama-server شروع شد روی :8080")
                messagebox.showinfo("Server", "شروع شد:\n" + " ".join(args) + "\n\nhttp://127.0.0.1:8080")
            except Exception as e:
                messagebox.showerror("Server", str(e))
        elif choice is False:
            messagebox.showinfo("Server", "\n".join(lines))


    def _build_about_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["about"] = fr
        ctk.CTkLabel(fr, text="درباره ما", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="e", pady=(8, 4))
        # Team logo — توسعه نو
        try:
            logo_path = ROOT / "assets" / "toseye_no_logo.jpg"
            if not logo_path.is_file():
                logo_path = ROOT / "assets" / "team_logo.jpg"
            if logo_path.is_file():
                from PIL import Image
                import customtkinter as ctk
                img = Image.open(logo_path)
                # square-ish display
                logo = ctk.CTkImage(light_image=img, dark_image=img, size=(160, 160))
                ctk.CTkLabel(fr, image=logo, text="").pack(pady=8)
                self._about_logo_ref = logo  # keep ref
        except Exception:
            pass
        ctk.CTkLabel(fr, text="توسعه نو", font=ctk.CTkFont(size=18, weight="bold")).pack(anchor="center", pady=(4, 2))
        ctk.CTkLabel(fr, text="newdevelopmentir@gmail.com", text_color=UI.get("muted", "#888")).pack(anchor="center")
        about = (
            f"Elf Ranr v{APP_VERSION}\n\n"
            "رانر محلی مدل‌های GGUF برای ویندوز ۷ تا ۱۱.\n"
            "چت · ایجنت · حافظه · مسیر QLoRA/LoRA\n\n"
            "توسعه نو\n"
            "\n"
            "ایمیل: newdevelopmentir@gmail.com\n"
        )
        box = ctk.CTkTextbox(fr, height=200)
        box.pack(fill="both", expand=True, pady=8)
        box.insert("1.0", about)
        box.configure(state="disabled")
        ctk.CTkButton(fr, text="باز کردن پوشه پروژه", command=lambda: self._open_path(ROOT)).pack(anchor="e", pady=6)

    def _backup_sessions(self):
        res = execute_tool("backup_sessions", {})
        messagebox.showinfo("پشتیبان", json.dumps(res, ensure_ascii=False, indent=2)[:1500])

    def _check_update(self):
        res = execute_tool("update_check", {})
        messagebox.showinfo("به‌روزرسانی", json.dumps(res, ensure_ascii=False, indent=2)[:1500])

    def _show_audit(self):
        import time as _t
        res = execute_tool("audit_list", {"limit": 40})
        items = res.get("items") or []
        lines = []
        for it in items[:40]:
            ts = it.get("ts")
            try:
                tstr = _t.strftime("%H:%M:%S", _t.localtime(float(ts)))
            except Exception:
                tstr = "?"
            lines.append(f"{tstr}  {it.get('tool')}  ok={it.get('ok')}  err={it.get('error') or '-'}")
        messagebox.showinfo("Audit", ("\n".join(lines) if lines else "خالی")[:2500])


    def _toggle_router(self):
        cfg = load_router_config()
        cfg["enabled"] = bool(self.router_sw.get())
        cfg["tool_model"] = (self.router_tool_var.get() or "").strip()
        save_router_config(cfg)
        self.router.cfg = cfg
        if not cfg["enabled"]:
            self.router.unload()
        self.set_status("Router: " + ("ON" if cfg["enabled"] else "OFF"))

    def _save_router_ui(self):
        cfg = load_router_config()
        cfg["tool_model"] = (self.router_tool_var.get() or "").strip()
        cfg["enabled"] = bool(self.router_sw.get()) if hasattr(self, "router_sw") else cfg.get("enabled")
        save_router_config(cfg)
        self.router.cfg = cfg
        messagebox.showinfo("Router", "ذخیره شد. مدل ابزار باید در models\\ باشد.")

    def _sync_router_switch(self):
        try:
            cfg = load_router_config()
            if hasattr(self, "router_sw"):
                if cfg.get("enabled"):
                    self.router_sw.select()
                else:
                    self.router_sw.deselect()
            if hasattr(self, "router_tool_var"):
                self.router_tool_var.set(str(cfg.get("tool_model") or ""))
        except Exception:
            pass


    def _build_term_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="#0c0c0c")
        self.pages["term"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(2, weight=1)
        top = ctk.CTkFrame(fr, fg_color="#0c0c0c")
        top.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        ctk.CTkLabel(top, text="ترمینال هوشمند  ·  دستورات سریع + چت", text_color=UI["accent"],
                     font=ui_font(14, "bold")).pack(side="left", padx=6)
        # quick command buttons (no typing)
        row1 = ctk.CTkFrame(top, fg_color="#0c0c0c")
        row1.pack(side="left", fill="x", expand=True)
        for lab, cmd in [
            ("help", "help"),
            ("ls", "ls"),
            ("pwd", "pwd"),
            ("cd ~", "cd ~"),
            ("models", "models"),
            ("clear", "clear"),
            ("status", "status"),
            ("doctor", "doctor"),
            ("whoami", "whoami"),
        ]:
            ctk.CTkButton(
                row1, text=lab, width=70, height=28,
                fg_color="#1a1a1a", text_color="#33ff33", border_width=1, border_color="#33ff33",
                command=lambda c=cmd: self._term_run_line(c),
            ).pack(side="left", padx=2, pady=1)
        self._term_btn_row2 = ctk.CTkFrame(fr, fg_color="#0c0c0c")
        self._term_btn_row2.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 4))
        for lab, cmd in [
            ("AI: سلام", "سلام، خودت را معرفی کن"),
            ("AI: کمک", "چه کارهایی می‌توانی انجام بدهی؟"),
            ("خلاصه", "گفتگوی تا اینجا را خلاصه کن"),
            ("کد Python", "یک hello world کوتاه پایتون بنویس"),
            ("OSINT؟", "ابزارهای OSINT دفاعی را فهرست کن"),
            ("Git؟", "دستورات git داخل این برنامه چیست؟"),
            ("Agent ON", "agent on"),
            ("سشن جدید", "/new"),
        ]:
            ctk.CTkButton(
                self._term_btn_row2, text=lab, width=100, height=28,
                fg_color="#102010", text_color="#66ff66", border_width=1, border_color="#2a5a2a",
                command=lambda c=cmd: self._term_run_line(c),
            ).pack(side="left", padx=2, pady=2)
        self.term_out = ctk.CTkTextbox(
            fr, fg_color="#0c0c0c", text_color="#33ff33",
            font=ctk.CTkFont(family="Consolas", size=13),
        )
        self.term_out.grid(row=2, column=0, sticky="nsew", padx=4, pady=4)
        self.term_out.insert("1.0", self._term_banner())
        self.term_out.configure(state="disabled")
        row = ctk.CTkFrame(fr, fg_color="#0c0c0c")
        row.grid(row=3, column=0, sticky="ew", padx=4, pady=4)
        row.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(row, text="user@gguf:~$", text_color="#33ff33",
                     font=ctk.CTkFont(family="Consolas", size=13, weight="bold")).grid(row=0, column=0, padx=(4, 6))
        self.term_in = ctk.CTkEntry(
            row, fg_color="#1a1a1a", text_color="#33ff33", border_color="#33ff33",
            font=ctk.CTkFont(family="Consolas", size=13),
        )
        self.term_in.grid(row=0, column=1, sticky="ew")
        self.term_in.bind("<Return>", lambda e: self._term_submit())
        ctk.CTkButton(row, text="Enter", width=70, fg_color="#1a1a1a", text_color="#33ff33",
                      border_width=1, border_color="#33ff33", command=self._term_submit).grid(row=0, column=2, padx=4)
        self.term_cwd = workspace_dir()
        self._restored_session = False
        self.term_history: list[str] = []
        self.term_hist_idx = -1
        self.term_in.bind("<Up>", self._term_hist_up)
        self.term_in.bind("<Down>", self._term_hist_down)

    def _term_banner(self) -> str:
        return (
            f"ترمینال Elf Ranr  ·  نسخه {APP_VERSION}\n"
            "مثل ترموکس: هر دستور سیستم اینجا اجرا می‌شود (cwd=workspace)\n"
            "داخلی: help · ls · pwd · cd · google <q> · ai <msg> · models\n"
            "جستجو بدون مدل: google کلمه\n\n"
        )

    def _term_write(self, text: str):
        self.term_out.configure(state="normal")
        self.term_out.insert("end", text)
        self.term_out.see("end")
        self.term_out.configure(state="disabled")

    def _term_submit(self):
        line = (self.term_in.get() or "").strip()
        self.term_in.delete(0, "end")
        if not line:
            return
        self._term_run_line(line)

    def _term_run_line(self, line: str):
        self._term_write(f"user@gguf:{self._term_prompt_path()}$ {line}\n")
        self.term_history.append(line)
        low = line.strip().lower()
        parts = line.split()
        cmd = parts[0].lower() if parts else ""

        if cmd in ("help", "?"):
            self._term_write(
                "دستورات داخلی:\n"
                "  help  ls  pwd  cd  cat  models  clear  doctor  status  whoami\n"
                "  google <query>   — جستجوی وب (بدون مدل)\n  suite            — وضعیت اسکنرهای امنیتی\n"
                "  ai <متن>        — ارسال به مدل (اگر لود باشد)\n"
                "هر دستور دیگر مثل ترموکس با شل سیستم اجرا می‌شود (cwd=workspace).\n"
            )
            return
        if cmd == "clear":
            self.term_out.configure(state="normal")
            self.term_out.delete("1.0", "end")
            self.term_out.insert("1.0", self._term_banner())
            self.term_out.configure(state="disabled")
            return
        if cmd == "pwd":
            self._term_write(str(self.term_cwd) + "\n")
            return
        if cmd == "whoami":
            self._term_write("user (GGUF Hub)\n")
            return
        if cmd == "status":
            m = self.engine.model_path.name if self.engine.model_path else "none"
            self._term_write(f"model={m} agent={self.agent_mode} osint={self.osint_mode} cwd={self.term_cwd}\n")
            return
        if cmd == "models":
            ms = list_models()
            if not ms:
                self._term_write("(no .gguf in models/) — از صفحه مدل‌ها دکمه افزودن را بزنید\n")
            else:
                for i, m in enumerate(ms):
                    self._term_write(f"  [{i}] {m.name}\n")
            return
        if cmd == "ls":
            try:
                target = self.term_cwd
                if len(parts) > 1:
                    target = (self.term_cwd / parts[1]).resolve()
                    if not str(target).startswith(str(workspace_dir().resolve())):
                        self._term_write("permission denied (outside workspace)\n")
                        return
                for x in sorted(target.iterdir()):
                    mark = "/" if x.is_dir() else ""
                    self._term_write(f"  {x.name}{mark}\n")
            except Exception as e:
                self._term_write(f"error: {e}\n")
            return
        if cmd == "cd":
            if len(parts) < 2 or parts[1] == "~":
                self.term_cwd = workspace_dir()
                self._term_write(str(self.term_cwd) + "\n")
                return
            try:
                nxt = (self.term_cwd / parts[1]).resolve()
                if not str(nxt).startswith(str(workspace_dir().resolve())):
                    self._term_write("permission denied (outside workspace)\n")
                    return
                if nxt.is_dir():
                    self.term_cwd = nxt
                    self._term_write(str(self.term_cwd) + "\n")
                else:
                    self._term_write("not a directory\n")
            except Exception as e:
                self._term_write(f"error: {e}\n")
            return
        if cmd == "cat" and len(parts) > 1:
            try:
                fp = (self.term_cwd / parts[1]).resolve()
                if not str(fp).startswith(str(workspace_dir().resolve())):
                    self._term_write("permission denied\n")
                    return
                data = fp.read_text(encoding="utf-8", errors="replace")[:8000]
                self._term_write(data + ("\n" if not data.endswith("\n") else ""))
            except Exception as e:
                self._term_write(f"error: {e}\n")
            return
        if low in ("agent on", "agent"):
            self.agent_mode = True
            try:
                self.agent_sw.select()
            except Exception:
                pass
            self._term_write("agent=ON\n")
            return
        if low in ("agent off",):
            self.agent_mode = False
            try:
                self.agent_sw.deselect()
            except Exception:
                pass
            self._term_write("agent=OFF\n")
            return
        if low in ("/new", "new"):
            self.messages.clear()
            self._term_write("session cleared\n")
            return
        if cmd == "doctor":
            res = execute_tool("doctor", {})
            self._term_write((res.get("summary_fa") or "") + "\n")
            for f in (res.get("findings") or [])[:12]:
                self._term_write(f"  [{f.get('level')}] {f.get('msg')}\n")
            return

        if cmd in ("bootstrap", "install-tools"):
            self._term_write("bootstrap requires confirmation — use GUI «نصب اسکنرها» or tools_auto_install confirm=true\n")
            def bwork():
                try:
                    res = execute_tool("tools_scan", {})
                except Exception as e:
                    res = {"error": str(e)}
                self.after(0, lambda: self._term_write(json.dumps(res, ensure_ascii=False, indent=2)[:6000] + "\n"))
            threading.Thread(target=bwork, daemon=True).start()
            return
        if cmd in ("redteam", "lab"):
            def rt_work():
                try:
                    res = execute_tool("redteam_lab_status", {})
                except Exception as e:
                    res = {"error": str(e)}
                self.after(0, lambda: self._term_write(json.dumps(res, ensure_ascii=False, indent=2)[:8000] + "\n"))
            threading.Thread(target=rt_work, daemon=True).start()
            return
        if cmd in ("suite", "secstatus", "scanners"):
            def suite_work():
                try:
                    res = execute_tool("security_suite_status", {})
                except Exception as e:
                    res = {"ok": False, "error": str(e)}
                def done():
                    self._term_write(json.dumps(res, ensure_ascii=False, indent=2)[:8000] + "\n")
                self.after(0, done)
            threading.Thread(target=suite_work, daemon=True).start()
            return
        if cmd == "echo":
            self._term_write((line.split(None, 1)[1] if " " in line else "") + "\n")
            return
        if cmd in ("export", "set") and "=" in line:
            # set VAR=value for this process env (session)
            try:
                body = line.split(None, 1)[1] if " " in line else line
                k, v = body.split("=", 1)
                import os as _os
                _os.environ[k.strip()] = v.strip().strip('"').strip("'")
                self._term_write(f"set {k.strip()}\n")
            except Exception as e:
                self._term_write(f"export error: {e}\n")
            return
        if cmd == "env":
            import os as _os
            keys = sorted(_os.environ.keys())
            for k in keys[:80]:
                self._term_write(f"{k}={_os.environ.get(k,'')[:120]}\n")
            if len(keys) > 80:
                self._term_write(f"... ({len(keys)} vars)\n")
            return

        # google search (no model needed)
        if cmd in ("google", "search", "g"):
            q = line.split(None, 1)[1].strip() if " " in line else ""
            if not q:
                self._term_write("usage: google <query>\n")
                return
            self._term_write(f"searching: {q}\n")
            def gwork():
                try:
                    res = execute_tool("osint_google", {"query": q, "max_results": 8})
                except Exception as e:
                    res = {"ok": False, "error": str(e)}
                def done():
                    if not res.get("ok"):
                        self._term_write(f"search error: {res.get('error')}\n")
                        return
                    for i, item in enumerate(res.get("results") or [], 1):
                        self._term_write(f"{i}. {item.get('title')}\n   {item.get('url')}\n   {item.get('snippet','')}\n")
                    self._term_write(f"({res.get('count', 0)} results)\n")
                self.after(0, done)
            threading.Thread(target=gwork, daemon=True).start()
            return

        # explicit AI: "ai hello"
        if cmd == "ai":
            prompt = line.split(None, 1)[1].strip() if " " in line else ""
            if not prompt:
                self._term_write("usage: ai <message>\n")
                return
            if not self.engine.llm:
                self._term_write("مدل لود نشده — از صفحه مدل‌ها لود کنید.\n")
                return
            self._term_write("AI...\n")
            self.messages.append({"role": "user", "content": prompt})
            self.busy = True
            def aiwork():
                try:
                    stream = self.engine.chat(
                        self._build_messages(),
                        temperature=_safe_float(self.cfg.get("temperature", 0.7), 0.7, 0, 2),
                        max_tokens=_safe_int(self.cfg.get("max_tokens", 1024), 1024, 16, 8192),
                        top_p=_safe_float(self.cfg.get("top_p", 0.9), 0.9, 0, 1),
                        stream=True,
                    )
                    for chunk in stream:
                        if not self.busy:
                            break
                        try:
                            delta = ((chunk.get("choices") or [{}])[0].get("delta") or {})
                            tok = delta.get("content") or ""
                        except Exception:
                            tok = ""
                        if tok:
                            self.after(0, lambda t=tok: self._term_write(t))
                    self.after(0, lambda: self._term_write("\n"))
                except Exception as e:
                    self.after(0, lambda: self._term_write(f"\nerror: {e}\n"))
                finally:
                    self.busy = False
            threading.Thread(target=aiwork, daemon=True).start()
            return

        # Termux-style: any other command → system shell in workspace cwd
        def shwork():
            try:
                res = execute_tool(
                    "shell_run",
                    {"command": line, "cwd": str(getattr(self, "term_cwd", None) or ""), "timeout": 180},
                )
            except Exception as e:
                res = {"ok": False, "error": str(e)}
            out = (res.get("stdout") or res.get("output") or "")
            err = (res.get("stderr") or "")
            if res.get("blocked"):
                err = res.get("error") or "blocked"
            if res.get("error") and not out and not err:
                err = str(res.get("error"))
            parts = []
            if out:
                parts.append(out.rstrip())
            if err:
                parts.append(err.rstrip())
            code = res.get("returncode", res.get("code", "?"))
            sec = res.get("seconds")
            meta = f"[exit {code}" + (f" · {sec}s" if sec is not None else "") + "]"
            if not parts:
                text = meta + "\n"
            else:
                text = "\n".join(parts) + "\n" + meta + "\n"
            def done():
                self._term_write(text)
            self.after(0, done)
        threading.Thread(target=shwork, daemon=True).start()

    def _term_prompt_path(self) -> str:
        try:
            rel = self.term_cwd.relative_to(workspace_dir())
            s = str(rel).replace("\\", "/")
            return "~" if s in (".", "") else "~/" + s
        except Exception:
            return "~"


    def _try_chat_command(self, text: str) -> bool:
        """If message is a terminal-like command, run it in chat (no model needed)."""
        line = (text or "").strip()
        if not line:
            return False
        low = line.lower()
        parts = line.split()
        cmd = parts[0].lower() if parts else ""
        builtins = {
            "help", "?", "ls", "pwd", "cd", "models", "clear", "status", "doctor",
            "whoami", "cat", "agent", "new",
        }
        # single-token or known multi
        if cmd not in builtins and not low.startswith("cd ") and not low.startswith("cat "):
            if low not in ("agent on", "agent off", "/new"):
                return False
        self._log_chat("user", line)
        # ensure term_cwd
        if not hasattr(self, "term_cwd") or self.term_cwd is None:
            self.term_cwd = workspace_dir()
        self._restored_session = False

        def out(msg: str):
            self._log_chat("system", msg)

        if cmd in ("help", "?"):
            out(
                "دستورات چت/ترمینال:\n"
                "help · ls · pwd · cd <dir> · models · clear · status · doctor · whoami\n"
                "cat <file> · agent on/off · new\n"
                "دکمه‌های میانبر در صفحه ترمینال هم همین‌ها را می‌زنند.\n"
                "بقیه پیام‌ها → مدل AI"
            )
            return True
        if cmd == "clear" or low == "new" or low == "/new":
            self.messages.clear()
            self._clear_chat_view()
            out("سشن پاک شد")
            return True
        if cmd == "pwd":
            out(str(getattr(self, "term_cwd", workspace_dir())))
            return True
        if cmd == "whoami":
            out("user (GGUF Hub)")
            return True
        if cmd == "status":
            m = self.engine.model_path.name if self.engine.model_path else "none"
            out(f"model={m} | agent={self.agent_mode} | osint={self.osint_mode}")
            return True
        if cmd == "models":
            ms = list_models()
            out("\n".join(f"• {m.name}" for m in ms) if ms else "مدلی در models/ نیست")
            return True
        if cmd == "ls":
            try:
                target = self.term_cwd
                if len(parts) > 1:
                    target = (self.term_cwd / parts[1]).resolve()
                    if not str(target).startswith(str(workspace_dir().resolve())):
                        out("permission denied")
                        return True
                lines = []
                for x in sorted(target.iterdir()):
                    lines.append(x.name + ("/" if x.is_dir() else ""))
                out("\n".join(lines) if lines else "(empty)")
            except Exception as e:
                out(str(e))
            return True
        if cmd == "cd":
            if len(parts) < 2 or parts[1] == "~":
                self.term_cwd = workspace_dir()
            else:
                try:
                    nxt = (self.term_cwd / parts[1]).resolve()
                    if not str(nxt).startswith(str(workspace_dir().resolve())):
                        out("permission denied")
                        return True
                    if nxt.is_dir():
                        self.term_cwd = nxt
                    else:
                        out("not a directory")
                        return True
                except Exception as e:
                    out(str(e))
                    return True
            out(str(self.term_cwd))
            return True
        if cmd == "cat" and len(parts) > 1:
            try:
                fp = (self.term_cwd / parts[1]).resolve()
                if not str(fp).startswith(str(workspace_dir().resolve())):
                    out("permission denied")
                    return True
                out(fp.read_text(encoding="utf-8", errors="replace")[:8000])
            except Exception as e:
                out(str(e))
            return True
        if cmd == "doctor":
            res = execute_tool("doctor", {})
            lines = [str(res.get("summary_fa") or "")]
            for f in (res.get("findings") or [])[:15]:
                lines.append(f"[{f.get('level')}] {f.get('msg')}")
            out("\n".join(lines))
            return True
        if low in ("agent on", "agent"):
            self.agent_mode = True
            try:
                self.agent_sw.select()
            except Exception:
                pass
            out("Agent ON")
            return True
        if low == "agent off":
            self.agent_mode = False
            try:
                self.agent_sw.deselect()
            except Exception:
                pass
            out("Agent OFF")
            return True
        return False

    def _chat_cmd_btn(self, cmd: str):
        if not self._try_chat_command(cmd):
            # treat as message
            self._clear_input()
            self.input.insert(0, cmd)
            self._on_send()


    def _autosave_session(self):
        """Silent save of current chat to sessions/."""
        try:
            from datetime import datetime, timezone
            from session_store import enforce_session_limit
            path = sessions_dir() / f"session_{self.session_id}.json"
            data = {
                "id": self.session_id,
                "title": getattr(self, "session_title", None) or f"Chat {self.session_id}",
                "topic": getattr(self, "session_topic_name", None) or "عمومی",
                "model": getattr(getattr(self, "engine", None), "model_path", None) and str(Path(self.engine.model_path).name),
                "profile": getattr(self, "profile_name", "default"),
                "messages": list(getattr(self, "messages", []) or []),
                "saved_at": datetime.now(timezone.utc).isoformat(),
            }
            path.write_text(__import__("json").dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            enforce_session_limit()
        except Exception:
            pass

    def _restore_last_session_soft(self):
        """Load last autosaved session messages if chat empty."""
        try:
            if self._restored_session or self.messages:
                return
            self._restored_session = True
            res = execute_tool("session_restore_last", {})
            if not res.get("ok"):
                return
            data = res.get("data") or {}
            msgs = data.get("messages") or []
            if not msgs:
                return
            self.messages = list(msgs)[-80:]
            self.session_id = data.get("id") or self.session_id
            for m in self.messages[-20:]:
                self._log_chat(m.get("role") or "user", str(m.get("content") or "")[:1500])
            self.set_status("آخرین سشن بازیابی شد")
        except Exception:
            pass


    def _restore_backup(self):
        res = execute_tool("backup_restore", {})
        messagebox.showinfo("بازیابی", json.dumps(res, ensure_ascii=False, indent=2)[:1500])
        try:
            self._refresh_sessions_ui()
        except Exception:
            pass

    def _download_update(self):
        if not messagebox.askyesno("به‌روزرسانی", "دانلود آخرین Setup/zip از GitHub Releases؟"):
            return
        try:
            from update_check import download_latest_asset
            res = download_latest_asset()
        except Exception as e:
            res = {"ok": False, "error": str(e)}
        messagebox.showinfo("دانلود", json.dumps(res, ensure_ascii=False, indent=2)[:1500])

    def _build_api_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["api"] = fr
        ctk.CTkLabel(fr, text="API محلی (OpenAI-compatible)", font=ui_font(18, "bold")).pack(anchor="e", pady=8)
        ctk.CTkLabel(fr, text="scripts/start_openai_api.bat — پورت 8787", text_color="gray").pack(anchor="e")
        box = ctk.CTkTextbox(fr, height=360)
        box.pack(fill="both", expand=True, pady=8)
        sample = (
            "کلید ابری لازم نیست.\n\n"
            "1) scripts\\start_openai_api.bat\n"
            "2) GET  http://127.0.0.1:8787/v1/models\n"
            "3) POST http://127.0.0.1:8787/v1/chat/completions\n\n"
            "PowerShell:\n"
            "Invoke-RestMethod http://127.0.0.1:8787/v1/models\n"
        )
        box.insert("1.0", sample)
        box.configure(state="disabled")
        ctk.CTkButton(fr, text="باز کردن پوشه scripts", command=lambda: self._open_path(ROOT / "scripts")).pack(anchor="e", pady=4)


    def _term_hist_up(self, event=None):
        if not self.term_history:
            return "break"
        if self.term_hist_idx < 0:
            self.term_hist_idx = len(self.term_history) - 1
        else:
            self.term_hist_idx = max(0, self.term_hist_idx - 1)
        self.term_in.delete(0, "end")
        self.term_in.insert(0, self.term_history[self.term_hist_idx])
        return "break"

    def _term_hist_down(self, event=None):
        if not self.term_history or self.term_hist_idx < 0:
            return "break"
        self.term_hist_idx += 1
        self.term_in.delete(0, "end")
        if self.term_hist_idx >= len(self.term_history):
            self.term_hist_idx = -1
            return "break"
        self.term_in.insert(0, self.term_history[self.term_hist_idx])
        return "break"


def main():
    if not _HAS_CTK:
        print("[ERROR] customtkinter / tkinter is not available.")
        print("Run SETUP.bat or reinstall the full offline Setup EXE.")
        try:
            input("Press Enter to close...")
        except Exception:
            pass
        raise SystemExit(1)
    try:
        for d in ("models", "sessions", "workspace", "memory", "books", "logs"):
            (ROOT / d).mkdir(parents=True, exist_ok=True)
        app = AppHub()
        try:
            models = list_models()
            if not models:
                app.set_status("آماده | بدون مدل — چت با RAG/وب/ابزار فعال است؛ با لود مدل، چت با مدل هم فعال می‌شود")
                app.after(600, lambda: app._log_chat(
                    "system",
                    "مدل GGUF لود نشده. رابط باز است.\n"
                    "• چت بدون مدل: همین الان فعال (کتاب‌ها + وب + ابزار)\n""• چت با مدل: فایل .gguf را در مدل‌ها لود کنید (Win8/10/11)\n""• تنظیمات → حالت چت: خودکار / با مدل / بدون مدل\n"
                    "• برای چت کامل: یک فایل .gguf در پوشه models بگذارید و از صفحه «مدل‌ها» لود کنید."
                ))
        except Exception:
            pass
        app.protocol("WM_DELETE_WINDOW", app.destroy)
        app.mainloop()
    except Exception:
        traceback.print_exc()
        try:
            log_path = ROOT / "logs" / "launch.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as f:
                f.write("\n--- app_hub crash ---\n")
                traceback.print_exc(file=f)
        except Exception:
            pass
        print("\n[ERROR] UI crashed. See logs\\launch.log")
        try:
            input("Press Enter to close...")
        except Exception:
            pass
        raise SystemExit(1)


if __name__ == "__main__":
    main()
