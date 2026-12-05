<#
.SYNOPSIS
Safely stop SSD-Monitor FastAPI backend (and Vite dev server if running).
Verifies process identity via CommandLine before terminating any process so unrelated
Python/Uvicorn/Node processes are never terminated.
#>
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $RootDir "data\ssd_monitor.pid"
$BackendPort = 8000
$BackendPattern = "backend\.app:app|main\.py"
$FrontendPattern = "vite|SSD-Monitor\\frontend|npm"

function Get-ProcessCommandLine {
    param([int]$ProcessId)
    try {
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction Stop
        if ($cim) { return [string]$cim.CommandLine }
    } catch {
        return $null
    }
    return $null
}

function Get-ListeningConnections {
    param([int]$Port)
    try {
        $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop
        if ($conns) {
            return @($conns | Where-Object { $_.OwningProcess -and $_.OwningProcess -gt 0 })
        }
    } catch {
        # Get-NetTCPConnection throws when no matching TCP connections exist
    }
    return @()
}

$script:AccessDeniedOnListener = $false
$script:StopFailed = $false

function Stop-VerifiedProcess {
    param(
        [int]$ProcessId,
        [string]$Pattern,
        [string]$Label,
        [switch]$IsListener
    )
    $proc = $null
    try {
        $proc = Get-Process -Id $ProcessId -ErrorAction Stop
    } catch {
        return $false
    }

    $cmd = Get-ProcessCommandLine -ProcessId $ProcessId
    if ([string]::IsNullOrWhiteSpace($cmd)) {
        if ($IsListener -or ($proc.ProcessName -match "^python")) {
            $script:AccessDeniedOnListener = $true
            Write-Host "ERROR: Process PID $ProcessId ($($proc.ProcessName)) is using port $BackendPort or appears to be Python, but its CommandLine is inaccessible (likely running elevated). Re-run stop_ssd_monitor.ps1 as Administrator." -ForegroundColor Red
        } else {
            Write-Host "Skipping $Label PID $ProcessId ($($proc.ProcessName)): command line is unavailable." -ForegroundColor Yellow
        }
        return $false
    }

    if ($cmd -notmatch $Pattern) {
        Write-Host "Skipping $Label PID $ProcessId ($($proc.ProcessName)): command line does not match SSD-Monitor." -ForegroundColor Yellow
        return $false
    }

    # Attempt graceful termination first, then force if still alive after 5s
    try {
        $null = & taskkill /PID $ProcessId /T 2>$null
    } catch {}

    $deadline = (Get-Date).AddSeconds(5)
    while ((Get-Date) -lt $deadline) {
        try {
            $null = Get-Process -Id $ProcessId -ErrorAction Stop
            Start-Sleep -Milliseconds 250
        } catch {
            Write-Host "Stopped $Label (PID $ProcessId) gracefully." -ForegroundColor Green
            return $true
        }
    }

    try {
        Stop-Process -Id $ProcessId -Force -ErrorAction Stop
        Start-Sleep -Milliseconds 250
    } catch {
        $script:StopFailed = $true
        Write-Host "ERROR: Failed to terminate $Label (PID $ProcessId): $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }

    try {
        $null = Get-Process -Id $ProcessId -ErrorAction Stop
        $script:StopFailed = $true
        Write-Host "ERROR: $Label (PID $ProcessId) is still running after force stop." -ForegroundColor Red
        return $false
    } catch {
        Write-Host "Stopped $Label (PID $ProcessId)." -ForegroundColor Green
        return $true
    }
}

$stoppedAny = $false
$attemptedPids = @{}

if (Test-Path $PidFile) {
    $rawPid = ""
    try {
        $rawPid = (Get-Content -Path $PidFile -Raw -ErrorAction Stop).Trim()
    } catch {
        Write-Host "WARNING: Could not read PID file ${PidFile}: $($_.Exception.Message)" -ForegroundColor Yellow
    }

    if ($rawPid) {
        $parsedJson = $null
        try {
            $parsedJson = $rawPid | ConvertFrom-Json -ErrorAction Stop
        } catch {
            $parsedJson = $null
        }

        if ($parsedJson -is [int] -or $parsedJson -is [long] -or ($rawPid -match '^\d+$')) {
            $plainPid = [int]$rawPid
            $attemptedPids[$plainPid] = $true
            if (Stop-VerifiedProcess -ProcessId $plainPid -Pattern $BackendPattern -Label "backend") {
                $stoppedAny = $true
            }
        } elseif ($parsedJson) {
            $pidEntries = @(
                @{ Key = "frontend_pid"; Pattern = $FrontendPattern; Label = "frontend" },
                @{ Key = "backend_pid";  Pattern = $BackendPattern;  Label = "backend" },
                @{ Key = "launcher_pid"; Pattern = $BackendPattern;  Label = "launcher" }
            )
            foreach ($entry in $pidEntries) {
                $val = $parsedJson.($entry.Key)
                if ($val -and ([int]$val -gt 0)) {
                    $targetPid = [int]$val
                    if (-not $attemptedPids.ContainsKey($targetPid)) {
                        $attemptedPids[$targetPid] = $true
                        if (Stop-VerifiedProcess -ProcessId $targetPid -Pattern $entry.Pattern -Label $entry.Label) {
                            $stoppedAny = $true
                        }
                    }
                }
            }
        }
    }
}

# Verified fallback: inspect all listeners on $BackendPort across all local addresses
$conns = Get-ListeningConnections -Port $BackendPort
foreach ($conn in $conns) {
    $ownerPid = [int]$conn.OwningProcess
    if (-not $attemptedPids.ContainsKey($ownerPid)) {
        $attemptedPids[$ownerPid] = $true
        if (Stop-VerifiedProcess -ProcessId $ownerPid -Pattern $BackendPattern -Label "backend listener" -IsListener) {
            $stoppedAny = $true
        }
    }
}

# Verify port $BackendPort is no longer listening (brief wait for socket release)
$portDeadline = (Get-Date).AddSeconds(2)
$remainingConns = @()
do {
    $remainingConns = Get-ListeningConnections -Port $BackendPort
    if ($remainingConns.Count -eq 0) { break }
    Start-Sleep -Milliseconds 200
} while ((Get-Date) -lt $portDeadline)

if ($remainingConns.Count -gt 0) {
    $owners = ($remainingConns | ForEach-Object { $_.OwningProcess } | Select-Object -Unique) -join ", "
    if (-not $script:AccessDeniedOnListener) {
        Write-Host "ERROR: Port $BackendPort is still listening (PID(s): $owners). SSD-Monitor was not cleanly stopped." -ForegroundColor Red
    }
    exit 1
}

if ($script:StopFailed -or $script:AccessDeniedOnListener) {
    exit 1
}

if (Test-Path $PidFile) {
    try {
        Remove-Item $PidFile -Force -ErrorAction Stop
    } catch {
        Write-Host "WARNING: Stopped SSD-Monitor, but failed to remove PID file ${PidFile}: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}

if (-not $stoppedAny) {
    Write-Host "No running SSD-Monitor process found." -ForegroundColor Yellow
}
exit 0
