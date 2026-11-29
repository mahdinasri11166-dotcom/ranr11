"""
agent_ui.py — صفحه Agent و elevated
Team: توسعه نو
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

from agent_tools import execute_tool

UI: dict = {"card": "#151c2c", "panel": "#0b1220", "accent": "#a3e635", "muted": "#9ca3af", "border": "#1f2937", "danger": "#ef4444", "nav_active": "#1a2332", "nav_hover": "#1e293b"}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


class AgentUIMixin:
    def _build_agent_page(self):

        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["agent"] = fr
        ctk.CTkLabel(fr, text="ایجنت و ابزارها", font=ui_font(18, "bold")).pack(anchor="w", pady=8)
        ctk.CTkLabel(
            fr,
            text="Agent را از صفحه چت روشن کنید. ابزارها با Approval Gate اجرا می‌شوند.\n"
            "لایه‌ها: کدنویسی، وب (allowlist)، حافظه/todo، سیستم (elevated).",
            justify="right",
            anchor="w",
        ).pack(anchor="w", pady=6)
        self.elev_var = ctk.BooleanVar(value=bool((load_approval_policy() or {}).get("elevated_mode")))
        ctk.CTkSwitch(fr, text="حالت قدرت Agent (Power — صریح و خطرناک)", variable=self.elev_var, command=self._save_elevated).pack(
            anchor="w", pady=10
        )
        ctk.CTkButton(fr, text="لیست ابزارها در چت", command=lambda: (self.show_page("chat"), self._log_chat("system", tools_schema_for_prompt()[:3000]))).pack(
            anchor="w", pady=6
        )
        ctk.CTkButton(fr, text="ساخت اسکلت پروژه نمونه", command=self._scaffold_demo).pack(anchor="w", pady=6)


    def _save_elevated(self):
        path = ROOT / "profiles" / "approval_policy.json"
        try:
            import json
            pol = load_approval_policy() or {}
            on = bool(self.elev_var.get())
            if on:
                # Power mode — explicit user choice
                power = ROOT / "profiles" / "approval_policy_power.json"
                if power.exists():
                    pol = json.loads(power.read_text(encoding="utf-8"))
                else:
                    pol["elevated_mode"] = True
                    pol["unrestricted_tools"] = True
                    pol["default"] = "ALLOW"
                    pol["profile"] = "power"
            else:
                # Safe defaults
                pol["elevated_mode"] = False
                pol["unrestricted_tools"] = False
                pol["default"] = "REQUIRE_APPROVAL"
                pol["profile"] = "safe"
                pol["require_approval"] = [
                    "shell_exec", "write_file", "delete_file",
                    "run_nmap", "run_sqlmap", "run_nuclei", "run_nikto",
                ]
            path.write_text(json.dumps(pol, ensure_ascii=False, indent=2), encoding="utf-8")
            messagebox.showinfo(
                "تنظیمات Agent",
                "حالت قدرت (Power) فعال شد.\nهمه ابزارهای خطرناک آزادترند."
                if on else
                "حالت امن (Safe) فعال شد.\nابزارهای حساس نیاز به تأیید دارند.",
            )
        except Exception as e:
            messagebox.showerror("Agent", str(e))


    def _scaffold_demo(self):
        r = execute_tool("build_scaffold", {"name": "demo-app", "template": "python-cli"})
        messagebox.showinfo("Scaffold", json.dumps(r, ensure_ascii=False, indent=2)[:1500])

    # ---------- OSINT ----------

