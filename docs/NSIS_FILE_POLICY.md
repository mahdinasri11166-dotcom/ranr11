# سیاست File در NSIS

## حیاتی (بدون `/nonfatal`) — نبودن = شکست نصب
- `CHAT.bat` / `RUN_GUI.bat` / `FirstRun.bat` / `SETUP.bat`
- `scripts\*.*` (کد و detect)
- `payload\python-offline-amd64\*.*` → `$INSTDIR\python\`
- `payload\python-offline-win7-amd64\*.*` → `$INSTDIR\python38\`
- `version.json` / `LICENSE` / `README.md`

## اختیاری (با `/nonfatal`)
- `bin\` (llama-server)
- `INSTALL.bat` / `نصب.txt` / `PUBLISH_GITHUB.md`
- `profiles\argos_packages`
- `books` / `memory` / `dataset` README
- `workspace\user_tools` / `plugins` نمونه

این تعادل نصب را سبک و در عین حال برای هسته کامل نگه می‌دارد.
