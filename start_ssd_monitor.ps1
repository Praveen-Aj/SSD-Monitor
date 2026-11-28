<#
.SYNOPSIS
Start SSD-Monitor FastAPI backend (and Vite dev server when --dev / -Dev is passed).
Binds to 127.0.0.1:8000 by default.
#>
param(
    [switch]$Dev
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

if (Test-Path $PidFile) {
    $existing = Get-Content $PidFile -ErrorAction SilentlyContinue | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($existing -and $existing.backend_pid) {
        $proc = Get-Process -Id $existing.backend_pid -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "SSD-Monitor backend is already running (PID $($existing.backend_pid)) on http://127.0.0.1:8000" -ForegroundColor Yellow
            exit 0
        }
    }
}

$PythonExe = "python"
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
}

$pids = @{
    backend_pid = $null
    frontend_pid = $null
    mode = if ($Dev) { "dev" } else { "prod" }
    started_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
}

if ($Dev) {
    Write-Host "Starting SSD-Monitor in DEV mode..." -ForegroundColor Cyan
    $backendArgs = @("-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--reload")
    $backendProc = Start-Process -FilePath $PythonExe -ArgumentList $backendArgs -WorkingDirectory $RootDir -PassThru -WindowStyle Hidden
    $pids.backend_pid = $backendProc.Id

    $FrontendDir = Join-Path $RootDir "frontend"
    $PkgJson = Join-Path $FrontendDir "package.json"
    if (Test-Path $PkgJson) {
        $frontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $FrontendDir -PassThru -WindowStyle Hidden
        $pids.frontend_pid = $frontendProc.Id
        Write-Host "Frontend Vite dev server started (PID $($frontendProc.Id)) on http://127.0.0.1:5173" -ForegroundColor Green
    }
    Write-Host "Backend API started (PID $($backendProc.Id)) on http://127.0.0.1:8000" -ForegroundColor Green
} else {
    $DistIndex = Join-Path $RootDir "frontend\dist\index.html"
    if (-not (Test-Path $DistIndex)) {
        Write-Warning "frontend/dist/index.html not found. API will run on http://127.0.0.1:8000; build frontend or pass --dev for Vite UI."
    }
    Write-Host "Starting SSD-Monitor in PRODUCTION mode..." -ForegroundColor Cyan
    $backendArgs = @("-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000")
    $backendProc = Start-Process -FilePath $PythonExe -ArgumentList $backendArgs -WorkingDirectory $RootDir -PassThru -WindowStyle Hidden
    $pids.backend_pid = $backendProc.Id
    Write-Host "SSD-Monitor running (PID $($backendProc.Id)) at http://127.0.0.1:8000" -ForegroundColor Green
}

$pids | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8
