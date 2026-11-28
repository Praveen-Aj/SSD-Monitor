<#
.SYNOPSIS
Safely stop SSD-Monitor FastAPI backend (and Vite dev server if running).
Verifies process identity via CommandLine before terminating any process so unrelated
Python/Uvicorn/Node processes are never terminated.
#>
$ErrorActionPreference = "SilentlyContinue"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $RootDir "data\ssd_monitor.pid"
$BackendPort = 8000

function Get-ProcessCommandLine {
    param([int]$ProcessId)
    try {
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction SilentlyContinue
        if ($cim) { return [string]$cim.CommandLine }
    } catch {}
    return ""
}

function Stop-VerifiedProcess {
    param(
        [int]$ProcessId,
        [string]$Pattern,
        [string]$Label
    )
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $proc) {
        return $false
    }
    $cmd = Get-ProcessCommandLine -ProcessId $ProcessId
    if ($cmd -notmatch $Pattern) {
        Write-Host "Skipping $Label PID $ProcessId ($($proc.ProcessName)): command line does not match SSD-Monitor." -ForegroundColor Yellow
        return $false
    }

    # Attempt graceful termination first, then force if still alive after 5s
    $null = & taskkill /PID $ProcessId /T 2>$null
    $deadline = (Get-Date).AddSeconds(5)
    while ((Get-Date) -lt $deadline) {
        if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
            Write-Host "Stopped $Label (PID $ProcessId) gracefully." -ForegroundColor Green
            return $true
        }
        Start-Sleep -Milliseconds 250
    }

    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped $Label (PID $ProcessId)." -ForegroundColor Green
    return $true
}

$stoppedAny = $false

if (Test-Path $PidFile) {
    $info = Get-Content $PidFile | ConvertFrom-Json
    if ($info -and $info.frontend_pid) {
        if (Stop-VerifiedProcess -ProcessId ([int]$info.frontend_pid) -Pattern "vite|SSD-Monitor\\frontend|npm" -Label "frontend") {
            $stoppedAny = $true
        }
    }
    if ($info -and $info.backend_pid) {
        if (Stop-VerifiedProcess -ProcessId ([int]$info.backend_pid) -Pattern "backend\.app:app|main\.py" -Label "backend") {
            $stoppedAny = $true
        }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

# Verified fallback: only stop processes listening on 127.0.0.1:8000 whose CommandLine matches SSD-Monitor
$conns = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort $BackendPort -State Listen -ErrorAction SilentlyContinue
foreach ($conn in $conns) {
    if ($conn.OwningProcess -and $conn.OwningProcess -gt 0) {
        if (Stop-VerifiedProcess -ProcessId ([int]$conn.OwningProcess) -Pattern "backend\.app:app|main\.py" -Label "backend listener") {
            $stoppedAny = $true
        }
    }
}

if (-not $stoppedAny) {
    Write-Host "No running SSD-Monitor process found." -ForegroundColor Yellow
}
exit 0
