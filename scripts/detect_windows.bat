@echo off
REM GGUF_OS_CLASS=legacy|modern
REM legacy = Win7 (6.1) + Win8.0 (6.2) → Python 3.8
REM modern = Win8.1 (6.3) + Win10/11 → Python 3.11
set "GGUF_OS_CLASS=modern"
set "GGUF_OS_VER="
set "GGUF_WMIC_VER="
set "GGUF_REG_VER="

for /f "tokens=*" %%A in ('ver 2^>nul') do set "GGUF_OS_VER=%%A"
echo %GGUF_OS_VER% | findstr /I "6.1." >nul && set "GGUF_OS_CLASS=legacy"
echo %GGUF_OS_VER% | findstr /I "6.2." >nul && set "GGUF_OS_CLASS=legacy"

for /f "tokens=2 delims==" %%V in ('wmic os get Version /value 2^>nul ^| findstr /I "Version="') do set "GGUF_WMIC_VER=%%V"
if defined GGUF_WMIC_VER (
 echo %GGUF_WMIC_VER% | findstr /B "6.1." >nul && set "GGUF_OS_CLASS=legacy"
 echo %GGUF_WMIC_VER% | findstr /B "6.2." >nul && set "GGUF_OS_CLASS=legacy"
)

for /f "tokens=3" %%R in ('reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v CurrentVersion 2^>nul ^| findstr /I "CurrentVersion"') do set "GGUF_REG_VER=%%R"
if "%GGUF_REG_VER%"=="6.1" set "GGUF_OS_CLASS=legacy"
if "%GGUF_REG_VER%"=="6.2" set "GGUF_OS_CLASS=legacy"
REM 6.3 = Win8.1 → modern (Python 3.11 OK)

exit /b 0
