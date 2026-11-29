# مسیرهای جایگزین بیلد / نصب

| ریسک | در GitHub | اگر CI هم نتوانست |
|------|-----------|-------------------|
| چرخ llama-cpp | abetlen → PyPI → نسخه پین | `post_install_bootstrap.bat` روی PC کاربر |
| tkinter روی 3.8 | choco / installer رسمی | continue-on-error؛ Win10+ با 3.11 کار می‌کند |
| نبود python38 | هشدار؛ NSI `/nonfatal` | Win7: bootstrap یا نصب مجدد از بیلد کامل |
| llama-server | اختیاری | موتور اصلی llama-cpp |
| آیکون | placeholder در CI | `/nonfatal` در NSIS |

 EXE با **Python 3.11** حتی اگر 3.8 کامل نباشد ساخته می‌شود.
