<#
.SYNOPSIS
    Stops standalone local ERP.APsolutions FastAPI (8000) and Vite (5173) processes cleanly.
#>
param(
    [switch]$IncludeMySQL
)

$ErrorActionPreference = "SilentlyContinue"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunDir = Join-Path $RepoRoot ".local-run"

function Stop-ServiceByPortOrPid {
    param([string]$Label, [int]$Port, [string]$PidFile)
    $pids = New-Object System.Collections.Generic.HashSet[int]

    if (Test-Path $PidFile) {
        $rawPid = (Get-Content $PidFile -Raw).Trim()
        if ($rawPid -match '^\d+$') {
            $null = $pids.Add([int]$rawPid)
        }
        Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
    }

    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            $null = $pids.Add([int]$c.OwningProcess)
        }
    }

    if ($pids.Count -eq 0) {
        Write-Host "[--] $Label is not running on port $Port" -ForegroundColor Gray
        return
    }

    foreach ($procId in $pids) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
            Write-Host "[OK] Stopped $Label (PID: $procId, Port: $Port)" -ForegroundColor Green
        }
    }
}

Stop-ServiceByPortOrPid -Label "Vite Frontend" -Port 5173 -PidFile (Join-Path $RunDir "frontend.pid")
Stop-ServiceByPortOrPid -Label "FastAPI Backend" -Port 8000 -PidFile (Join-Path $RunDir "backend.pid")

if ($IncludeMySQL) {
    $mysqlConns = Get-NetTCPConnection -LocalPort 3306 -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $mysqlConns) {
        if ($c.OwningProcess -gt 0) {
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
            Write-Host "[OK] Stopped MySQL (PID: $($c.OwningProcess), Port: 3306)" -ForegroundColor Green
        }
    }
}
