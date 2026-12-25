# Build, test, check the ROM, and record everything.
#   ./build.ps1                     everything (needs your SMB1 dump and Mesen 2)
#   ./build.ps1 -NoCapture          build and tests only: no ROM, no emulator
#   ./build.ps1 -Play               play the battle yourself in Mesen's window
param(
    [string]$Rom,
    [string]$Mesen,
    [switch]$FetchMesen,
    [switch]$NoCapture,
    [switch]$Play
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Invoke-Step([string]$Name, [string[]]$Arguments) {
    Write-Host "`n== $Name" -ForegroundColor Cyan
    & python @Arguments
    if ($LASTEXITCODE) { Write-Host "FAILED: $Name" -ForegroundColor Red; exit 1 }
}

$romArgs = @(); if ($Rom) { $romArgs = '--rom', $Rom }
$emuArgs = @(); if ($Mesen) { $emuArgs += '--mesen', $Mesen }
if ($FetchMesen) { $emuArgs += '--fetch-mesen' }

Invoke-Step 'Assemble' @('tools/asm6502.py')
Invoke-Step 'Compile the animation streams' @('tools/compile_streams.py')
if ($Play) {
    Invoke-Step 'Write the live movie and the streamer' @('tools/director.py', '--live')
    Invoke-Step 'Play' (@('tools/run_and_capture.py', '--play') + $romArgs + $emuArgs)
    exit 0
}
Invoke-Step 'Play the battle and write the movies (about two minutes)' @('tools/director.py')
Invoke-Step 'First version: movie' @('tools/encode_ace_inputs.py')
Invoke-Step 'First version: 6502 tests (one to three minutes)' @('tests/test_engine_6502.py')
Invoke-Step "Director's Cut: 6502 tests" @('tests/test_director_6502.py')
if ($NoCapture) { Write-Host "`nBuilt and tested. Everything that needs the ROM was skipped."; exit 0 }
Invoke-Step 'Verify ROM and CHR tiles' (@('tools/verify_chr_tiles.py') + $romArgs)
Invoke-Step 'Live mode on the ROM' (@('tests/test_live_mesen.py') + $romArgs + $emuArgs)
Invoke-Step 'Run the movie on the ROM and record it' (@('tools/run_and_capture.py') + $romArgs + $emuArgs)
Write-Host "`nAll steps passed." -ForegroundColor Green
