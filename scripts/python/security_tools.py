"""
security_tools.py — UI امنیت / toolbox / redteam (جدا از Hub)
Team:  · 
"""
from __future__ import annotations

import json
import threading
import webbrowser
from pathlib import Path
from typing import Any

try:
    import customtkinter as ctk
    _HAS_CTK = True
except Exception:
    ctk = None  # type: ignore
    _HAS_CTK = False

try:
    from tkinter import messagebox
except Exception:
    messagebox = None  # type: ignore

from agent_tools import execute_tool

# Filled by app_hub.bind via bind_ui()
UI: dict = {}
ui_font = None



class ApprovalDialog(ctk.CTkToplevel if _HAS_CTK else object):
    def __init__(self, master, tool_name: str, arguments: dict, require_yes: bool = True):
        super().__init__(master)
        self.result = False
        self.title("تأیید ابزار")
        self.geometry("480x320")
        self.transient(master)
        self.grab_set()
        ctk.CTkLabel(self, text=f"اجرای ابزار: {tool_name}", font=ui_font(16, "bold")).pack(pady=10)
        box = ctk.CTkTextbox(self, height=160)
        box.pack(fill="both", expand=True, padx=12, pady=6)
        box.insert("1.0", json.dumps(arguments, ensure_ascii=False, indent=2))
        box.configure(state="disabled")
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=10)
        ctk.CTkButton(row, text="رد", fg_color="#555", command=self._no).pack(side="left", padx=8)
        ctk.CTkButton(row, text="تأیید", fg_color=UI["accent"], command=self._ok).pack(side="left", padx=8)

    def _ok(self):
        self.result = True
        self.destroy()

    def _no(self):
        self.result = False
        self.destroy()





class SecurityToolsMixin:
    """Toolbox + security suite + redteam status pages for AppHub."""

    def _build_toolbox_page(self):
        """GUI: list scanners/lab tools and one-click install/add."""
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["toolbox"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(2, weight=1)

        head = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=14)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(head, text="نصب و افزودن ابزار", font=ui_font(18, "bold")).pack(side="left", padx=16, pady=12)
        ctk.CTkLabel(head, text="اگر ابزاری نیست، «افزودن» را بزنید", text_color=UI["muted"], font=ui_font(12)).pack(side="left", padx=8)
        ctk.CTkButton(head, text="تازه‌سازی", width=90, height=32, command=self._toolbox_refresh).pack(side="right", padx=8, pady=10)
        ctk.CTkButton(head, text="بررسی پیش‌نیاز", width=110, height=32, fg_color=UI["panel"], command=self._toolbox_check_prereqs).pack(side="right", padx=4, pady=10)
        ctk.CTkButton(head, text="نصب همهٔ خودکار", width=120, height=32, fg_color=UI["accent"], text_color="#0a0a0a", hover_color="#d4ff6a",
                      command=self._auto_install_scanners).pack(side="right", padx=4, pady=10)

        filt = ctk.CTkFrame(fr, fg_color="transparent")
        filt.grid(row=1, column=0, sticky="ew", pady=4)
        self.toolbox_filter = ctk.CTkEntry(filt, height=34, placeholder_text="جستجوی نام ابزار…", font=ui_font(13))
        self.toolbox_filter.pack(side="left", fill="x", expand=True, padx=4)
        self.toolbox_filter.bind("<KeyRelease>", lambda e: self._toolbox_refresh())

        self.toolbox_list = ctk.CTkScrollableFrame(fr, fg_color="transparent")
        self.toolbox_list.grid(row=2, column=0, sticky="nsew")
        self.toolbox_status = ctk.CTkLabel(fr, text="", text_color=UI["muted"], font=ui_font(12))
        self.toolbox_status.grid(row=3, column=0, sticky="w", pady=6)
        self.after(400, self._toolbox_refresh)


    def _toolbox_catalog(self) -> list[dict]:
        # Zero-day / fuzzing tools (external binaries)
        zday = [
            ("winafl", "WinAFL", "فازینگ ویندوز"),
            ("deepzero", "DeepZero", "تحلیل درایور"),
            ("snafuzz", "SNAFUzz", "فازینگ کرنل از DMP"),
            ("exploitable", "!exploitable", "Triage کرش"),
            ("aflpp", "AFL++", "فازینگ Native"),
            ("frida", "Frida", "Hook داینامیک"),
            ("mobsf", "MobSF", "تحلیل APK"),
            ("ghidra", "Ghidra", "RE headless"),
            ("radare2", "Radare2", "تحلیل باینری"),
            ("syzkaller", "Syzkaller", "فازینگ کرنل"),
            ("libfuzzer", "libFuzzer", "Fuzz با clang"),
        ]

        """Merge bootstrap scan + known lab tools into one list for UI."""
        rows = []
        try:
            scan = execute_tool("tools_scan", {}) or {}
            tools = scan.get("tools") or {}
            for tid, info in tools.items():
                rows.append({
                    "id": tid,
                    "title": info.get("title") or tid,
                    "available": bool(info.get("available")),
                    "path": info.get("path"),
                    "auto": bool(info.get("auto")),
                    "download": info.get("download") or info.get("manual"),
                    "manual": info.get("manual"),
                    "group": "scanner",
                })
        except Exception as e:
            rows.append({"id": "_err", "title": f"scan error: {e}", "available": False, "auto": False})
        # lab extras
        lab = [
            ("beef", "BeEF", "https://github.com/beefproject/beef"),
            ("mimikatz", "Mimikatz", "https://github.com/gentilkiwi/mimikatz"),
            ("netexec", "NetExec (nxc)", "https://github.com/Pennyw0rth/NetExec"),
            ("searchsploit", "SearchSploit", "https://gitlab.com/exploit-database/exploitdb"),
            ("empire", "Empire", "https://github.com/BC-SECURITY/Empire"),
            ("droidhunter", "DroidHunter", None),
            ("burp", "Burp Suite", "https://portswigger.net/burp/communitydownload"),
            ("ghidra", "Ghidra", "https://github.com/NationalSecurityAgency/Ghidra/releases"),
        ]
        have_ids = {r["id"] for r in rows}
        try:
            rt = execute_tool("redteam_lab_status", {}) or {}
            rt_tools = rt.get("tools") or {}
        except Exception:
            rt_tools = {}
        for tid, title, url in lab:
            if tid in have_ids:
                continue
            info = rt_tools.get(tid) if isinstance(rt_tools.get(tid), dict) else {}
            avail = bool(info.get("available")) if info else False
            rows.append({
                "id": tid,
                "title": title,
                "available": avail,
                "path": info.get("path") if isinstance(info, dict) else None,
                "auto": tid in ("netexec", "sqlmap"),
                "download": url,
                "group": "lab",
            })
        return rows


    def _toolbox_check_prereqs(self):
        self.set_status("بررسی پیش‌نیازها…")
        def work():
            try:
                res = execute_tool("check_prereqs", {})
            except Exception as e:
                res = {"ok": False, "error": str(e)}
            def done():
                messagebox.showinfo("پیش‌نیازها", json.dumps(res, ensure_ascii=False, indent=2)[:4000])
                self._toolbox_refresh()
                self.set_status("بررسی پیش‌نیاز تمام شد")
            self.after(0, done)
        threading.Thread(target=work, daemon=True).start()


    def _toolbox_refresh(self):
        if not hasattr(self, "toolbox_list"):
            return
        for w in self.toolbox_list.winfo_children():
            w.destroy()
        q = ""
        try:
            q = (self.toolbox_filter.get() or "").strip().lower()
        except Exception:
            pass
        rows = self._toolbox_catalog()
        if q:
            rows = [r for r in rows if q in (r.get("title") or "").lower() or q in (r.get("id") or "").lower()]
        ok_n = sum(1 for r in rows if r.get("available"))
        try:
            self.toolbox_status.configure(text=f"نصب‌شده: {ok_n} / {len(rows)}")
        except Exception:
            pass
        for r in rows:
            card = ctk.CTkFrame(self.toolbox_list, fg_color=UI["card"], corner_radius=12, border_width=1, border_color=UI["border"])
            card.pack(fill="x", padx=4, pady=5)
            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", fill="x", expand=True, padx=12, pady=10)
            status = "✓ موجود" if r.get("available") else "✗ نیست"
            color = UI["accent"] if r.get("available") else "#f87171"
            ctk.CTkLabel(left, text=f"{r.get('title')}  ({r.get('id')})", font=ui_font(14, "bold"), anchor="w").pack(anchor="w")
            path = r.get("path") or r.get("download") or r.get("manual") or ""
            ctk.CTkLabel(left, text=f"{status}  ·  {str(path)[:90]}", text_color=color, font=ui_font(12), anchor="w").pack(anchor="w")
            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.pack(side="right", padx=10, pady=8)
            if r.get("available"):
                ctk.CTkButton(btns, text="باز کردن پوشه", width=100, height=30, fg_color=UI["panel"],
                              command=lambda p=r.get("path"): self._toolbox_open_path(p)).pack(side="left", padx=3)
            else:
                ctk.CTkButton(
                    btns, text="افزودن / نصب", width=110, height=30,
                    fg_color=UI["accent"], text_color="#0a0a0a",
                    command=lambda item=r: self._toolbox_install_one(item),
                ).pack(side="left", padx=3)
                if r.get("download"):
                    ctk.CTkButton(btns, text="لینک", width=60, height=30, fg_color=UI["panel"],
                                  command=lambda u=r.get("download"): self._toolbox_open_url(u)).pack(side="left", padx=3)


    def _toolbox_open_path(self, path: str | None):
        import os, subprocess
        if not path:
            return
        p = Path(path)
        d = p if p.is_dir() else p.parent
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(d))
            else:
                subprocess.Popen(["xdg-open", str(d)])
        except Exception as e:
            messagebox.showerror("پوشه", str(e))


    def _toolbox_open_url(self, url: str | None):
        import webbrowser
        if not url:
            return
        # if url is not http, ignore
        if not str(url).startswith("http"):
            messagebox.showinfo("راهنما", str(url)[:800])
            return
        try:
            webbrowser.open(str(url))
        except Exception as e:
            messagebox.showerror("لینک", str(e))


    def _toolbox_install_one(self, item: dict):
        tid = item.get("id") or ""
        title = item.get("title") or tid
        if item.get("auto") or tid in ("ffuf", "nuclei", "amass", "sqlmap", "nikto", "frida", "netexec"):
            if not messagebox.askyesno("نصب", f"«{title}» به‌صورت خودکار دانلود/نصب شود؟"):
                return
            self.set_status(f"نصب {title}…")
            def work():
                try:
                    # single tool via bootstrap install_one if exposed
                    try:
                        res = execute_tool("tools_install_one", {"tool_id": tid, "confirm": True})
                        if not res.get("ok"):
                            # fallback: install all auto
                            res = execute_tool("tools_auto_install", {"confirm": True})
                    except Exception as e:
                        res = {"ok": False, "error": str(e)}
                except Exception as e:
                    res = {"ok": False, "error": str(e)}
                def done():
                    messagebox.showinfo("نصب", json.dumps(res, ensure_ascii=False, indent=2)[:2500])
                    self._toolbox_refresh()
                    self.set_status(f"نصب {title} تمام شد")
                self.after(0, done)
            threading.Thread(target=work, daemon=True).start()
            return
        # manual: open download + tools folder
        msg = (
            f"«{title}» نصب خودکار کامل ندارد.\\n\\n"
            f"۱) لینک دانلود باز می‌شود\\n"
            f"۲) فایل را در پوشه tools\\\\{tid}\\\\ بگذارید\\n"
            f"۳) تازه‌سازی را بزنید"
        )
        if messagebox.askyesno("افزودن دستی", msg):
            self._toolbox_open_url(item.get("download"))
            try:
                d = ROOT / "tools" / tid
                d.mkdir(parents=True, exist_ok=True)
                self._toolbox_open_path(str(d))
            except Exception:
                pass
            self.set_status(f"پوشه tools\\{tid} آماده است")



    def _show_security_status(self):
        try:
            res = execute_tool("security_suite_status", {})
            try:
                res2 = execute_tool("pentest_list_tools", {})
                res["pentest"] = res2
            except Exception:
                pass
            messagebox.showinfo("وضعیت ابزارهای امنیتی", json.dumps(res, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("امنیت", str(e))



    def _show_redteam_status(self):
        try:
            res = execute_tool("redteam_lab_status", {})
            messagebox.showinfo("آزمایشگاه", json.dumps(res, ensure_ascii=False, indent=2)[:3500])
        except Exception as e:
            messagebox.showerror("آزمایشگاه", str(e))



def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn

def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


    def _show_zero_day_status(self):
        try:
            from zero_day_tools import zero_day_status
            res = zero_day_status()
            lines = []
            for it in res.get("tools") or []:
                st = "OK" if it.get("present") else ("?" if it.get("present") is None else "—")
                lines.append(f"{st}  {it.get('name')}  ({it.get('platform')})  {it.get('path') or ''}")
            messagebox.showinfo("Zero-day / Fuzz tools", "\n".join(lines)[:3500])
        except Exception as e:
            messagebox.showerror("Zero-day", str(e))
