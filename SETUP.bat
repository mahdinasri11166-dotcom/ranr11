@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Elf Ranr Setup / Repair ===
if exist "scripts\install_detect_windows.bat" call "scripts\install_detect_windows.bat"
if exist "scripts\post_install_bootstrap.bat" call "scripts\post_install_bootstrap.bat"
if exist "scripts\fix_llama_win7.bat" (
  findstr /I /C:"legacy" "profiles\os_class.txt" >nul 2>&1
  if not errorlevel 1 call "scripts\fix_llama_win7.bat"
)
echo.
echo Done. Start with CHAT.bat or desktop shortcut.
pause
