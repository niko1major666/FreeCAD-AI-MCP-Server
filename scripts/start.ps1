param(
    [string]$Open = "",
    [int]$Port = 0,
    [string]$FreeCADCmd = ""
)

$ErrorActionPreference = 'Stop'
if (-not $FreeCADCmd) {
    $FreeCADCmd = $env:FREECAD_CMD
    if (-not $FreeCADCmd) { $FreeCADCmd = 'D:\freecad\bin\freecadcmd.exe' }
}
if (-not (Test-Path -LiteralPath $FreeCADCmd)) {
    throw "freecadcmd not found at $FreeCADCmd. Pass -FreeCADCmd or set FREECAD_CMD."
}

& (Join-Path $PSScriptRoot 'run_headless_bridge.ps1') -Open $Open -Port $Port -FreeCADCmd $FreeCADCmd
