;; Elf Ranr NSIS — optimized pack (size + install speed balance)
; توسعه نو — newdevelopmentir@gmail.com

!define APP_NAME "Elf Ranr"
!define APP_VERSION "4.38.1"
!define APP_PUBLISHER "Tosee No"
!define APP_URL "https://github.com/newdevelopmentir/Elf-Ranr"
!define APP_DIR "Elf-Ranr"

Name "${APP_NAME}"
OutFile "Output\Elf-Ranr-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\${APP_DIR}"
InstallDirRegKey HKCU "Software\${APP_PUBLISHER}\${APP_NAME}" "InstallDir"
RequestExecutionLevel user
Unicode true

; LZMA solid = smaller EXE (slower build; one-shot install OK)
SetCompressor /SOLID lzma
SetCompressorDictSize 16
SetDatablockOptimize on
CRCCheck on
BrandingText "${APP_NAME} ${APP_VERSION}"

!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "WinVer.nsh"

!define MUI_ABORTWARNING
!define MUI_ICON "assets\app.ico"
!define MUI_UNICON "assets\app.ico"
!define MUI_WELCOMEPAGE_TITLE "${APP_NAME} ${APP_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Offline install for Windows 7–11.$\r$\nPython embedded. Add .gguf models after setup.$\r$\nتوسعه نو — newdevelopmentir@gmail.com"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\RUN_GUI.bat"
!define MUI_FINISHPAGE_RUN_TEXT "Launch Elf Ranr"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\docs\INSTALL_WINDOWS.md"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Install guide"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var OSLabel

Section "Elf Ranr (required)" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"

  ${If} ${IsWin7}
    StrCpy $OSLabel "Windows 7"
  ${ElseIf} ${IsWin8}
    StrCpy $OSLabel "Windows 8"
  ${ElseIf} ${IsWin8.1}
    StrCpy $OSLabel "Windows 8.1"
  ${ElseIf} ${IsWin10}
    StrCpy $OSLabel "Windows 10/11"
  ${Else}
    StrCpy $OSLabel "Windows"
  ${EndIf}
  DetailPrint "OS: $OSLabel"

  ; --- Launchers (critical) ---
  File "..\CHAT.bat"
  File "..\RUN_GUI.bat"
  File "..\SETUP.bat"
  File /nonfatal "..\START.bat"
  File /nonfatal "..\Elf-Ranr.bat"
  File /nonfatal "..\FirstRun.bat"
  File /nonfatal "..\bootstrap.bat"
  File /nonfatal "..\نصب.txt"
  File "..\config.ini"
  File "..\version.json"
  File "..\README.md"
  File /nonfatal "..\LICENSE"
  File /nonfatal "..\requirements-core.txt"
  File /nonfatal "..\requirements.txt"

  ; --- App code (single recursive pass — faster than many File lines) ---
  SetOutPath "$INSTDIR\scripts"
  File /r "..\scripts\*.*"
  SetOutPath "$INSTDIR\docs"
  File /r "..\docs\*.*"
  SetOutPath "$INSTDIR\profiles"
  File /r "..\profiles\*.*"
  SetOutPath "$INSTDIR\assets"
  File /nonfatal /r "..\assets\*.*"
  SetOutPath "$INSTDIR\web"
  File /nonfatal /r "..\web\*.*"

  ; --- Python offline trees (largest payload) ---
  SetOutPath "$INSTDIR\python"
  File /r "payload\python-offline-amd64\*.*"
  SetOutPath "$INSTDIR\python38"
  File /nonfatal /r "payload\python-offline-win7-amd64\*.*"

  SetOutPath "$INSTDIR\tools"
  File /nonfatal /r "..\tools\*.*"
  SetOutPath "$INSTDIR\bin"
  File /nonfatal /r "..\bin\*.*"
  SetOutPath "$INSTDIR\installer\assets"
  File /nonfatal "assets\app.ico"

  ; Empty user dirs (no files — instant)
  CreateDirectory "$INSTDIR\models"
  CreateDirectory "$INSTDIR\logs"
  CreateDirectory "$INSTDIR\sessions"
  CreateDirectory "$INSTDIR\workspace"
  CreateDirectory "$INSTDIR\memory"
  CreateDirectory "$INSTDIR\books"
  CreateDirectory "$INSTDIR\dataset"

  ; Single post-install detect (avoid double ExecWait)
  DetailPrint "Detect Windows / preferred Python..."
  ExecWait '"$INSTDIR\scripts\install_detect_windows.bat"' $0
  DetailPrint "detect exit=$0"
  ; Bootstrap only if marker missing (keeps install time down)
  IfFileExists "$INSTDIR\profiles\os_class.txt" 0 +2
    DetailPrint "os_class.txt present"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\${APP_PUBLISHER}\${APP_NAME}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "UninstallString" "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "DisplayIcon" "$INSTDIR\installer\assets\app.ico"
SectionEnd

Section "Desktop icon" SecDesktop
  SectionIn 1
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\RUN_GUI.bat" "" "$INSTDIR\installer\assets\app.ico" 0
SectionEnd

Section "Start Menu" SecStart
  SectionIn 1
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\RUN_GUI.bat" "" "$INSTDIR\installer\assets\app.ico" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Repair SETUP.lnk" "$INSTDIR\SETUP.bat" "" "$INSTDIR\installer\assets\app.ico" 0
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APP_NAME}"
  ; Remove app; keep models by not wiping whole tree first
  RMDir /r "$INSTDIR\scripts"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\python38"
  RMDir /r "$INSTDIR\web"
  RMDir /r "$INSTDIR\profiles"
  RMDir /r "$INSTDIR\installer"
  RMDir /r "$INSTDIR\assets"
  Delete "$INSTDIR\*.bat"
  Delete "$INSTDIR\config.ini"
  Delete "$INSTDIR\version.json"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\Uninstall.exe"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"
  DeleteRegKey HKCU "Software\${APP_PUBLISHER}\${APP_NAME}"
  RMDir "$INSTDIR"
SectionEnd

LangString DESC_SecMain ${LANG_ENGLISH} "Core app + Python offline (required)"
LangString DESC_SecDesktop ${LANG_ENGLISH} "Desktop shortcut"
LangString DESC_SecStart ${LANG_ENGLISH} "Start Menu shortcuts"

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} $(DESC_SecMain)
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} $(DESC_SecDesktop)
  !insertmacro MUI_DESCRIPTION_TEXT ${SecStart} $(DESC_SecStart)
!insertmacro MUI_FUNCTION_DESCRIPTION_END
