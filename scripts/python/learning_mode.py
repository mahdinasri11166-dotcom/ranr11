# -*- coding: utf-8 -*-
"""Explain what a tool/command does (learning mode)."""
from __future__ import annotations

EXPLAIN = {
    "run_nmap": "Nmap برای کشف میزبان و پورت‌های باز است. مثلاً -sV نسخه سرویس را حدس می‌زند.",
    "run_nikto": "Nikto اسکنر آسیب‌پذیری وب است و مسیرها/هدرهای مشکوک را گزارش می‌کند.",
    "run_sqlmap": "SQLmap تزریق SQL را به‌صورت خودکار می‌آزماید — فقط روی اهداف مجاز.",
    "web_search": "جستجوی وب برای جمع‌آوری زمینه و OSINT اولیه.",
    "osint_quick": "بررسی سریع اطلاعات عمومی درباره دامنه/هدف.",
    "winafl_run": "WinAFL ورودی‌های برنامه ویندوز را برای یافتن کرش فاز می‌کند.",
    "frida_run": "Frida در زمان اجرا توابع را hook می‌کند (دینامیک).",
    "ghidra_analyze": "Ghidra باینری را به‌صورت headless تحلیل و دی‌کامپایل می‌کند.",
    "shell_exec": "اجرای فرمان سیستم — پرریسک؛ فقط با تأیید.",
}

def explain_tool(name: str) -> dict:
    tip = EXPLAIN.get(name) or f"ابزار «{name}»: جزئیات آموزشی ثبت نشده؛ مستند رسمی ابزار را ببینید."
    return {"ok": True, "tool": name, "explanation": tip}
