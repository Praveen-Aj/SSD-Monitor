<#
.SYNOPSIS
Create a Windows Desktop and/or Start Menu shortcut to launch SSD-Monitor in a dedicated app window.
#>
param(
    [switch]$StartMenuOnly
)

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetScript = Join-Path $RootDir "start_ssd_monitor.ps1"
$WshShell = New-Object -ComObject WScript.Shell

$locations = @(
    (Join-Path ([Environment]::GetFolderPath("Programs")) "SSD-Monitor.lnk")
)
if (-not $StartMenuOnly) {
    $locations += (Join-Path ([Environment]::GetFolderPath("Desktop")) "SSD-Monitor.lnk")
}

foreach ($lnkPath in $locations) {
    $sc = $WshShell.CreateShortcut($lnkPath)
    $sc.TargetPath = "powershell.exe"
    $sc.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$TargetScript`" -App"
    $sc.WorkingDirectory = $RootDir
    $sc.Description = "SSD-Monitor — Storage Health & Reliability"
    $sc.Save()
    Write-Host "Created shortcut: $lnkPath" -ForegroundColor Green
}
