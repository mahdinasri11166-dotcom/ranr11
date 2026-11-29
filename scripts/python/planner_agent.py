# -*- coding: utf-8 -*-
"""Planner agent: build a human-approved roadmap from a goal."""
from __future__ import annotations
from typing import Any

TEMPLATES = {
    "web": [
        "شناسایی دامنه و DNS / OSINT سریع",
        "جستجوی وب و تکنولوژی‌های هدف",
        "اسکن پورت محدود (در صورت مجوز)",
        "بررسی سطح وب (هدرها، مسیرهای عمومی)",
        "جمع‌بندی یافته‌ها در گزارش",
    ],
    "host": [
        "شناسایی هدف و محدوده مجاز",
        "اسکن پورت/سرویس",
        "بررسی سرویس‌های حساس",
        "ثبت در حافظه بلندمدت",
        "گزارش نهایی",
    ],
    "android": [
        "دریافت APK / هش",
        "تحلیل استاتیک (MobSF در صورت موجود)",
        "بازبینی native با Ghidra/radare2",
        "در صورت نیاز Frida (با تأیید)",
        "گزارش",
    ],
}

def plan(goal: str, kind: str | None = None) -> dict[str, Any]:
    goal = (goal or "").strip()
    g = goal.lower()
    if not kind:
        if any(x in g for x in ("apk", "android", "موبایل")):
            kind = "android"
        elif any(x in g for x in ("host", "ip", "server", "پورت")):
            kind = "host"
        else:
            kind = "web"
    steps = list(TEMPLATES.get(kind) or TEMPLATES["web"])
    roadmap = [{"step": i + 1, "title": s, "status": "pending"} for i, s in enumerate(steps)]
    return {
        "ok": True,
        "goal": goal,
        "kind": kind,
        "roadmap": roadmap,
        "note": "قبل از اجرا نقشه را تأیید کنید. ابزارهای حساس نیاز به Approval دارند.",
    }
