# خروجی EXE از GitHub Actions

## چه چیزی داخل Setup ساخته می‌شود (تا حد ممکن آفلاین)

| جزء | وضعیت |
|-----|--------|
| Python 3.11 embed + pip (customtkinter, llama-cpp-python, …) | **اجباری** |
| Python 3.8 embed (Win7/8.0) | **اجباری** در بیلد سالم |
| tkinter / tcl | کپی از Python کامل در CI |
| scripts + Hub | از مخزن |
| llama-server | تلاش می‌شود؛ اختیاری |
| Argos packs محدود | در صورت موفقیت شبکه |

## اجرا

1. Push همین مخزن 
2. Actions → **Build NSIS Setup EXE (Full Offline Win7-11)** → Run workflow 
3. Artifact: **Elf-Ranr-NSIS-Setup** → فایل `Elf-Ranr-Setup-*.exe` 
4. نصب روی Win7/8/10/11 

اگر بعد از نصب پکیجی کم بود: `scripts\post_install_bootstrap.bat` (با اینترنت).

## توسعه نو
 · 
