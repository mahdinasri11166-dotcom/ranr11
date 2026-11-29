@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Elf Ranr — First Run
if not exist "models" mkdir models 2>nul
if not exist "books" mkdir books 2>nul
if not exist "sessions" mkdir sessions 2>nul
if not exist "workspace" mkdir workspace 2>nul
if not exist "memory" mkdir memory 2>nul
if not exist "logs" mkdir logs 2>nul
if not exist "profiles" mkdir profiles 2>nul

call "%~dp0scripts\detect_windows.bat" 2>nul
call "%~dp0scripts\install_detect_windows.bat" 2>nul

echo OS: %GGUF_OS_CLASS%
echo.

REM One-time / repair bootstrap if core imports fail
set "NEED_BOOT=0"
set "PY="
if /I "%GGUF_OS_CLASS%"=="legacy" (
 if exist "%~dp0python38\python.exe" set "PY=%~dp0python38\python.exe"
) else (
 if exist "%~dp0python\python.exe" set "PY=%~dp0python\python.exe"
)
if not defined PY if exist "%~dp0python\python.exe" set "PY=%~dp0python\python.exe"
if not defined PY if exist "%~dp0python38\python.exe" set "PY=%~dp0python38\python.exe"

if not defined PY (
 echo [!] Python توکار نیست — SETUP.bat را اجرا کنید (اینترنت لازم است).
 call "%~dp0SETUP.bat"
) else (
 "%PY%" -c "import customtkinter, llama_cpp" 2>nul
 if errorlevel 1 (
 echo [!] وابستگی ناقص — تلاش برای تکمیل خودکار...
 call "%~dp0scripts\post_install_bootstrap.bat"
 )
)

echo Launching GUI...
call "%~dp0RUN_GUI.bat"
