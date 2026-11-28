param(
    [string]$FreeCADExe = ""
)

$ErrorActionPreference = 'Stop'
if (-not $FreeCADExe) {
    $FreeCADExe = $env:FREECAD_EXE
    if (-not $FreeCADExe) { $FreeCADExe = 'D:\freecad\bin\freecad.exe' }
}
if (-not (Test-Path -LiteralPath $FreeCADExe)) {
    throw "FreeCAD GUI not found at $FreeCADExe. Pass -FreeCADExe or set FREECAD_EXE."
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script = Join-Path $root 'scripts\gui_bridge.py'
Push-Location $root
try {
    Write-Host "Starting FreeCAD GUI MCP bridge (PDF/SVG export enabled) ..."
    & $FreeCADExe $script
} finally {
    Pop-Location
}
