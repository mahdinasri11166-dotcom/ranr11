# SemVer و CI — Elf Ranr

## نسخه
فرمت: `MAJOR.MINOR.PATCH` در `version.json`  
ابزار: `scripts/python/semver_util.py` (`read_version`, `bump`)

## پایپ‌لاین‌ها
| Workflow | نقش |
|----------|-----|
| **test.yml** | هر push/PR — selftest + syntax + semver + فایل‌های اجباری |
| **build-nsis.yml** | Setup EXE آفلاین کامل |

## اجباری در نصب
- درخت Python 3.11 آفلاین با customtkinter (بدون آن بیلد fail می‌شود)
- scripts، CHAT.bat، RUN_GUI.bat
- Win7 (3.8) در بیلد کامل تلاش می‌شود؛ روی Win10/11 مسیر 3.11 کافی است

توسعه نو — newdevelopmentir@gmail.com
