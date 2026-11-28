<#
.SYNOPSIS
Stop SSD-Monitor FastAPI backend (and dev frontend server if running).
#>
$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $RootDir "data\ssd_monitor.pid"

$stoppedAny = $false

if (Test-Path $PidFile) {
    $info = Get-Content $PidFile | ConvertFrom-Json
    foreach ($key in @("frontend_pid", "backend_pid")) {
        $procId = $info.$key
        if ($procId) {
            $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
            if ($proc) {
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
                Write-Host "Stopped $key (PID $procId)" -ForegroundColor Green
                $stoppedAny = $true
            }
        }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

# Fallback: ensure nothing remains bound to 127.0.0.1:8000
$conns = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($conn in $conns) {
    if ($conn.OwningProcess -and $conn.OwningProcess -gt 0) {
        $p = Get-Process -Id $conn.OwningProcess -ErrorAction SilentlyContinue
        if ($p -and $p.ProcessName -match "python|uvicorn") {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            Write-Host "Stopped listener process $($p.ProcessName) (PID $($p.Id)) on 127.0.0.1:8000" -ForegroundColor Green
            $stoppedAny = $true
        }
    }
}

if (-not $stoppedAny) {
    Write-Host "No running SSD-Monitor process found." -ForegroundColor Yellow
}
