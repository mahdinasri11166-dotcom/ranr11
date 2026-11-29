# بهینه‌سازی NSIS — Elf Ranr

| تنظیم | اثر |
|--------|-----|
| `/SOLID lzma` | EXE کوچک‌تر |
| `DictSize 16` | تعادل زمان فشرده‌سازی و حجم |
| `SetDatablockOptimize on` | حذف بلاک تکراری |
| یک `File /r` برای scripts/docs | سریع‌تر از ده‌ها File تکی |
| یک `ExecWait` تشخیص OS | نصب کوتاه‌تر |
| حذف بخش online اختیاری | UI نصب ساده‌تر |

حجم اصلی = درخت python آفلاین؛ فشرده‌سازی solid روی همان اثر دارد.

توسعه نو — newdevelopmentir@gmail.com
