param(
    [switch]$SkipTests,
    [switch]$InstallBridge
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root

$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Creating .venv ..."
    $basePython = (Get-Command python -ErrorAction Stop).Source
    & $basePython -m venv .venv
}

Write-Host "Installing freecad-ai-mcp (editable, dev extras) ..."
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e ".[dev]"

if (-not $SkipTests) {
    Write-Host "Running pytest ..."
    & $venvPython -m pytest -q
}

if ($InstallBridge) {
    & (Join-Path $PSScriptRoot 'install_bridge.ps1') -Force
}

Write-Host ""
Write-Host "Setup complete."
Write-Host "  Headless bridge: .\scripts\start.ps1"
Write-Host "  GUI bridge:      .\scripts\start_gui.ps1"
Write-Host "  Demo specs:      examples\README.md"
