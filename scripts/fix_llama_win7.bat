@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0.."
title تعمیر llama-cpp برای ویندوز ۷
set "ROOT=%cd%"
set "PY="
if exist "%ROOT%\python38\python.exe" set "PY=%ROOT%\python38\python.exe"
if not defined PY if exist "%ROOT%\python\python.exe" set "PY=%ROOT%\python\python.exe"
if not defined PY (
 echo python38\python.exe پیدا نشد. اول Setup کامل نصب کنید.
 pause
 exit /b 1
)
echo Using: %PY%
echo.
echo این اسکریپت نسخهٔ قدیمی سازگار با Win7 را نصب می‌کند...
echo.
set "CMAKE_ARGS=-DLLAMA_AVX=ON -DLLAMA_AVX2=OFF -DLLAMA_AVX512=OFF -DLLAMA_FMA=OFF"
"%PY%" -m pip uninstall -y llama-cpp-python 2>nul
for %%V in (0.2.20 0.2.26 0.2.55 0.2.11) do (
 echo --- try llama-cpp-python==%%V ---
 "%PY%" -m pip install "llama-cpp-python==%%V" --force-reinstall --prefer-binary
 "%PY%" -c "from llama_cpp import Llama; print('IMPORT_OK')" 2>nul
 if not errorlevel 1 goto :ok
)
echo.
echo [FAIL] هیچ wheel سازگاری import نشد.
echo Visual C++ Redistributable 2015-2022 x64 را نصب کنید.
echo بهترین گزینه برای لود مدل سنگین: ویندوز ۱۰/۱۱
pause
exit /b 1
:ok
echo.
echo [OK] موفق. برنامه را کامل ببندید و دوباره RUN_GUI.bat را باز کنید.
echo سپس مدل را با ctx=1024 یا 2048 و GPU layers=0 لود کنید.
if not exist "%ROOT%\profiles" mkdir "%ROOT%\profiles"
del "%ROOT%\profiles\need_win7_llama.flag" 2>nul
pause
exit /b 0
