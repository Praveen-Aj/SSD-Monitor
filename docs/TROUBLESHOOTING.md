# Troubleshooting Guide

## Windows Event Log Provider Errors (Exit Code 1)

### Symptom
Querying Windows Event Logs with `Get-WinEvent -FilterHashtable @{ProviderName='StorPort'}` or `ProviderName='Kernel-PnP'` fails with:
- Exit code `1`
- Error: `No events were found that match the specified selection criteria` or `The specified provider name is invalid`

### Root Cause
On Windows 11 systems without certain legacy or specific storage miniport registrations, the exact provider names `StorPort` and `Kernel-PnP` are **not registered** in the Windows Event Log provider catalog. Instead, storage and PnP events are emitted under:
- `disk` (Disk class driver events: 7, 11, 15, 51, 153, 157)
- `UASPStor` (USB Attached SCSI Protocol events: 129)
- `Ntfs` and `Microsoft-Windows-Ntfs` (Filesystem events: 50, 55, 98, 140)
- `storahci` / `stornvme` (Controller-specific events, if present)
- `Microsoft-Windows-Kernel-PnP` (PnP device arrival/removal)

### Resolution in SSD-Monitor
`core/event_monitor.py` queries `Get-WinEvent -ListProvider *` (or validates each provider before querying) and skips unregistered providers gracefully without treating missing optional providers as fatal errors.

---

## External Drive Disconnection & Re-enumeration

### Symptom
`E:` (Foxin FX 512 Pro) or `F:` (External 1 TB) temporarily disappears or re-appears with a different Windows `DiskNumber` or drive letter.

### Resolution
SSD-Monitor identifies drives by a persistent `hardware_uid` (`SERIAL:<serial>`, `PNP:<usb_pnp_id>`, or `COMP:<hash>`) rather than volatile `DiskNumber` or drive letter. When a drive disconnects, its status transitions to `DISCONNECTED` while historical snapshots, SMART data, and alerts remain intact.

---

## SMART Telemetry Shows `N/A`

### Symptom
Temperature, wear percentage, or error counters display `N/A` for USB-attached SSDs (such as `F:` behind a USB-to-SATA/NVMe bridge).

### Root Cause
Many USB-to-SATA/NVMe bridge chips do not pass through `MSStorageDriver_FailurePredictData` or `Get-StorageReliabilityCounter` telemetry, or return `NULL` for unsupported counters.

### Resolution
SSD-Monitor strictly distinguishes `NULL` (unavailable) from `0` (zero errors). Missing metrics are stored as SQL `NULL` and rendered as `N/A` in the UI and reports.

---

## SQLite Database Lock or Corruption

### Recovery
1. Stop all running `SSD-Monitor` instances.
2. Check database integrity:
   ```powershell
   python -c "from core.database import DatabaseManager; db = DatabaseManager('data/ssd_monitor.db'); print(db.verify_integrity())"
   ```
3. If integrity fails, restore the most recent consistent backup from `backups/ssd_monitor_backup_*.db` by copying it over `data/ssd_monitor.db`.

---

## Single Instance Lock

If the application refuses to start with a single-instance lock message, ensure no background `--headless` or UI process is already running (`Get-Process python*`).
