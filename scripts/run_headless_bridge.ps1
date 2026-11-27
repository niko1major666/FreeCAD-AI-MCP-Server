param(
    [string]$Open = "",
    [int]$Port = 0,
    [string]$FreeCADCmd = "D:\freecad\bin\freecadcmd.exe"
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($Open) { $env:FREECAD_MCP_OPEN = (Resolve-Path $Open).Path }
if ($Port -gt 0) { $env:FREECAD_MCP_PORT = "$Port" }
Push-Location $root
try {
    & $FreeCADCmd 'bridge\headless_bridge.py'
} finally {
    Pop-Location
}
