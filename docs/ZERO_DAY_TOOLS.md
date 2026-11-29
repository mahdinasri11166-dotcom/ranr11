# ابزارهای فازینگ و تحقیق آسیب‌پذیری

این ماژول فقط **راه‌انداز (wrapper)** است. خود موتورها باید جدا نصب شوند.

## ویندوز
| ابزار | باینری | یادداشت |
|-------|--------|---------|
| WinAFL | afl-fuzz.exe | نیاز DynamoRIO/PT |
| DeepZero | deepzero.py | مسیر .sys |
| SNAFUzz | snafuzz | فایل .DMP |
| !exploitable | cdb.exe | Windows Debugging Tools |

## اندروید / Native
| ابزار | باینری |
|-------|--------|
| AFL++ / QEMU | afl-fuzz (-Q) |
| libFuzzer | clang++ |
| Frida | frida |
| MobSF | API روی localhost:8000 |
| Syzkaller | syz-manager |
| Ghidra | analyzeHeadless |
| Radare2 | r2 |

## امنیت
همه اجراها از **Approval Gate** عبور می‌کنند (پروفایل Safe).
فقط روی سیستم‌ها و اهدافی که مجوز دارید استفاده کنید.
