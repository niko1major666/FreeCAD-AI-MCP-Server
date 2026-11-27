param(
    [string]$FreeCADModDir = (Join-Path $env:APPDATA 'FreeCAD\Mod'),
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$source = (Resolve-Path (Join-Path $PSScriptRoot '..\addon\FreeCADAIMCP')).Path
$target = Join-Path $FreeCADModDir 'FreeCADAIMCP'

New-Item -ItemType Directory -Force -Path $FreeCADModDir | Out-Null
if (Test-Path -LiteralPath $target) {
    if (-not $Force) {
        throw "FreeCADAIMCP is already installed at $target. Re-run with -Force to overwrite."
    }
    Remove-Item -LiteralPath $target -Recurse -Force
}

Copy-Item -LiteralPath $source -Destination $target -Recurse -Force
Get-ChildItem -LiteralPath $target -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Write-Host "Installed FreeCADAIMCP -> $target"
Write-Host "Restart FreeCAD, open the 'AI MCP' workbench and click 'Start AI MCP Bridge'."
