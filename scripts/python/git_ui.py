"""
git_ui.py — صفحه Git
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


class GitUIMixin:
    def _build_git_page(self):
        fr = ctk.CTkFrame(self.main, fg_color="transparent")
        self.pages["git"] = fr
        fr.grid_columnconfigure(0, weight=1)
        fr.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(fr, text="Git پیشرفته و فایل‌های بزرگ", font=ui_font(18, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        # row actions
        r1 = ctk.CTkFrame(fr, fg_color="transparent")
        r1.grid(row=1, column=0, sticky="ew", pady=4)
        for label, cmd in [
            ("Status", lambda: self._git_tool("git_status")),
            ("Diff", lambda: self._git_tool("git_diff")),
            ("Log", lambda: self._git_tool("git_log")),
            ("Branches", lambda: self._git_tool("git_branch_list")),
            ("Remotes", lambda: self._git_tool("git_remote_list")),
            ("Init", lambda: self._git_tool("git_init")),
        ]:
            ctk.CTkButton(r1, text=label, width=90, command=cmd).pack(side="left", padx=3)
        r2 = ctk.CTkFrame(fr, fg_color="transparent")
        r2.grid(row=2, column=0, sticky="ew", pady=4)
        self.git_branch = ctk.CTkEntry(r2, placeholder_text="نام branch", width=160)
        self.git_branch.pack(side="left", padx=3)
        ctk.CTkButton(r2, text="Checkout", width=90, command=self._git_checkout).pack(side="left", padx=3)
        ctk.CTkButton(r2, text="Branch جدید", width=100, command=self._git_new_branch).pack(side="left", padx=3)
        self.git_msg = ctk.CTkEntry(r2, placeholder_text="پیام commit…", width=220)
        self.git_msg.pack(side="left", padx=8)
        ctk.CTkButton(r2, text="Commit", width=90, fg_color=UI["accent"], command=self._git_commit).pack(side="left", padx=3)
        r3 = ctk.CTkFrame(fr, fg_color="transparent")
        r3.grid(row=3, column=0, sticky="ew", pady=4)
        ctk.CTkButton(r3, text="ساخت/به‌روز .gitignore", command=lambda: self._git_tool("git_ensure_gitignore")).pack(side="left", padx=3)
        ctk.CTkButton(r3, text="اسکن فایل‌های بزرگ", fg_color="#6c5ce7", command=self._scan_large).pack(side="left", padx=3)
        ctk.CTkButton(r3, text="Git LFS وضعیت", command=lambda: self._git_tool("git_lfs_hint")).pack(side="left", padx=3)
        ctk.CTkButton(r3, text='LFS track *.gguf', command=lambda: self._git_tool("git_lfs_track", {"pattern": "*.gguf"})).pack(side="left", padx=3)
        ctk.CTkButton(r3, text="Stash", command=lambda: self._git_tool("git_stash", {"message": "hub"})).pack(side="left", padx=3)
        self.git_out = ctk.CTkTextbox(fr)
        self.git_out.grid(row=4, column=0, sticky="nsew", pady=8)


    def _refresh_git(self):
        self._git_tool("git_status")


    def _git_tool(self, name: str, args: dict | None = None):
        self.git_out.delete("1.0", "end")
        self.git_out.insert("end", f"→ {name}…\n")
        self.set_status(f"Git: {name}")
        args = args or {}

        def work():
            res = execute_tool(name, args)
            text = json.dumps(res, ensure_ascii=False, indent=2)
            if isinstance(res, dict):
                if res.get("stdout"):
                    text = str(res.get("stdout")) + "\n\n" + text
                if res.get("stderr"):
                    text += "\nSTDERR:\n" + str(res.get("stderr"))
                if res.get("files"):
                    lines = [f"{x.get('size_mb')} MB\t{x.get('path')}" for x in res["files"]]
                    text = "فایل‌های بزرگ:\n" + "\n".join(lines) + "\n\n" + text
            self.after(0, lambda: self._git_done(text))

        threading.Thread(target=work, daemon=True).start()


    def _git_done(self, text: str):
        self.git_out.delete("1.0", "end")
        self.git_out.insert("end", text[:50000])
        self.set_status("Git آماده")


    def _git_commit(self):
        msg = (self.git_msg.get() or "").strip()
        if not msg:
            messagebox.showwarning("Git", "پیام commit را بنویسید")
            return
        if not messagebox.askyesno("Git", f"Commit با پیام:\n{msg}"):
            return
        self._git_tool("git_commit", {"message": msg})


    def _git_checkout(self):
        name = (self.git_branch.get() or "").strip()
        if not name:
            messagebox.showwarning("Git", "نام branch را بنویسید")
            return
        self._git_tool("git_checkout", {"name": name})


    def _git_new_branch(self):
        name = (self.git_branch.get() or "").strip()
        if not name:
            messagebox.showwarning("Git", "نام branch جدید را بنویسید")
            return
        self._git_tool("git_branch_create", {"name": name, "checkout": True})


