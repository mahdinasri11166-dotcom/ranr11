@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0.."
title Repair llama-cpp for Windows 7
set "PY="
if exist "%~dp0..\python38\python.exe" set "PY=%~dp0..\python38\python.exe"
if not defined PY if exist "%CD%\python38\python.exe" set "PY=%CD%\python38\python.exe"
if not defined PY (
  echo python38\python.exe not found
  pause
  exit /b 1
)
echo Using: %PY%
echo.
echo [1] Uninstall llama-cpp-python
"%PY%" -m pip uninstall -y llama-cpp-python 2>nul
echo.
echo [2] Try older wheels (Win7-friendlier)
set CMAKE_ARGS=-DLLAMA_AVX=ON -DLLAMA_AVX2=OFF -DLLAMA_AVX512=OFF -DLLAMA_FMA=OFF
for %%V in (0.2.20 0.2.26 0.2.55 0.2.90 0.2.11) do (
  echo --- try %%V ---
  "%PY%" -m pip install "llama-cpp-python==%%V" --force-reinstall --prefer-binary
  "%PY%" -c "from llama_cpp import Llama; print('IMPORT_OK', '%%V')" && goto :ok
)
echo.
echo [FAIL] No compatible wheel imported on this PC.
echo Visual C++ Redistributable 2015-2022 x64 is also required.
echo Best option: run GGUF Runner on Windows 10/11 for model load.
echo OSINT / Terminal / Tools still work on Windows 7 without a model.
pause
exit /b 1
:ok
echo.
echo [OK] Import succeeded. Close the app completely and reopen RUN_GUI.bat
echo Then load model with ctx=1024 or 2048 and GPU layers=0
pause
