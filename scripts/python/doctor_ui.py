"""
doctor_ui.py — صفحه Doctor / عیب‌یابی
جدا از app_hub (Orchestrator)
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
    from tkinter import messagebox, filedialog
except Exception:
    messagebox = None  # type: ignore
    filedialog = None  # type: ignore

from agent_tools import execute_tool
try:
    from doctor import run_doctor
except Exception:
    run_doctor = None  # type: ignore


# Bound by app_hub
UI: dict = {"card": "#151c2c", "panel": "#0b1220", "accent": "#a3e635", "muted": "#9ca3af", "border": "#1f2937", "danger": "#ef4444", "nav_active": "#1a2332", "nav_hover": "#1e293b"}
ui_font = None


def bind_ui(ui_dict: dict, font_fn) -> None:
    global UI, ui_font
    UI = ui_dict
    ui_font = font_fn


class DoctorUIMixin:
    def _build_doctor_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["doctor"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(fr, text="تشخیص محیط", font=ui_font(18, "bold")).grid(row=0, column=0, sticky="w")
        self.doctor_box = ctk.CTkTextbox(fr)
        self.doctor_box.grid(row=1, column=0, sticky="nsew", pady=8)
        ctk.CTkButton(fr, text="اجرای دوباره Doctor", command=self._run_doctor_ui).grid(row=2, column=0, sticky="w")


    def _run_doctor_ui(self):
        self.doctor_box.delete("1.0", "end")
        self.doctor_box.insert("end", "در حال بررسی…\n")

        def work():
            try:
                from doctor import run_doctor, model_wizard
                res = run_doctor()
                wiz = model_wizard()
            except Exception as e:
                res = {"summary_fa": str(e), "findings": []}
                wiz = {}
            self.after(0, lambda: self._fill_doctor(res, wiz))

        threading.Thread(target=work, daemon=True).start()


    def _fill_doctor(self, res: dict, wiz: dict):
        self.doctor_box.delete("1.0", "end")
        self.doctor_box.insert("end", (res.get("summary_fa") or "") + "\n\n")
        for f in res.get("findings") or []:
            self.doctor_box.insert("end", f"[{f.get('level')}] {f.get('msg')}\n")
            if f.get("fix"):
                self.doctor_box.insert("end", f"   → {f['fix']}\n")
        if wiz:
            self.doctor_box.insert("end", "\n--- ویزارد مدل ---\n")
            for s in wiz.get("steps_fa") or []:
                self.doctor_box.insert("end", s + "\n")


