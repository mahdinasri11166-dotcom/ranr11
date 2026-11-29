@echo off
REM Fill gaps after install. On Win7/8.0 only OLD llama-cpp wheels (SetThreadInformation).
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."
set "ROOT=%cd%"
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs" 2>nul
if not exist "%ROOT%\profiles" mkdir "%ROOT%\profiles" 2>nul
set "LOG=%ROOT%\logs\bootstrap.log"
echo ===== bootstrap %DATE% %TIME% =====>> "%LOG%"

call "%ROOT%\scripts\detect_windows.bat" 2>nul
echo OS_CLASS=%GGUF_OS_CLASS%>> "%LOG%"

set "PY="
if /I "%GGUF_OS_CLASS%"=="legacy" (
  if exist "%ROOT%\python38\python.exe" set "PY=%ROOT%\python38\python.exe"
)
if not defined PY if exist "%ROOT%\python\python.exe" set "PY=%ROOT%\python\python.exe"
if not defined PY if exist "%ROOT%\python38\python.exe" set "PY=%ROOT%\python38\python.exe"

if not defined PY (
  echo [BOOT] No embedded Python>> "%LOG%"
  exit /b 2
)

for %%I in ("%PY%") do set "PYHOME=%%~dpI"
if exist "%PYHOME%tcl\tcl8.6" set "TCL_LIBRARY=%PYHOME%tcl\tcl8.6"
if exist "%PYHOME%tcl\tk8.6" set "TK_LIBRARY=%PYHOME%tcl\tk8.6"
set "PATH=%PYHOME%;%PYHOME%DLLs;%PYHOME%Scripts;%PATH%"

echo [BOOT] %PY%>> "%LOG%"
"%PY%" -m pip install --upgrade pip wheel setuptools >> "%LOG%" 2>&1

"%PY%" -c "import customtkinter" 2>nul
if errorlevel 1 "%PY%" -m pip install customtkinter >> "%LOG%" 2>&1

REM --- llama-cpp: legacy MUST use old wheels (no SetThreadInformation) ---
set "CMAKE_ARGS=-DLLAMA_AVX=ON -DLLAMA_AVX2=OFF -DLLAMA_AVX512=OFF -DLLAMA_FMA=OFF"
if /I "%GGUF_OS_CLASS%"=="legacy" (
  echo [BOOT] Win7/8.0: install OLD llama-cpp only>> "%LOG%"
  "%PY%" -c "import llama_cpp" 2>nul
  if errorlevel 1 (
    "%PY%" -m pip uninstall -y llama-cpp-python >> "%LOG%" 2>&1
    for %%V in (0.2.20 0.2.26 0.2.55 0.2.11) do (
      echo [BOOT] try llama-cpp-python==%%V
      echo [BOOT] try %%V>> "%LOG%"
      "%PY%" -m pip install "llama-cpp-python==%%V" --force-reinstall --prefer-binary >> "%LOG%" 2>&1
      "%PY%" -c "from llama_cpp import Llama; print('OK')" 2>nul
      if not errorlevel 1 goto :llama_ok
    )
    echo [BOOT] no Win7-compatible llama-cpp wheel>> "%LOG%"
  ) else (
    REM already imports — still may crash on load if new DLL; force reinstall old if user hit SetThreadInformation
    if exist "%ROOT%\profiles\need_win7_llama.flag" (
      "%PY%" -m pip uninstall -y llama-cpp-python >> "%LOG%" 2>&1
      "%PY%" -m pip install "llama-cpp-python==0.2.20" --force-reinstall --prefer-binary >> "%LOG%" 2>&1
    )
  )
) else (
  "%PY%" -c "import llama_cpp" 2>nul
  if errorlevel 1 (
    "%PY%" -m pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu --prefer-binary >> "%LOG%" 2>&1
    if errorlevel 1 "%PY%" -m pip install llama-cpp-python >> "%LOG%" 2>&1
  )
)
:llama_ok

for %%P in (requests pypdf Pillow numpy) do (
  "%PY%" -c "import %%P" 2>nul
  if errorlevel 1 "%PY%" -m pip install %%P >> "%LOG%" 2>&1
)

"%PY%" -c "import customtkinter" 2>nul
if errorlevel 1 exit /b 4

echo [BOOT] OK> "%ROOT%\profiles\bootstrap_ok.txt"
echo [BOOT] ready>> "%LOG%"
exit /b 0
