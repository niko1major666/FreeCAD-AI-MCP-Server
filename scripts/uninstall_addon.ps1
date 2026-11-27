param(
    [string]$FreeCADModDir = (Join-Path $env:APPDATA 'FreeCAD\Mod')
)

$target = Join-Path $FreeCADModDir 'FreeCADAIMCP'
if (Test-Path -LiteralPath $target) {
    Remove-Item -LiteralPath $target -Recurse -Force
    Write-Host "Removed $target"
} else {
    Write-Host "FreeCADAIMCP is not installed at $target"
}
