# Makes sure everything needed to build for the Glyph RP2040 is on this PC, and installs what is missing:
#   Pico SDK 2.3.1 (+ TinyUSB), Arm GCC 14.2, picotool 2.3.1   in %USERPROFILE%\.pico-sdk  (same place as the VS Code Pico extension)
#   CMake + Ninja                                               in the project's .venv (Python)
# Run on its own (tests\setup.cmd) or let test.ps1 run it. Safe to run again: it only fetches what is missing.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'                     # Invoke-WebRequest is very slow with the progress bar

$Root = Split-Path $PSScriptRoot
$Pico = Join-Path $env:USERPROFILE '.pico-sdk'
$SdkVer = '2.3.1'
$Sdk = "$Pico\sdk\$SdkVer"
$Tc = "$Pico\toolchain\14_2_Rel1"
$Pt = "$Pico\picotool\$SdkVer\picotool"
$Venv = "$Root\.venv"
$TcUrl = 'https://developer.arm.com/-/media/Files/downloads/gnu/14.2.rel1/binrel/arm-gnu-toolchain-14.2.rel1-mingw-w64-x86_64-arm-none-eabi.zip'
$PtUrl = "https://github.com/raspberrypi/pico-sdk-tools/releases/download/v$SdkVer-0/picotool-$SdkVer-x64-win.zip"

function Say($ok, $what) { if ($ok) { Write-Host "  [ok] $what" -ForegroundColor Green } else { Write-Host "  [..] $what" -ForegroundColor Yellow } }
function Run($exe) {                                      # a program; stop if it fails (its messages on stderr are not errors)
    $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & $exe @args
    $code = $LASTEXITCODE; $ErrorActionPreference = $old
    if ($code -ne 0) { throw "$exe $args failed (exit $code)" }
}
function Get-Zip($url, $dest, $what) {
    Say $false "downloading $what (this happens once)"
    $zip = Join-Path $env:TEMP ([IO.Path]::GetFileName($url))
    Run curl.exe -L --fail --retry 3 -o $zip $url
    New-Item -ItemType Directory -Force $dest | Out-Null
    Run "$env:SystemRoot\System32\tar.exe" -xf $zip -C $dest                          # tar in Windows 10/11 unpacks zips, much faster than Expand-Archive
    Remove-Item $zip
}

Write-Host 'Checking the Pico build tools'

# Python venv with CMake and Ninja
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    Say $false 'creating the Python environment .venv'
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { Run py -3 -m venv $Venv } else { Run python -m venv $Venv }
}
if (-not (Test-Path "$Venv\Scripts\cmake.exe") -or -not (Test-Path "$Venv\Scripts\ninja.exe")) {
    Say $false 'installing CMake and Ninja'
    Run "$Venv\Scripts\python.exe" -m pip install --quiet cmake ninja
}
Say $true 'CMake + Ninja'

# Pico SDK with TinyUSB (USB serial). The other submodules (Wi-Fi, Bluetooth) aren't needed.
if (-not (Test-Path "$Sdk\pico_sdk_init.cmake")) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'git is needed to fetch the Pico SDK: install Git for Windows, then run this again' }
    Say $false "downloading Pico SDK $SdkVer"
    Run git clone --quiet --depth 1 --branch $SdkVer https://github.com/raspberrypi/pico-sdk.git $Sdk
}
if (-not (Test-Path "$Sdk\lib\tinyusb\src\tusb.h")) {
    Say $false 'downloading TinyUSB'
    Run git -C $Sdk submodule update --init --depth 1 lib/tinyusb
}
Say $true "Pico SDK $SdkVer"

# Arm GCC
if (-not (Test-Path "$Tc\bin\arm-none-eabi-gcc.exe")) { Get-Zip $TcUrl $Tc 'Arm GCC 14.2 (about 300 MB)' }
if (-not (Test-Path "$Tc\bin\arm-none-eabi-gcc.exe")) {          # the zip may hold one top folder: lift it out
    $inner = Get-ChildItem $Tc -Directory | Where-Object { Test-Path "$($_.FullName)\bin\arm-none-eabi-gcc.exe" } | Select-Object -First 1
    if (-not $inner) { throw "Arm GCC did not unpack into $Tc" }
    Get-ChildItem $inner.FullName | Move-Item -Destination $Tc
    Remove-Item $inner.FullName
}
Say $true 'Arm GCC 14.2'

# picotool: the SDK uses it to make the UF2 files
if (-not (Test-Path "$Pt\picotool.exe")) { Get-Zip $PtUrl "$Pico\picotool\$SdkVer" "picotool $SdkVer" }
Say $true "picotool $SdkVer"

# for the build in this PowerShell session
$env:PICO_SDK_PATH = $Sdk -replace '\\', '/'
$env:PICO_TOOLCHAIN_PATH = $Tc -replace '\\', '/'
$env:PATH = "$Venv\Scripts;$Tc\bin;$env:PATH"
$PicotoolDir = $Pt -replace '\\', '/'
