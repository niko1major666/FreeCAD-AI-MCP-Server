param(
    [switch]$Verify
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw "No .venv found. Run .\scripts\setup.ps1 first."
}

Write-Host "Installing build tooling ..."
& $python -m pip install -q build

$dist = Join-Path $root 'dist'
if (Test-Path -LiteralPath $dist) {
    Write-Host "Removing old dist ..."
    Remove-Item -LiteralPath $dist -Recurse -Force
}
Write-Host "Building sdist + wheel ..."
$buildOut = Join-Path $env:TEMP ('freecad_ai_mcp_build_' + [guid]::NewGuid().ToString('N') + '.out')
$buildErr = Join-Path $env:TEMP ('freecad_ai_mcp_build_' + [guid]::NewGuid().ToString('N') + '.err')
$build = Start-Process -FilePath $python -ArgumentList @('-m', 'build') -NoNewWindow -Wait -PassThru -RedirectStandardOutput $buildOut -RedirectStandardError $buildErr
if ($build.ExitCode -ne 0) {
    Get-Content -LiteralPath $buildOut -Tail 20
    Get-Content -LiteralPath $buildErr -Tail 20
    throw "python -m build failed with exit code $($build.ExitCode)."
}
Get-Content -LiteralPath $buildOut -Tail 5
Get-ChildItem -LiteralPath $dist | Select-Object Name, Length | Format-Table -AutoSize

if ($Verify) {
    $wheel = Get-ChildItem -LiteralPath $dist -Filter '*.whl' | Select-Object -First 1
    if (-not $wheel) { throw "No wheel produced." }
    $clean = Join-Path $env:TEMP ('freecad_ai_mcp_release_' + [guid]::NewGuid().ToString('N'))
    Write-Host "Verifying wheel in clean venv: $clean"
    python -m venv $clean
    $cleanPython = Join-Path $clean 'Scripts\python.exe'
    $pipOut = Join-Path $clean 'pip.out.log'
    $pipErr = Join-Path $clean 'pip.err.log'
    $pip = Start-Process -FilePath $cleanPython -ArgumentList @('-m', 'pip', 'install', '-q', $wheel.FullName) -NoNewWindow -Wait -PassThru -RedirectStandardOutput $pipOut -RedirectStandardError $pipErr
    if ($pip.ExitCode -ne 0) {
        Get-Content -LiteralPath $pipOut -Tail 20
        Get-Content -LiteralPath $pipErr -Tail 20
        throw "Clean wheel install failed."
    }
    $verifyScript = Join-Path $clean 'verify.py'
    @'
import os, tempfile
os.chdir(tempfile.mkdtemp())
from importlib import resources
from freecad_ai_mcp import __version__
files = resources.files("freecad_ai_mcp").joinpath("resources_data")
for name in ("feature_spec.json", "assembly_spec.json", "drawing_spec.json", "drawing_import.md", "examples_specs.json", "error_codes.md"):
    assert files.joinpath(name).is_file(), name
print("RELEASE_VERIFY_OK", __version__)
'@ | Set-Content -LiteralPath $verifyScript -Encoding UTF8
    & $cleanPython $verifyScript
    if ($LASTEXITCODE -ne 0) { throw "Wheel verification failed." }
    Write-Host "Release verification passed."
}

Write-Host ""
Write-Host "Artifacts:"
Write-Host "  $dist"
