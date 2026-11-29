# آفلاین GitHub + تکمیل بعد از نصب

## هدف
1. Actions تا حد ممکن Python 3.11 + 3.8 + چرخ‌ها را داخل Setup بگذارد.
2. اگر چیزی جا ماند، `scripts\post_install_bootstrap.bat` بعد از نصب (با اینترنت) تکمیل کند.

## ویندوز
| OS | Python |
|----|--------|
| 7 / 8.0 | python38 |
| 8.1 / 10 / 11 | python |

## ترتیب
FirstRun → detect → bootstrap در صورت نیاز → RUN_GUI
