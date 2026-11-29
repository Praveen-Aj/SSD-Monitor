<#
.SYNOPSIS
Start SSD-Monitor FastAPI backend (and Vite dev server when -Dev / --dev is passed).
Binds to 127.0.0.1:8000 by default, verifies /api/v1/system/health before reporting success,
detects port conflicts, handles stale PID files, and cleans up partial startup failures.
#>
param(
    [switch]$Dev,
    [switch]$App,
    [int]$HealthTimeoutSec = 20
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

if ($args -contains "--dev") {
    $Dev = $true
}

$DataDir = Join-Path $RootDir "data"
if (-not (Test-Path $DataDir)) {
    New-Item -ItemType Directory -Path $DataDir -Force | Out-Null
}
$PidFile = Join-Path $DataDir "ssd_monitor.pid"
$BackendPort = 8000
$FrontendPort = 5173
$HealthUrl = "http://127.0.0.1:$BackendPort/api/v1/system/health"

function Get-ProcessCommandLine {
    param([int]$ProcessId)
    try {
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
        if ($cim) { return [string]$cim.CommandLine }
    } catch {}
    return ""
}

function Test-IsSSDMonitorBackendProcess {
    param([int]$ProcessId)
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $proc) { return $false }
    $cmd = Get-ProcessCommandLine -ProcessId $ProcessId
    return ($cmd -match "backend\.app:app|main\.py")
}

function Test-BackendHealth {
    param([string]$Url)
    try {
        $resp = Invoke-RestMethod -Uri $Url -TimeoutSec 2 -ErrorAction Stop
        return ($resp -and ($resp.status -eq "ok" -or $resp.status -eq "degraded"))
    } catch {
        return $false
    }
}

function Get-ListeningPid {
    param([int]$Port)
    $conn = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn -and $conn.OwningProcess -gt 0) {
        return [int]$conn.OwningProcess
    }
    return $null
}

# 1. Inspect existing PID file safely
if (Test-Path $PidFile) {
    $existing = Get-Content $PidFile -ErrorAction SilentlyContinue | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($existing -and $existing.backend_pid -and (Test-IsSSDMonitorBackendProcess -ProcessId ([int]$existing.backend_pid))) {
        if (Test-BackendHealth -Url $HealthUrl) {
            Write-Host "SSD-Monitor backend is already running (PID $($existing.backend_pid)) on http://127.0.0.1:$BackendPort" -ForegroundColor Yellow
            exit 0
        }
    }
    Write-Host "Removing stale PID file: $PidFile" -ForegroundColor DarkGray
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

# 2. Detect port conflicts on 127.0.0.1:8000 (and 5173 in dev mode)
$portOwner = Get-ListeningPid -Port $BackendPort
if ($portOwner) {
    if ((Test-IsSSDMonitorBackendProcess -ProcessId $portOwner) -and (Test-BackendHealth -Url $HealthUrl)) {
        Write-Host "SSD-Monitor backend is already running (PID $portOwner) on http://127.0.0.1:$BackendPort" -ForegroundColor Yellow
        exit 0
    }
    $ownerProc = Get-Process -Id $portOwner -ErrorAction SilentlyContinue
    $ownerName = if ($ownerProc) { $ownerProc.ProcessName } else { "unknown" }
    Write-Error "Port $BackendPort on 127.0.0.1 is already in use by PID $portOwner ($ownerName). Resolve the conflict before starting SSD-Monitor."
    exit 1
}

if ($Dev) {
    $feOwner = Get-ListeningPid -Port $FrontendPort
    if ($feOwner) {
        $feProc = Get-Process -Id $feOwner -ErrorAction SilentlyContinue
        $feName = if ($feProc) { $feProc.ProcessName } else { "unknown" }
        Write-Error "Port $FrontendPort on 127.0.0.1 is already in use by PID $feOwner ($feName). Stop it before starting dev mode."
        exit 1
    }
}

$PythonExe = "python"
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
}

$backendProc = $null
$frontendProc = $null

function Invoke-PartialCleanup {
    if ($frontendProc -and -not $frontendProc.HasExited) {
        Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($backendProc -and -not $backendProc.HasExited) {
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

try {
    if ($Dev) {
        Write-Host "Starting SSD-Monitor in DEV mode..." -ForegroundColor Cyan
        $backendArgs = @("-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "$BackendPort", "--reload")
        $backendProc = Start-Process -FilePath $PythonExe -ArgumentList $backendArgs -WorkingDirectory $RootDir -PassThru -WindowStyle Hidden

        $FrontendDir = Join-Path $RootDir "frontend"
        $PkgJson = Join-Path $FrontendDir "package.json"
        if (-not (Test-Path $PkgJson)) {
            throw "frontend/package.json not found in $FrontendDir"
        }
        $frontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $FrontendDir -PassThru -WindowStyle Hidden
    } else {
        $DistIndex = Join-Path $RootDir "frontend\dist\index.html"
        if (-not (Test-Path $DistIndex)) {
            Write-Warning "frontend/dist/index.html not found. API will run on http://127.0.0.1:$BackendPort; build frontend or pass -Dev for Vite UI."
        }
        Write-Host "Starting SSD-Monitor in PRODUCTION mode..." -ForegroundColor Cyan
        $backendArgs = @("main.py", "--web", "--tray", "--host", "127.0.0.1", "--port", "$BackendPort")
        $backendProc = Start-Process -FilePath $PythonExe -ArgumentList $backendArgs -WorkingDirectory $RootDir -PassThru -WindowStyle Hidden
    }

    # 3. Wait for /api/v1/system/health to verify backend readiness
    $deadline = (Get-Date).AddSeconds($HealthTimeoutSec)
    $healthy = $false
    while ((Get-Date) -lt $deadline) {
        if ($backendProc.HasExited) {
            throw "Backend process exited prematurely with exit code $($backendProc.ExitCode). Check logs/error.log for details."
        }
        if (Test-BackendHealth -Url $HealthUrl) {
            $healthy = $true
            break
        }
        Start-Sleep -Milliseconds 400
    }

    if (-not $healthy) {
        throw "Backend health check timed out after ${HealthTimeoutSec}s at $HealthUrl."
    }

    $pids = @{
        backend_pid = $backendProc.Id
        frontend_pid = if ($frontendProc) { $frontendProc.Id } else { $null }
        mode = if ($Dev) { "dev" } else { "prod" }
        port = $BackendPort
        started_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    }
    $pids | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

    if ($Dev -and $frontendProc) {
        Write-Host "Frontend Vite dev server running (PID $($frontendProc.Id)) on http://127.0.0.1:$FrontendPort" -ForegroundColor Green
    }
    Write-Host "SSD-Monitor backend healthy (PID $($backendProc.Id)) at http://127.0.0.1:$BackendPort" -ForegroundColor Green
    if ($App) {
        $edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
        if (-not (Test-Path $edge)) { $edge = "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe" }
        if (Test-Path $edge) {
            Start-Process -FilePath $edge -ArgumentList @("--app=http://127.0.0.1:$BackendPort", "--window-size=1360,860") | Out-Null
        } else {
            Start-Process "http://127.0.0.1:$BackendPort" | Out-Null
        }
    }
    exit 0
} catch {
    Write-Host "Startup failed: $($_.Exception.Message)" -ForegroundColor Red
    Invoke-PartialCleanup
    exit 1
}
