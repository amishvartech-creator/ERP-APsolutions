<#
.SYNOPSIS
    Starts local ERP.APsolutions services (XAMPP MySQL if needed, FastAPI backend, and Vite frontend)
    as standalone detached OS processes that do not depend on an IDE or agent background task.
#>
param(
    [switch]$NoBrowser,
    [switch]$Restart
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RunDir = Join-Path $RepoRoot ".local-run"
if (-not (Test-Path $RunDir)) {
    New-Item -ItemType Directory -Path $RunDir | Out-Null
}

function Test-TcpPort {
    param([string]$HostName, [int]$Port)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(400, $false)) {
            $client.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Test-HttpOk {
    param([string]$Url)
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 300)
    } catch {
        return $false
    }
}

function Start-DetachedProcess {
    param(
        [string]$CommandLine,
        [string]$WorkingDirectory,
        [string]$FallbackFile,
        [string]$FallbackArgs
    )
    # Create via WMI Win32_Process so the child is parented to WmiPrvSE and survives caller shell/task exit cleanly.
    $startup = ([wmiclass]"Win32_ProcessStartup").CreateInstance()
    $startup.ShowWindow = 0
    $result = ([wmiclass]"Win32_Process").Create($CommandLine, $WorkingDirectory, $startup)
    if ($result.ReturnValue -eq 0) {
        return [int]$result.ProcessId
    }

    $proc = Start-Process -FilePath $FallbackFile -ArgumentList $FallbackArgs -WorkingDirectory $WorkingDirectory -WindowStyle Hidden -PassThru
    return $proc.Id
}

function Get-ListeningPid {
    param([int]$Port)
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) { return [int]$conn.OwningProcess }
    return $null
}

function Wait-Until {
    param([scriptblock]$Condition, [int]$TimeoutSeconds, [string]$FailureMessage)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Condition) { return }
        Start-Sleep -Milliseconds 400
    }
    throw $FailureMessage
}

function Ensure-WebService {
    param([hashtable]$Spec)
    $logFile = Join-Path $RunDir "$($Spec.Key).log"
    $pidFile = Join-Path $RunDir "$($Spec.Key).pid"

    if (Test-HttpOk -Url $Spec.ReadyUrl) {
        $existingPid = Get-ListeningPid -Port $Spec.Port
        if ($existingPid) { Set-Content -Path $pidFile -Value $existingPid -Encoding ASCII }
        Write-Host "[OK] $($Spec.Label) already running on port $($Spec.Port) (PID: $existingPid)" -ForegroundColor Green
        return
    }

    if (-not (Test-Path $Spec.Executable)) {
        throw "$($Spec.Label) executable not found at '$($Spec.Executable)'. Check local setup instructions in README.md."
    }

    $cmdInner = "`"$($Spec.Executable)`" $($Spec.Arguments) > `"$logFile`" 2>&1"
    $cmdLine = "cmd.exe /d /s /c `"$cmdInner`""
    Write-Host "[..] Starting $($Spec.Label)..." -ForegroundColor Cyan
    $null = Start-DetachedProcess -CommandLine $cmdLine -WorkingDirectory $Spec.WorkDir -FallbackFile "cmd.exe" -FallbackArgs "/d /s /c `"$cmdInner`""

    Wait-Until -Condition { Test-HttpOk -Url $Spec.ReadyUrl } -TimeoutSeconds 30 -FailureMessage "$($Spec.Label) failed to become ready at $($Spec.ReadyUrl). Inspect log: $logFile"

    $listeningPid = Get-ListeningPid -Port $Spec.Port
    if ($listeningPid) { Set-Content -Path $pidFile -Value $listeningPid -Encoding ASCII }
    Write-Host "[OK] $($Spec.Label) ready at $($Spec.DisplayUrl) (PID: $listeningPid)" -ForegroundColor Green
}

if ($Restart) {
    & (Join-Path $RepoRoot "stop-local.ps1")
}

# 1. Ensure local MySQL/MariaDB (port 3306) is running before FastAPI readiness checks.
if (-not (Test-TcpPort -HostName "127.0.0.1" -Port 3306)) {
    $xamppMysqld = "C:\xampp\mysql\bin\mysqld.exe"
    $xamppIni = "C:\xampp\mysql\bin\my.ini"
    if (Test-Path $xamppMysqld) {
        Write-Host "[..] Starting XAMPP MySQL on port 3306..." -ForegroundColor Cyan
        $mysqlCmd = "`"$xamppMysqld`" --defaults-file=`"$xamppIni`" --standalone"
        $null = Start-DetachedProcess -CommandLine $mysqlCmd -WorkingDirectory "C:\xampp" -FallbackFile $xamppMysqld -FallbackArgs "--defaults-file=`"$xamppIni`" --standalone"
        Wait-Until -Condition { Test-TcpPort -HostName "127.0.0.1" -Port 3306 } -TimeoutSeconds 25 -FailureMessage "XAMPP MySQL did not open port 3306. Check C:\xampp\mysql\data\mysql_error.log."
        Write-Host "[OK] Local MySQL listening on port 3306" -ForegroundColor Green
    } else {
        throw "MySQL is not listening on 127.0.0.1:3306 and C:\xampp\mysql\bin\mysqld.exe was not found."
    }
} else {
    Write-Host "[OK] Local MySQL already listening on port 3306" -ForegroundColor Green
}

# 2. Resolve Node & Python paths and start Backend + Frontend uniformly.
$nodeExe = (Get-Command node -ErrorAction Stop).Source
$services = @(
    @{
        Key        = "backend"
        Label      = "FastAPI Backend"
        Executable = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
        Arguments  = "-m uvicorn app.main:app --host 127.0.0.1 --port 8000"
        WorkDir    = Join-Path $RepoRoot "backend"
        Port       = 8000
        ReadyUrl   = "http://127.0.0.1:8000/api/v1/health/ready"
        DisplayUrl = "http://127.0.0.1:8000 (Swagger: http://127.0.0.1:8000/docs)"
    },
    @{
        Key        = "frontend"
        Label      = "Vite Frontend"
        Executable = $nodeExe
        Arguments  = "`"$(Join-Path $RepoRoot 'frontend\node_modules\vite\bin\vite.js')`" --port 5173"
        WorkDir    = Join-Path $RepoRoot "frontend"
        Port       = 5173
        ReadyUrl   = "http://localhost:5173/"
        DisplayUrl = "http://localhost:5173/"
    }
)

foreach ($svc in $services) {
    Ensure-WebService -Spec $svc
}

Write-Host ""
Write-Host "ERP.APsolutions is running independently in the background:" -ForegroundColor White
Write-Host "  Frontend : http://localhost:5173/" -ForegroundColor Yellow
Write-Host "  Backend  : http://127.0.0.1:8000" -ForegroundColor Yellow
Write-Host "  Swagger  : http://127.0.0.1:8000/docs" -ForegroundColor Yellow
Write-Host "  Logs     : $RunDir" -ForegroundColor Gray
Write-Host "  Stop all : .\stop-local.ps1 (or stop-local.bat)" -ForegroundColor Gray

if (-not $NoBrowser) {
    Start-Process "http://localhost:5173/"
}
