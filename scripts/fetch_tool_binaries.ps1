# Fetch portable tool binaries into tools\ for offline installer (Windows runner)
# Non-fatal per tool: missing one must not fail the whole build.
$ErrorActionPreference = "Continue"
$Root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
if (-not (Test-Path (Join-Path $PSScriptRoot "..\version.json"))) {
  $Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
} else {
  $Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}
$Tools = Join-Path $Root "tools"
$Fuzz = Join-Path $Tools "fuzz"
New-Item -ItemType Directory -Force -Path $Fuzz | Out-Null
$Log = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $Log | Out-Null
$LogFile = Join-Path $Log "fetch_tools.log"
function Log($m) { $m | Tee-Object -FilePath $LogFile -Append }

Log "=== fetch_tool_binaries $(Get-Date) ==="
Log "ROOT=$Root"

function Get-Zip($Url, $DestDir, $Name) {
  try {
    $zip = Join-Path $env:TEMP "$Name.zip"
    Log "GET $Url"
    Invoke-WebRequest -Uri $Url -OutFile $zip -UseBasicParsing -TimeoutSec 600
    if (-not (Test-Path $zip) -or (Get-Item $zip).Length -lt 1000) {
      Log "FAIL small/missing zip $Name"
      return $false
    }
    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
    Expand-Archive -Path $zip -DestinationPath $DestDir -Force
    Log "OK $Name -> $DestDir size=$((Get-Item $zip).Length)"
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
    return $true
  } catch {
    Log "ERR $Name : $_"
    return $false
  }
}

# --- nmap portable (windows) ---
# Official release zip pattern; pin a known version when possible
$nmapOk = $false
foreach ($u in @(
  "https://nmap.org/dist/nmap-7.95-win32.zip",
  "https://nmap.org/dist/nmap-7.94-win32.zip"
)) {
  if (Get-Zip $u (Join-Path $Tools "nmap") "nmap") { $nmapOk = $true; break }
}
Log "nmap=$nmapOk"

# --- radare2 windows release (best-effort from GitHub API) ---
try {
  $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/radareorg/radare2/releases/latest" -Headers @{ "User-Agent" = "ElfRanr-CI" }
  $asset = $rel.assets | Where-Object { $_.name -match "w64|windows|win64" -and $_.name -match "zip" } | Select-Object -First 1
  if ($asset) {
    Get-Zip $asset.browser_download_url (Join-Path $Tools "radare2") "radare2" | Out-Null
  } else {
    Log "radare2: no windows asset on latest release"
  }
} catch {
  Log "radare2 API err: $_"
}

# --- Place PATH helpers ---
$readme = @"
Elf Ranr tools folder
- nmap\   : if present, nmap.exe on PATH via RUN_GUI
- radare2\: r2.exe
- fuzz\   : optional fuzzers (add manually if CI could not fetch)

Large tools (Ghidra, WinAFL, MobSF) are not fully embedded (size/license).
Install extra via tools\INSTALL_EXTRA.md
"@
Set-Content -Path (Join-Path $Tools "README.txt") -Value $readme -Encoding UTF8

# Flatten: copy first nmap.exe / r2.exe to tools\ root for easy _which_any
Get-ChildItem -Path $Tools -Recurse -Filter "nmap.exe" -ErrorAction SilentlyContinue |
  Select-Object -First 1 | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $Tools "nmap.exe") -Force
    Log "nmap.exe staged"
  }
Get-ChildItem -Path $Tools -Recurse -Filter "r2.exe" -ErrorAction SilentlyContinue |
  Select-Object -First 1 | ForEach-Object {
    Copy-Item $_.FullName (Join-Path $Tools "r2.exe") -Force
    Log "r2.exe staged"
  }

# frida via pip into offline python if payload exists (done in workflow separately)
Log "=== done ==="
exit 0
