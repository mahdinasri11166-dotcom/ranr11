"""
chat_ui.py — چت و استریم
Team: توسعه نو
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
from config_loader import workspace_dir, sessions_dir
try:
    from ui_theme import DEFAULT_UI, bind_theme, ui as theme_ui
except Exception:
    DEFAULT_UI = {}
    def bind_theme(*a, **k): pass
    def theme_ui(k, d="#151c2c"): return d



UI: dict = {
    "bg": "#0a0a0a",
    "panel": "#0b1220",
    "card": "#151c2c",
    "border": "#1f2937",
    "text": "#e5e7eb",
    "muted": "#9ca3af",
    "accent": "#a3e635",
    "danger": "#ef4444",
    "nav_active": "#1a2332",
    "nav_hover": "#1e293b",
    "text_dim": "#6b7280",
}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    base = dict(DEFAULT_UI) if DEFAULT_UI else {}
    UI = {**base, **(UI or {}), **(ui_dict or {})}
    ui_font = font_fn
    try:
        bind_theme(UI, font_fn)
    except Exception:
        pass


def _ui(key: str, default: str = "#151c2c") -> str:
    return (UI or {}).get(key, default)


class ChatUIMixin:
    def _build_chat_page(self):
        """Grok-like chat: transcript + composer with attach."""
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["chat"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(1, weight=1)

        # Header bar
        head = ctk.CTkFrame(fr, fg_color=_ui("card", "#151c2c"), corner_radius=16, height=52)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        head.grid_propagate(False)
        self.model_label = ctk.CTkLabel(head, text="مدل: —", font=ui_font(13, "bold"))
        self.model_label.pack(side="left", padx=16, pady=12)
        ctk.CTkButton(head, text="ابزارها", width=72, height=30, fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=lambda: self.show_page("tools")).pack(side="right", padx=6)
        ctk.CTkButton(head, text="گفتگوی جدید", width=100, height=30, fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=lambda: self._handle_slash("/new")).pack(side="right", padx=4)
        ctk.CTkButton(head, text="کپی چت", width=70, height=30, fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=self._copy_chat_all).pack(side="right", padx=2)

        self.osint_sw = ctk.CTkSwitch(head, text="جستجوی وب", width=90, command=self._toggle_osint)
        self.osint_sw.pack(side="right", padx=8)
        self.agent_sw = ctk.CTkSwitch(head, text="ایجنت", width=70, command=self._toggle_agent)
        self.agent_sw.pack(side="right", padx=4)
        try:
            self.agent_sw.select()  # auto tool-use ON by default
            self.agent_mode = True
        except Exception:
            pass

        # Transcript
        self.chat_box = ctk.CTkTextbox(
            fr, wrap="word", font=ui_font(14),
            fg_color=UI["panel2"], corner_radius=18, border_width=1, border_color=_ui("border", "#1f2937"),
            text_color=_ui("text"),
        )
        self.chat_box.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        self.chat_box.configure(state="disabled")
        self._bind_clipboard(self.chat_box)

        # first-run hint is logged in __init__; keep box clean


        # Composer card
        composer = ctk.CTkFrame(fr, fg_color=_ui("card", "#151c2c"), corner_radius=22, border_width=1, border_color=_ui("border", "#1f2937"))
        composer.grid(row=2, column=0, sticky="ew")
        composer.grid_columnconfigure(0, weight=1)

        self.attach_label = ctk.CTkLabel(composer, text="", text_color=_ui("muted", "#9ca3af"), anchor="w")
        self.attach_label.grid(row=0, column=0, columnspan=4, sticky="ew", padx=14, pady=(10, 0))

        self.input = ctk.CTkTextbox(composer, height=78, font=ui_font(14),
                                   fg_color=UI["panel2"], corner_radius=12)
        self._bind_clipboard(self.input)
        self.input.grid(row=1, column=0, columnspan=4, sticky="ew", padx=12, pady=(6, 8))
        self.input.bind("<Control-Return>", lambda e: self._on_send())

        tools = ctk.CTkFrame(composer, fg_color="transparent")
        tools.grid(row=2, column=0, columnspan=4, sticky="ew", padx=10, pady=(0, 10))
        ctk.CTkButton(tools, text="＋ فایل", width=80, height=34, corner_radius=10,
                      fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=self._attach_files).pack(side="left", padx=3)
        ctk.CTkButton(tools, text="تصویر/PDF", width=90, height=34, corner_radius=10,
                      fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=self._attach_docs).pack(side="left", padx=3)
        ctk.CTkButton(tools, text="پاک پیوست", width=80, height=34, corner_radius=10,
                      fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                      command=self._clear_attachments).pack(side="left", padx=3)
        ctk.CTkButton(tools, text="توقف", width=70, height=34, corner_radius=10,
                      fg_color="#333", command=self._on_stop).pack(side="right", padx=3)
        self.send_btn = ctk.CTkButton(tools, text="ارسال", width=100, height=34, corner_radius=10,
                                      fg_color=_ui("accent", "#a3e635"), text_color="#0a0a0a", hover_color="#bef264",
                                      command=self._on_send)
        self.send_btn.pack(side="right", padx=3)

        # quick chips
        chips = ctk.CTkFrame(fr, fg_color="transparent")
        chips.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        for lab, cmd in [("پاک‌سازی", "clear"), ("وضعیت", "status"), ("لیست مدل‌ها", "models")]:
            ctk.CTkButton(chips, text=lab, height=28, width=100, corner_radius=14,
                          fg_color=_ui("panel", "#0b1220"), hover_color=_ui("nav_hover"),
                          command=lambda c=cmd: self._chat_cmd_btn(c)).pack(side="left", padx=3)
        ctk.CTkButton(chips, text="👍 خوب", height=28, width=70, command=lambda: self._rate_last(5)).pack(side="left", padx=3)
        ctk.CTkButton(chips, text="👎 بد", height=28, width=70, command=lambda: self._rate_last(1)).pack(side="left", padx=3)
        ctk.CTkButton(chips, text="☁ ابری", height=28, width=70, command=self._cloud_reply).pack(side="left", padx=3)


    def _attach_files(self):
        paths = filedialog.askopenfilenames(
            title="افزودن فایل به چت",
            filetypes=[
                ("All supported", "*.txt *.md *.py *.json *.csv *.log *.pdf *.png *.jpg *.jpeg *.webp"),
                ("Text", "*.txt *.md *.py *.json *.csv *.log"),
                ("All", "*.*"),
            ],
        )
        for pth in paths:
            path = Path(pth)
            if path not in self.attachments:
                self.attachments.append(path)
        self._refresh_attach_label()


    def _attach_docs(self):
        paths = filedialog.askopenfilenames(
            title="تصویر یا PDF",
            filetypes=[("Docs", "*.pdf *.png *.jpg *.jpeg *.webp *.gif"), ("All", "*.*")],
        )
        for pth in paths:
            path = Path(pth)
            if path not in self.attachments:
                self.attachments.append(path)
        self._refresh_attach_label()


    def _clear_attachments(self):
        self.attachments.clear()
        self._refresh_attach_label()


    def _refresh_attach_label(self):
        if not self.attachments:
            self.attach_label.configure(text="")
            return
        names = ", ".join(p.name for p in self.attachments[:6])
        more = f"  (+{len(self.attachments)-6})" if len(self.attachments) > 6 else ""
        self.attach_label.configure(text=f"پیوست‌ها ({len(self.attachments)}): {names}{more}")


    def _read_attachments_text(self) -> str:
        try:
            from continuous_learn import learn_from_file
            for _ap in getattr(self, "attachments", []) or []:
                try:
                    learn_from_file(_ap)
                except Exception:
                    pass
        except Exception:
            pass

        """Extract text from attachments for context injection."""
        chunks = []
        for path in self.attachments[:8]:
            try:
                suffix = path.suffix.lower()
                if suffix in {".txt", ".md", ".py", ".json", ".csv", ".log", ".yml", ".yaml", ".toml"}:
                    text = path.read_text(encoding="utf-8", errors="replace")[:12000]
                    chunks.append(f"[FILE {path.name}]\n{text}")
                elif suffix == ".pdf":
                    try:
                        from file_extract import extract_text
                        text = (extract_text(str(path)) or "")[:12000]
                    except Exception:
                        text = "(pdf extract unavailable)"
                    chunks.append(f"[PDF {path.name}]\n{text}")
                elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                    chunks.append(f"[IMAGE {path.name}] path={path} (binary attached — describe if vision unavailable)")
                else:
                    # best-effort text
                    try:
                        text = path.read_text(encoding="utf-8", errors="replace")[:8000]
                        chunks.append(f"[FILE {path.name}]\n{text}")
                    except Exception:
                        chunks.append(f"[FILE {path.name}] (binary)")
            except Exception as e:
                chunks.append(f"[FILE {path.name}] error: {e}")
        return "\n\n".join(chunks)



    def _log_chat(self, role: str, text: str):
        if role == "tool" and text and len(text) > 6000:
            text = text[:6000] + "\n… [truncated]"
        if role == "user":
            head = "╭─  شما"
            body_prefix = "│  "
            foot = "╰────────"
        elif role == "assistant":
            head = "╭─  دستیار"
            body_prefix = "│  "
            foot = "╰────────"
        elif role == "system":
            head = "· سیستم"
            body_prefix = "  "
            foot = ""
        else:
            head = f"╭─  {role}"
            body_prefix = "│  "
            foot = "╰────────"
        lines = str(text).splitlines() or [""]
        body = "\n".join(body_prefix + ln for ln in lines)
        block = f"\n{head}\n{body}\n{foot}\n" if foot else f"\n{head}\n{body}\n"
        try:
            self.chat_box.configure(state="normal")
            self.chat_box.insert("end", block)
            # trim rarely (every ~80 inserts) to avoid index cost
            n = getattr(self, "_log_count", 0) + 1
            self._log_count = n
            if n % 80 == 0:
                try:
                    line_count = int(float(self.chat_box.index("end-1c").split(".")[0]))
                    if line_count > 2400:
                        self.chat_box.delete("1.0", f"{line_count - 1800}.0")
                except Exception:
                    pass
            self.chat_box.see("end")
            self.chat_box.configure(state="disabled")
        except Exception:
            pass



    def _chat_mode_label(self) -> str:
        if getattr(self, "chat_mode", "auto") == "no_model":
            return "حالت: بدون مدل (RAG + وب + ابزار)"
        if self.engine.llm:
            backend = getattr(self.engine, "backend", "") or "model"
            return f"حالت: با مدل ({backend})"
        return "حالت: بدون مدل — مدل لود نشده (RAG + وب + ابزار)"


    def _set_chat_mode(self, mode: str):
        self.chat_mode = mode if mode in ("auto", "no_model", "model") else "auto"
        try:
            self.cfg["chat_mode"] = self.chat_mode
            save_ini(self.cfg)
        except Exception:
            pass
        self.set_status(self._chat_mode_label())
        self._log_chat("system", self._chat_mode_label())


    def _on_send(self):
        if self.busy:
            return
        import time as _time
        now = _time.time()
        if now - getattr(self, "_last_send_ts", 0) < 0.35:
            return
        self._last_send_ts = now
        text = self._get_input_text()
        if not text:
            return
        self._clear_input()
        if text.startswith("/"):
            self._handle_slash(text)
            return
        if self._try_chat_command(text):
            return
        force_no = getattr(self, "chat_mode", "auto") == "no_model"
        if force_no or not self.engine.llm:
            # No local model (or user chose بدون مدل): intent → tool, else RAG+web
            self.messages.append({"role": "user", "content": text})
            self._log_chat("user", text)
            try:
                routed = route_intent(text)
            except Exception:
                routed = None
            if routed:
                self.busy = True
                self.send_btn.configure(state="disabled")
                self.set_status("اجرای ابزار…")
                if self._run_routed_tool(routed):
                    self.busy = False
                    try:
                        self.send_btn.configure(state="normal")
                    except Exception:
                        pass
                    self.set_status("آماده")
                    return
            self.busy = True
            self.send_btn.configure(state="disabled")
            self.set_status("بدون مدل محلی — پاسخ از RAG + وب…")
            threading.Thread(target=self._generate_no_model, args=(text,), daemon=True).start()
            return
        att_ctx = self._read_attachments_text()
        if att_ctx:
            text = text + "\n\n# Attachments\n" + att_ctx
            self._log_chat("system", f"پیوست: {len(self.attachments)} فایل")
            self.attachments.clear()
            self._refresh_attach_label()
        self.messages.append({"role": "user", "content": text})
        self._log_chat("user", text)
        try:
            from tool_budget import reset_turn
            reset_turn()
        except Exception:
            pass
        # Persian natural language → tool (fast path; model then summarizes)
        try:
            routed = route_intent(text)
        except Exception:
            routed = None
        if routed:
            self.busy = True
            self._asst_started = False
            self.send_btn.configure(state="disabled")
            self.set_status("اجرای ابزار…")
            if self._run_routed_tool(routed):
                return
        self.busy = True
        self._asst_started = False
        self.send_btn.configure(state="disabled")
        self.set_status("در حال پاسخ…")
        threading.Thread(target=self._generate, daemon=True).start()



    def _generate_no_model(self, query: str):
        """Fallback when no GGUF is loaded: answer from books (RAG) + web search."""
        parts = []
        parts.append("💬 حالت بدون مدل فعال است. پاسخ از کتاب‌های محلی (RAG)، وب و ابزارها.\n""برای چت با GGUF: صفحه مدل‌ها → لود. در تنظیمات می‌توانید حالت را عوض کنید.\n")
        # 1) Local RAG from books/
        try:
            from rag_local import rag_search, build_index, INDEX_PATH
            if not INDEX_PATH.exists():
                try:
                    build_index()
                except Exception:
                    pass
            res = rag_search(query, top_k=5)
            hits = []
            if isinstance(res, dict):
                hits = res.get("results") or res.get("hits") or []
                if not res.get("ok") and not hits:
                    hits = []
            if hits:
                parts.append("## از کتاب‌ها / دانش محلی\n")
                for i, h in enumerate(hits[:5], 1):
                    if isinstance(h, dict):
                        src = h.get("source") or h.get("id") or ""
                        snip = (h.get("text") or h.get("snippet") or "")[:500]
                        parts.append(f"{i}. ({src})\n{snip}\n")
                    else:
                        parts.append(f"{i}. {str(h)[:500]}\n")
            else:
                parts.append("## دانش محلی\nنتیجه‌ای در books/ و memory یافت نشد. فایل‌های txt/md را در پوشه books قرار دهید و ایندکس بسازید.\n")
        except Exception as e:
            parts.append(f"## دانش محلی\nخطا در RAG: {e}\n")

        # 2) Web search (public DuckDuckGo via OSINT tool)
        try:
            res = execute_tool("osint_search", {"query": query, "max_results": 5})
            if not res.get("ok"):
                res = execute_tool("osint_duckduckgo", {"query": query, "max_results": 5})
            if res.get("ok"):
                data = res.get("results") or res.get("items") or res.get("data") or res
                parts.append("## نتایج جستجوی وب\n")
                if isinstance(data, list):
                    for i, item in enumerate(data[:5], 1):
                        if isinstance(item, dict):
                            title = item.get("title") or item.get("name") or ""
                            url = item.get("url") or item.get("href") or item.get("link") or ""
                            snip = item.get("snippet") or item.get("body") or item.get("description") or ""
                            parts.append(f"{i}. {title}\n{url}\n{str(snip)[:300]}\n")
                        else:
                            parts.append(f"{i}. {str(item)[:400]}\n")
                elif isinstance(data, dict) and data.get("results"):
                    for i, item in enumerate(data["results"][:5], 1):
                        parts.append(f"{i}. {item}\n")
                elif isinstance(data, str):
                    parts.append(data[:2000])
                else:
                    parts.append(str(data)[:2000])
            else:
                err = res.get("error") or res.get("message") or "جستجوی وب در دسترس نیست (اینترنت یا پروکسی را بررسی کنید)"
                parts.append(f"## جستجوی وب\n{err}\n")
        except Exception as e:
            parts.append(f"## جستجوی وب\nخطا: {e}\n")
        parts.append("\n---\nبرای پاسخ کامل‌تر یک فایل .gguf در پوشه models قرار دهید و از صفحه «مدل‌ها» لود کنید.")
        reply = "\n".join(parts)
        self.messages.append({"role": "assistant", "content": reply})
        try:
            from continuous_learn import learn_from_chat
            _u = ""
            for _m in reversed(self.messages):
                if _m.get("role") == "user":
                    _u = str(_m.get("content") or "")
                    break
            learn_from_chat(_u, reply)
        except Exception:
            pass
        def _done():
            self._log_chat("assistant", reply)
            self.busy = False
            self.send_btn.configure(state="normal")
            self.set_status("آماده | مدل: — (حالت RAG+وب)")
        try:
            self.after(0, _done)
        except Exception:
            _done()



    def _generate(self):
        try:
            # Augment: RAG (books) + web → inject for model to read, then answer
            try:
                last_user = ""
                for m in reversed(self.messages):
                    if m.get("role") == "user" and not str(m.get("content", "")).startswith("[tool result"):
                        last_user = str(m.get("content") or "")
                        break
                if last_user and not last_user.startswith("{"):
                    ctx = self._gather_augment_context(last_user, use_web=True, use_rag=True)
                    if ctx:
                        # inject as system context once per turn
                        self.messages.append({
                            "role": "system",
                            "content": "[Context for this answer — books + web]\n" + ctx[:6000],
                        })
                        try:
                            self.after(0, lambda: self._log_chat("system", "منابع RAG + وب برای مدل آماده شد."))
                        except Exception:
                            pass
            except Exception:
                pass
            # Dual router: optional small model suggests tool JSON first
            if self.agent_mode and getattr(self, "router", None) and self.router.enabled():
                try:
                    from agent_tools import tools_schema_for_prompt
                    err = self.router.ensure_tool_model(
                        n_ctx=2048,
                        n_gpu_layers=_safe_int(self.cfg.get("n_gpu_layers", 0), 0, -1, 999),
                        n_threads=_safe_int(self.cfg.get("threads", 4), 4, 1, 64),
                    )
                    if not err:
                        plan = self.router.plan_tools(self.messages[-8:], tools_schema_for_prompt(include_osint=True))
                        parsed = extract_tool_json(plan)
                        if parsed:
                            self.after(0, lambda: self._log_chat("system", "[Router] tool=" + str(parsed.get("tool"))))
                            self.after(0, lambda p=json.dumps(parsed, ensure_ascii=False): self._maybe_tool(p))
                            # still continue main model for user-facing answer
                except Exception:
                    pass
            from runtime_metrics import GenTimer
            _timer = GenTimer(str(getattr(self.engine, "model_path", "") or ""))
            _timer.start()
            stream = self.engine.chat(
                self._build_messages(),
                temperature=_safe_float(self.cfg.get("temperature", 0.7), 0.7, 0, 2),
                max_tokens=_safe_int(self.cfg.get("max_tokens", 1024), 1024, 16, 8192),
                top_p=_safe_float(self.cfg.get("top_p", 0.9), 0.9, 0, 1),
                stream=True,
            )
            full = []
            for chunk in stream:
                if not self.busy:
                    break
                try:
                    choices = chunk.get("choices") or [{}]
                    delta = (choices[0] or {}).get("delta") or {}
                    token = delta.get("content") or ""
                except Exception:
                    token = ""
                if token:
                    full.append(token)
                    try:
                        _timer.on_token()
                    except Exception:
                        pass
                    self.after(0, lambda t=token: self._append_token(t))
            reply = "".join(full).strip()
            try:
                m = _timer.finish(backend=getattr(self.engine, "backend", None))
                self.after(0, lambda: self.set_status(f"⚡ {m.get('tokens_per_s')} tok/s | TTFT {m.get('ttft_s')}s"))
            except Exception:
                pass
            try:
                self.after(0, self._flush_tokens)
            except Exception:
                pass
            self._asst_started = False
            if reply:
                self.messages.append({"role": "assistant", "content": reply})
                try:
                    from continuous_learn import learn_from_chat
                    _u = ""
                    for _m in reversed(self.messages):
                        if _m.get("role") == "user":
                            _u = str(_m.get("content") or "")
                            break
                    learn_from_chat(_u, reply)
                except Exception:
                    pass
                try:
                    from session_store import session_prefs
                    cap = int(session_prefs().get("max_messages_display") or 400)
                except Exception:
                    cap = 400
                if len(self.messages) > cap:
                    self.messages = self.messages[-(cap * 2 // 3):]
                try:
                    self.after(0, self._autosave_session)
                except Exception:
                    pass
                if self.engine.llm or self.agent_mode or self.osint_mode:
                    self.after(0, lambda: self._maybe_tool(reply))
        except Exception as e:
            err = f"Error: {e}\n{traceback.format_exc()[:400]}"
            self.after(0, lambda: self._log_chat("system", err))
        finally:
            self.busy = False
            def _done():
                self.send_btn.configure(state="normal")
                name = self.engine.model_path.name if self.engine.model_path else "—"
                self.set_status(f"آماده | مدل: {name}")
            self.after(0, _done)


    def _export_chat(self):
        if not self.messages:
            messagebox.showinfo("خروجی", "پیامی برای خروجی نیست")
            return
        dest = filedialog.asksaveasfilename(
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("JSON", "*.json")],
            initialfile=f"chat_{self.session_id}.md",
        )
        if not dest:
            return
        path = Path(dest)
        try:
            if path.suffix.lower() == ".json":
                path.write_text(json.dumps(self.messages, ensure_ascii=False, indent=2), encoding="utf-8")
            else:
                lines = [f"# Chat {self.session_id}", ""]
                for m in self.messages:
                    lines.append(f"## {m.get('role')}\n\n{m.get('content', '')}\n")
                path.write_text("\n".join(lines), encoding="utf-8")
            messagebox.showinfo("خروجی", f"ذخیره شد:\n{path}")
        except Exception as e:
            messagebox.showerror("خطا", str(e))


    def _clear_chat_view(self):
        self.chat_box.configure(state="normal")
        self.chat_box.delete("1.0", "end")
        self.chat_box.configure(state="disabled")




    def _copy_chat_all(self):
        try:
            self.chat_box.configure(state="normal")
            text = self.chat_box.get("1.0", "end-1c")
            self.chat_box.configure(state="disabled")
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status("متن چت در کلیپ‌بورد کپی شد")
        except Exception as e:
            self.set_status(f"کپی ناموفق: {e}")


    def _append_token(self, token: str):
        if not hasattr(self, "_token_buf") or self._token_buf is None:
            self._token_buf = []
        self._token_buf.append(token)
        if getattr(self, "_token_flush_id", None) is None:
            self._token_flush_id = self.after(55, self._flush_tokens)


    def _flush_tokens(self):
        self._token_flush_id = None
        buf = getattr(self, "_token_buf", None) or []
        self._token_buf = []
        if not buf:
            return
        chunk = "".join(buf)
        try:
            self.chat_box.configure(state="normal")
            if not self._asst_started:
                self.chat_box.insert("end", "\n╭─  دستیار\n│  ")
                self._asst_started = True
            self.chat_box.insert("end", chunk)
            # scroll at most ~12 times/sec effective via batch already
            self.chat_box.see("end")
            self.chat_box.configure(state="disabled")
        except Exception:
            pass


    def _build_messages(self):
        sys_content = (self.system_prompt or "You are a helpful assistant.") + identity_system_suffix()
        # Auto tools: always advertise tools when a model is loaded (agent auto)
        if self.engine.llm or self.agent_mode or self.osint_mode:
            sys_content += "\n\n" + tools_schema_for_prompt(include_osint=True)
            try:
                sys_content += "\n" + persian_tool_examples()
            except Exception:
                pass
            sys_content += (
                "\nکاربر به فارسی دستور می‌دهد. اگر کاری واقعی لازم است فقط JSON ابزار بده،"
                " بدون توضیح اضافه قبل از فراخوانی ابزار."
                "\nاگر خواست برنامه بسازد: کد کامل را در arguments.code به make_code_file بده"
                " (language مثل python/javascript). فایل در workspace/exports ذخیره می‌شود."
                "\nبرای ورد: make_document fmt=docx — برای PDF: fmt=pdf."
            )
        if self.osint_mode:
            sys_content += "\nOSINT mode: use public-source tools only; never invent private data."
        out = [{"role": "system", "content": sys_content}]
        msgs = self.messages[-28:]
        if len(self.messages) > 36:
            try:
                from session_memory import extractive_summary
                summ = extractive_summary(self.messages[:-20], max_chars=800)
                if summ:
                    out.append({"role": "system", "content": "[خلاصه قدیمی]\n" + summ})
            except Exception:
                pass
        out.extend(msgs)
        return out


    def _gather_augment_context(self, query: str, *, use_web: bool = True, use_rag: bool = True) -> str:
        """Collect books (RAG) + web snippets for the model to read before answering."""
        parts = []
        q = (query or "").strip()
        if not q:
            return ""
        # RAG / books
        if use_rag:
            try:
                from rag_local import rag_search, build_index, INDEX_PATH
                if not INDEX_PATH.exists():
                    try:
                        build_index()
                    except Exception:
                        pass
                res = rag_search(q, top_k=5)
                hits = []
                if isinstance(res, dict):
                    hits = res.get("hits") or res.get("results") or []
                if hits:
                    parts.append("## منابع محلی (کتاب‌ها / RAG)")
                    for i, hit in enumerate(hits[:5], 1):
                        if isinstance(hit, dict):
                            title = hit.get("source") or hit.get("path") or hit.get("title") or "doc"
                            text = hit.get("text") or hit.get("snippet") or hit.get("content") or ""
                            parts.append(f"{i}. [{title}]\n{str(text)[:600]}")
                        else:
                            parts.append(f"{i}. {str(hit)[:600]}")
            except Exception as e:
                parts.append(f"## RAG\n(در دسترس نیست: {e})")
        # Web
        if use_web:
            try:
                res = execute_tool("web_search", {"query": q, "max_results": 6})
                if not res.get("ok"):
                    res = execute_tool("osint_search", {"query": q, "max_results": 6})
                if not res.get("ok"):
                    res = execute_tool("osint_duckduckgo", {"query": q, "max_results": 6})
                if res.get("ok"):
                    data = res.get("results") or res.get("items") or res.get("data") or res
                    parts.append("## نتایج وب")
                    if isinstance(data, list):
                        for i, item in enumerate(data[:5], 1):
                            if isinstance(item, dict):
                                title = item.get("title") or item.get("name") or ""
                                url = item.get("url") or item.get("href") or ""
                                snip = item.get("snippet") or item.get("body") or item.get("text") or ""
                                parts.append(f"{i}. {title}\n{url}\n{str(snip)[:400]}")
                            else:
                                parts.append(f"{i}. {str(item)[:400]}")
                    elif isinstance(data, dict) and data.get("results"):
                        for i, item in enumerate(data["results"][:5], 1):
                            parts.append(f"{i}. {item}")
                    else:
                        parts.append(str(data)[:1500])
                else:
                    parts.append("## نتایج وب\n(جستجو ناموفق یا بدون اینترنت)")
            except Exception as e:
                parts.append(f"## نتایج وب\nخطا: {e}")
        if not parts:
            return ""
        header = (
            "شما باید فقط بر اساس منابع زیر و دانش خود پاسخ نهایی بدهید. "
            "منابع را جمع‌بندی کنید؛ اگر منبعی نیست صریح بگویید.\n"
        )
        return header + "\n".join(parts)


    def _on_stop(self):
        self.busy = False



    def _get_input_text(self) -> str:
        try:
            return (self.input.get("1.0", "end") or "").strip()
        except Exception:
            try:
                return (self.input.get() or "").strip()
            except Exception:
                return ""


    def _clear_input(self):
        try:
            self.input.delete("1.0", "end")
        except Exception:
            try:
                self.input.delete(0, "end")
            except Exception:
                pass


    def _toggle_agent(self):
        self.agent_mode = bool(self.agent_sw.get())
        self._refresh_topbar()
        self._log_chat("system", "Agent روشن" if self.agent_mode else "Agent خاموش")


    def _toggle_osint(self):
        self.osint_mode = bool(self.osint_sw.get())
        self._refresh_topbar()
        self._log_chat("system", "OSINT روشن" if self.osint_mode else "OSINT خاموش")




    def _rate_last(self, rating: int):
        try:
            user = asst = ""
            for m in reversed(getattr(self, "messages", []) or []):
                if not asst and m.get("role") == "assistant":
                    asst = str(m.get("content") or "")
                elif not user and m.get("role") == "user":
                    user = str(m.get("content") or "")
                if user and asst:
                    break
            from feedback_loop import submit_feedback
            r = submit_feedback(user, asst, int(rating))
            messagebox.showinfo("بازخورد", f"ثبت شد. ارتقا به دیتاست={r.get('promoted_to_dataset')}")
        except Exception as e:
            messagebox.showerror("بازخورد", str(e))

    def _cloud_reply(self):
        user = ""
        for m in reversed(getattr(self, "messages", []) or []):
            if m.get("role") == "user":
                user = str(m.get("content") or "")
                break
        if not user:
            messagebox.showinfo("ابری", "پیام کاربر یافت نشد")
            return
        def work():
            try:
                from cloud_llm import chat_cloud
                msgs = [{"role": m.get("role"), "content": str(m.get("content") or "")} for m in (self.messages or [])[-8:]]
                if not msgs:
                    msgs = [{"role": "user", "content": user}]
                r = chat_cloud(msgs)
                text = r.get("text") if r.get("ok") else str(r)
                def done():
                    self.messages.append({"role": "assistant", "content": text})
                    self._log_chat("assistant", text)
                    try:
                        from continuous_learn import learn_from_chat
                        learn_from_chat(user, text)
                    except Exception:
                        pass
                self.after(0, done)
            except Exception as e:
                self.after(0, lambda: messagebox.showerror("ابری", str(e)))
        __import__("threading").Thread(target=work, daemon=True).start()
