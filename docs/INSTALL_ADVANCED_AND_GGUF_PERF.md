# تنظیمات پیشرفته نصب و عملکرد GGUF — Elf Ranr

## نصب پیشرفته
| تنظیم | نقش |
|--------|-----|
| تشخیص OS | `install_detect_windows` → مسیر python 3.11 یا 3.8 |
| Python توکار | بدون نیاز به نصب دستی پایتون کاربر |
| bootstrap | تکمیل/تعمیر وابستگی بعد از نصب در صورت کمبود |
| Win7 llama قفل‌شده | جلوگیری از DLL جدید (SetThreadInformation) |
| assets / لوگو | همراه Setup |
| میانبر دسکتاپ | آیکون اجرا |

فایل‌های حیاتی در NSIS بدون `/nonfatal`؛ موارد اختیاری soft-fail.

## عملکرد GGUF (زمان بارگذاری)
| پارامتر | توصیه |
|---------|--------|
| quant | Q4_K_M پیش‌فرض؛ Win7/RAM کم → Q3_K_M / Q4_K_S |
| n_ctx | 1024–2048 ضعیف؛ 4096 در سیستم قوی |
| n_threads | خودکار (هسته−۱/۲) |
| n_batch | وابسته به ctx؛ legacy کوچک‌تر |
| n_gpu_layers | خودکار از VRAM؛ legacy=0 |
| use_mmap | روشن |
| use_mlock | معمولاً خاموش روی ویندوز خانگی |
| type_k/v | auto در VRAM کم برای صرفه‌جویی |

`config.ini` بخش `[performance]` و `[server]` نقطه شروع است؛ UI مدل می‌تواند override کند.
