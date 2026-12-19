# Build and flash one motor test (or the main firmware) onto the Glyph, then show what it prints.
#
#   tests\test.cmd                 menu
#   tests\test.cmd table           1 table | 2 swing | 3 probe1 | 4 probe2 | 5 lift | 6 pins | 7 main (the tester firmware)
#   tests\test.cmd swing -BuildOnly        build, don't flash
#   tests\test.cmd lift -NoMonitor         flash, don't show the messages
#
# Flashing: if the Glyph runs this firmware or a test already, it is switched to its boot drive (RPI-RP2) over USB
# by itself. Otherwise hold BOOT while plugging it in, and the script carries on when the drive appears.
param([Parameter(Position = 0)][string]$Test = '', [switch]$BuildOnly, [switch]$NoMonitor)
$ErrorActionPreference = 'Stop'

$Tests = [ordered]@{
    table  = @('test_1_table', 'TABLE stepper: quarter turn each way')
    swing  = @('test_2_swing', 'SWING stepper (arm): +-10 deg')
    probe1 = @('test_3_probe1', 'PROBE 1 rack stepper: +-15 mm')
    probe2 = @('test_4_probe2', 'PROBE 2 rack stepper: +-15 mm')
    lift   = @('test_5_lift_servo', 'LIFT servo (MG995): 0..10 mm')
    pins   = @('test_6_pins', 'PIN FINDER: touch 3V3 to a Glyph pin, see which GPIO it is')
    main   = @('ps10_tester', 'MAIN tester firmware (when the tests are done)')
}
$Keys = @($Tests.Keys)

if (-not $Test) {
    Write-Host "`nPS10 motor tests`n"
    for ($i = 0; $i -lt $Keys.Count; $i++) { Write-Host ("  {0}  {1,-7} {2}" -f ($i + 1), $Keys[$i], $Tests[$Keys[$i]][1]) }
    $Test = Read-Host "`nWhich one (1-7 or name)"
}
if ($Test -match '^\d$' -and [int]$Test -ge 1 -and [int]$Test -le $Keys.Count) { $Test = $Keys[[int]$Test - 1] }
$Test = $Test.ToLower()
if (-not $Tests.Contains($Test)) { throw "unknown test '$Test': use one of $($Keys -join ', ')" }
$Target = $Tests[$Test][0]

. "$PSScriptRoot\setup.ps1"                                   # tools, and the environment for the build

# ---- build
$Fw = "$Root\firmware"
if ($Test -eq 'main') { $Src = $Fw; $Build = "$Fw\build"; $Uf2 = "$Build\ps10_tester.uf2" }
else { $Src = "$PSScriptRoot\motors"; $Build = "$PSScriptRoot\build"; $Uf2 = "$PSScriptRoot\uf2\$Target.uf2" }
Write-Host "`nBuilding $Target"
Run cmake -S $Src -B $Build -G Ninja "-Dpicotool_DIR=$PicotoolDir" --log-level=WARNING
Run cmake --build $Build --target $Target
Write-Host "  [ok] $Uf2" -ForegroundColor Green
if ($BuildOnly) { return }

# ---- flash
function Get-BootDrive {                                     # the RPI-RP2 drive, by its INFO_UF2.TXT
    Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Root -and (Test-Path (Join-Path $_.Root 'INFO_UF2.TXT')) } | Select-Object -First 1
}
function Get-PicoPorts {                                     # COM ports of RP2040 USB serial (vendor 2E8A)
    Get-CimInstance Win32_PnPEntity | Where-Object { $_.PNPDeviceID -like 'USB\VID_2E8A*' -and $_.Name -match '\((COM\d+)\)' } |
        ForEach-Object { $Matches[1] }
}
function Wait-For($seconds, $what) {
    for ($t = 0; $t -lt $seconds * 4; $t++) { $r = & $what; if ($r) { return $r }; Start-Sleep -Milliseconds 250 }
    return $null
}

Write-Host "`nFlashing"
$drive = Get-BootDrive
if (-not $drive) {
    foreach ($p in @(Get-PicoPorts)) {                       # opening the port at 1200 baud restarts a Pico SDK program into its boot drive
        Write-Host "  switching the Glyph on $p to its boot drive"
        try { $s = New-Object System.IO.Ports.SerialPort $p, 1200; $s.Open(); $s.Close() } catch { }
    }
    $drive = Wait-For 8 { Get-BootDrive }
}
if (-not $drive) {
    Write-Host '  Hold the BOOT button on the Glyph, unplug its USB cable and plug it back in, then let go.' -ForegroundColor Yellow
    Write-Host '  Waiting for the RPI-RP2 drive (60 s)...'
    $drive = Wait-For 60 { Get-BootDrive }
    if (-not $drive) { throw 'no RPI-RP2 drive appeared' }
}
Copy-Item $Uf2 $drive.Root
Write-Host "  [ok] copied to $($drive.Root), the Glyph restarts" -ForegroundColor Green
if ($NoMonitor) { return }

# ---- show what it prints
Write-Host "`nSwitch on the 5 V motor supply now. Messages from the board (Ctrl+C to stop):`n"
$port = Wait-For 15 { @(Get-PicoPorts)[0] }
if (-not $port) { Write-Host '  (no USB serial port appeared; the test runs anyway)'; return }
$s = New-Object System.IO.Ports.SerialPort $port, 115200
$s.DtrEnable = $true; $s.ReadTimeout = 500
$s.Open()
try {
    while ($true) {
        try { Write-Host ("  " + $s.ReadLine().TrimEnd()) } catch [TimeoutException] { }
    }
} finally { $s.Close() }
