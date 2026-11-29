@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
echo [GGUF] Post-install checks...
if exist "bin\llama-server-win7.exe" (
  if not exist "bin\llama-server.exe" copy /Y "bin\llama-server-win7.exe" "bin\llama-server.exe" >nul
  echo [OK] Win7 llama-server present
) else if exist "bin\llama-server.exe" (
  echo [OK] llama-server.exe present
) else (
  echo [WARN] No llama-server.exe — model load on Win7 needs bin\llama-server.exe
  echo        Build: https://github.com/Amengh/llama.cpp-windows7
)
if exist "bin\README.txt" type "bin\README.txt"
echo.
echo Put .gguf files in models\ then open RUN_GUI.bat
