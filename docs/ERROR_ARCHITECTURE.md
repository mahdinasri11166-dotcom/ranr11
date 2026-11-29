# معماری مدیریت خطا — Elf Ranr

## لایه‌ها
1. **UI / Agent boundary** — `execute_tool` و callbackهای چت استثنا را می‌گیرند و به کاربر پیام می‌دهند.
2. **Domain (engine)** — خطای DLL/Win7 به پیام فارسی قابل اقدام نگاشت می‌شود.
3. **Audit & log** — `audit_log` + `logs/app.log`.
4. **Recovery** — bootstrap، fix_llama_win7، پاک‌سازی کش، تکرار درخواست ابری.

## قرارداد پاسخ ابزار
`{ "ok": true|false, "error": "...", "code": "Optional", ... }`

## نقاط حساس
- بارگذاری GGUF روی Win7 (SetThreadInformation)
- نبود کلید API ابری
- دیتاست خالی قبل از LoRA
- timeout فازینگ/ابزار خارجی
