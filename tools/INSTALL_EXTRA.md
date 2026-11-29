# ابزارهای اضافه

برخی باینری‌ها در بیلد Actions در `tools\` قرار می‌گیرند (nmap، radare2 در صورت در دسترس بودن).

| ابزار | وضعیت در Setup |
|--------|----------------|
| nmap | تلاش برای دانلود خودکار در CI |
| radare2 | تلاش از GitHub Releases |
| frida | `pip install frida-tools` داخل پایتون آفلاین در CI |
| Ghidra / WinAFL / AFL++ / MobSF | خیلی حجیم — دستی در `tools\` |

بعد از کپی دستی، برنامه از `tools\` و `bin\` در PATH جستجو می‌کند.
