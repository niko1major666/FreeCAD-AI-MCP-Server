param(
    [string[]]$Only = @()
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw "No .venv found. Run .\scripts\setup.ps1 first."
}

$cases = @(
    @{ Name = 'phase1'; Script = 'scripts\acceptance_phase1.py' },
    @{ Name = 'phase2'; Script = 'scripts\acceptance_phase2.py' },
    @{ Name = 'phase3'; Script = 'scripts\acceptance_phase3.py' },
    @{ Name = 'phase3.5'; Script = 'scripts\acceptance_phase3_native.py' },
    @{ Name = 'phase4'; Script = 'scripts\acceptance_phase4.py' },
    @{ Name = 'phase6'; Script = 'scripts\acceptance_phase6.py' },
    @{ Name = 'phase7'; Script = 'scripts\acceptance_phase7.py' },
    @{ Name = 'phase8'; Script = 'scripts\acceptance_phase8.py' },
    @{ Name = 'phase9'; Script = 'scripts\acceptance_phase9.py' },
    @{ Name = 'phase10'; Script = 'scripts\acceptance_phase10.py' },
    @{ Name = 'phase12'; Script = 'scripts\acceptance_phase12.py' },
    @{ Name = 'phase13'; Script = 'scripts\acceptance_phase13.py' },
    @{ Name = 'phase15'; Script = 'scripts\acceptance_phase15.py' },
    @{ Name = 'phase16'; Script = 'scripts\acceptance_phase16.py' },
    @{ Name = 'phase19'; Script = 'scripts\acceptance_phase19.py' },
    @{ Name = 'phase20'; Script = 'scripts\acceptance_phase20.py' },
    @{ Name = 'phase21'; Script = 'scripts\acceptance_phase21.py' }

)

$results = @()
foreach ($case in $cases) {
    if ($Only.Count -gt 0 -and $Only -notcontains $case.Name) { continue }
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $out = Join-Path $env:TEMP ("fcmcp_$($case.Name)_$stamp.out.log")
    $err = Join-Path $env:TEMP ("fcmcp_$($case.Name)_$stamp.err.log")
    Write-Host "=== $($case.Name): $($case.Script) ==="
    $process = Start-Process -FilePath $python -ArgumentList @($case.Script) -WorkingDirectory $root -NoNewWindow -Wait -PassThru -RedirectStandardOutput $out -RedirectStandardError $err
    $last = ''
    if (Test-Path -LiteralPath $out) {
        $last = (Get-Content -LiteralPath $out -Tail 1)
    }
    $ok = ($process.ExitCode -eq 0)
    $results += [pscustomobject]@{
        Phase = $case.Name
        ExitCode = $process.ExitCode
        OK = $ok
        LastLine = $last
    }
    Write-Host ("    exit={0} ok={1} last={2}" -f $process.ExitCode, $ok, $last)
}

Write-Host ""
$results | Format-Table -AutoSize
$failed = @($results | Where-Object { -not $_.OK })
if ($failed.Count -gt 0) {
    Write-Host "FAILED: $($failed.Phase -join ', ')"
    exit 1
}
Write-Host "ALL_ACCEPTANCE_OK"
exit 0
