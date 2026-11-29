"""
osint_ui.py — صفحه و اکشن‌های OSINT
جدا از app_hub (Orchestrator)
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
    from tkinter import messagebox, filedialog
except Exception:
    messagebox = None  # type: ignore
    filedialog = None  # type: ignore

from agent_tools import execute_tool


# Bound by app_hub
UI: dict = {"card": "#151c2c", "panel": "#0b1220", "accent": "#a3e635", "muted": "#9ca3af", "border": "#1f2937", "danger": "#ef4444", "nav_active": "#1a2332", "nav_hover": "#1e293b"}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


class OsintUIMixin:
    def _build_osint_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["osint"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(4, weight=1)

        head = ctk.CTkFrame(fr, fg_color=UI["card"], corner_radius=14)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ctk.CTkLabel(head, text="مرکز OSINT", font=ui_font(18, "bold")).pack(side="left", padx=16, pady=12)
        ctk.CTkLabel(head, text="منابع عمومی · غیرفعال · تحقیق مجاز", text_color=UI["muted"], font=ui_font(12)).pack(side="left", padx=8)

        row = ctk.CTkFrame(fr, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", pady=4)
        ctk.CTkLabel(row, text="هدف:", font=ui_font(13)).pack(side="left", padx=(4, 6))
        self.osint_target = ctk.CTkEntry(row, width=420, height=36, placeholder_text="دامنه / IP / ایمیل / یوزرنیم / URL", font=ui_font(13))
        self.osint_target.pack(side="left", padx=4, fill="x", expand=True)

        btns = ctk.CTkFrame(fr, fg_color="transparent")
        btns.grid(row=2, column=0, sticky="ew", pady=6)
        for lab, tool in [
            ("تحقیق کامل", "osint_dossier"),
            ("DNS", "osint_dns_all"),
            ("WHOIS/RDAP", "osint_whois"),
            ("SSL", "osint_ssl_cert"),
            ("HTTP", "osint_http_probe"),
            ("IP Geo", "osint_ip_geo"),
            ("Username", "osint_username_full"),
            ("crt.sh", "osint_crtsh"),
            ("Email", "osint_email_full"),
            ("robots", "osint_robots"),
            ("جستجوی وب", "osint_google"),
        ]:
            ctk.CTkButton(
                btns, text=lab, height=32, width=100, corner_radius=10,
                fg_color=UI["panel"], hover_color=UI["nav_hover"],
                command=lambda t=tool: self._osint_run(t),
            ).pack(side="left", padx=3, pady=2)

        act = ctk.CTkFrame(fr, fg_color="transparent")
        act.grid(row=3, column=0, sticky="ew", pady=4)
        ctk.CTkButton(act, text="ذخیره گزارش", height=34, fg_color=UI["accent"], text_color="#0a0a0a",
                      command=self._osint_save_report).pack(side="left", padx=4)
        ctk.CTkButton(act, text="کپی نتیجه", height=34, fg_color=UI["panel"],
                      command=self._osint_copy_out).pack(side="left", padx=4)
        ctk.CTkButton(act, text="پاک‌سازی", height=34, fg_color=UI["panel"],
                      command=lambda: (self.osint_out.configure(state="normal"), self.osint_out.delete("1.0", "end"))).pack(side="left", padx=4)

        self.osint_out = ctk.CTkTextbox(fr, height=380, font=ui_font(13), fg_color=UI["panel2"], border_width=1, border_color=UI["border"])
        self.osint_out.grid(row=4, column=0, sticky="nsew", pady=8)
        try:
            self._bind_clipboard(self.osint_out)
        except Exception:
            pass



    def _osint_run(self, tool: str):
        target = (self.osint_target.get() or "").strip()
        if not target:
            messagebox.showwarning("OSINT", "هدف را وارد کنید (دامنه، IP، ایمیل، یوزرنیم یا URL)")
            return
        self.osint_out.configure(state="normal")
        self.osint_out.delete("1.0", "end")
        self.osint_out.insert("end", f"در حال اجرا: {tool} → {target}\nلطفاً صبر کنید…\n")
        self.osint_out.configure(state="disabled")
        self.set_status(f"OSINT: {tool}")

        def work():
            args = {}
            # map argument names per tool
            if tool in ("osint_dossier", "osint_full", "osint_investigate", "osint_report", "osint_quick_report"):
                args = {"target": target}
                tool_name = "osint_dossier" if tool != "osint_report" else tool
            elif tool in ("osint_dns_all", "osint_dns", "osint_domain", "osint_whois", "osint_rdap", "osint_robots", "osint_ssl_cert", "osint_http_probe", "osint_crtsh", "osint_crtsh_subdomains", "osint_domain_graph"):
                key = "domain"
                if tool in ("osint_http_probe", "osint_ssl_cert"):
                    key = "host" if tool == "osint_ssl_cert" else "url"
                if tool == "osint_ssl_cert":
                    args = {"host": target}
                elif tool == "osint_http_probe":
                    args = {"url": target}
                elif tool in ("osint_crtsh", "osint_crtsh_subdomains"):
                    tool_name = "osint_crtsh_subdomains"
                    args = {"domain": target}
                elif tool == "osint_rdap":
                    args = {"domain_or_ip": target}
                elif tool in ("osint_dns", "osint_dns_all"):
                    tool_name = "osint_dns_all"
                    args = {"domain": target}
                else:
                    args = {"domain": target}
                    tool_name = tool
                tool_name = locals().get("tool_name", tool)
            elif tool in ("osint_ip_geo", "osint_ip", "osint_reverse_dns", "osint_asn"):
                args = {"ip": target} if tool != "osint_asn" else {"ip_or_asn": target}
                if tool == "osint_ip":
                    tool_name = "osint_ip_geo"
                else:
                    tool_name = tool
            elif tool in ("osint_username_full", "osint_username", "osint_username_parallel"):
                args = {"username": target.lstrip("@")}
                tool_name = "osint_username_full" if tool == "osint_username" else tool
            elif tool in ("osint_google", "osint_web_search", "google_search", "web_search"):
                args = {"query": target, "max_results": 10}
                tool_name = "osint_google"
            elif tool in ("osint_email_full", "osint_email", "osint_email_dns"):
                args = {"email": target}
                tool_name = "osint_email_full" if tool == "osint_email" else tool
            else:
                args = {"target": target}
                tool_name = tool
            try:
                res = execute_tool(tool_name, args)
            except Exception as e:
                res = {"ok": False, "error": str(e)}
            text = json.dumps(res, ensure_ascii=False, indent=2)

            def done():
                self.osint_out.configure(state="normal")
                self.osint_out.delete("1.0", "end")
                self.osint_out.insert("end", text[:120000])
                self.osint_out.configure(state="disabled")
                self.set_status("OSINT تمام شد" if res.get("ok") else "OSINT خطا")
            self.after(0, done)

        threading.Thread(target=work, daemon=True).start()


    def _osint_copy_out(self):
        try:
            self.osint_out.configure(state="normal")
            text = self.osint_out.get("1.0", "end-1c")
            self.osint_out.configure(state="disabled")
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status("نتیجه OSINT کپی شد")
        except Exception as e:
            self.set_status(f"کپی: {e}")


    def _osint_save_report(self):
        target = (self.osint_target.get() or "target").strip()
        raw = self.osint_out.get("1.0", "end").strip()
        try:
            data = json.loads(raw) if raw.startswith("{") else {"raw": raw}
        except Exception:
            data = {"raw": raw}
        res = execute_tool(
            "generate_osint_report",
            {"name": f"ui_{int(datetime.now().timestamp())}", "target": target, "data_json": data},
        )
        messagebox.showinfo("گزارش", json.dumps(res, ensure_ascii=False, indent=2)[:1200])


    def _osint_done(self, res: dict):

        self.osint_out.delete("1.0", "end")
        self.osint_out.insert("end", json.dumps(res, ensure_ascii=False, indent=2))

    # ---------- SETTINGS ----------

