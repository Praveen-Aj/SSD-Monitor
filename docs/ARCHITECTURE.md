# SSD-Monitor Architecture

## Overview

SSD-Monitor is a read-only Windows 11 storage health, reliability, and event-correlation web application built with:
- **Backend**: Python 3.12 + FastAPI + Uvicorn + Pydantic v2 + SQLite (WAL mode)
- **Frontend**: React 19 + TypeScript + Vite + Tailwind CSS + `@phosphor-icons/react`

It continuously monitors internal and external drives (`C:`, `E:`, `F:`) while strictly never writing to `E:` or `F:`, never running destructive repair tools (`chkdsk /f`, `diskpart`), and never falsely attributing unverified bus-level resets to a specific drive.

---

## Layered Architecture

```
+-------------------------------------------------------------------+
|             Frontend Web UI (React + TypeScript + Vite)           |
|  Overview | Drive Diagnostics | Event Explorer | Alerts | Reports |
+---------------------------------+---------------------------------+
                                  ^  HTTP /api/v1/* (JSON)
+---------------------------------+---------------------------------+
|                    FastAPI Backend (127.0.0.1:8000)               |
|  system | drives | telemetry | events | alerts | reports | settings|
|  + Lifespan managing MonitoringService & SchedulerService         |
|  + Static serving of frontend/dist in production mode             |
+---------------------------------+---------------------------------+
                                  |
+---------------------------------+---------------------------------+
|                    Core Analysis & Reporting                      |
|  HealthAnalyzer (5-dimension) | AlertManager | ReportGenerator    |
+---------------------------------+---------------------------------+
                                  |
+---------------------------------+---------------------------------+
|                      Monitoring Workers                           |
|  DeviceManager | DiskMonitor | EventMonitor (+CorrelationEngine)  |
|  USBMonitor    | SMARTMonitor | FilesystemMonitor                 |
+---------------------------------+---------------------------------+
                                  |
+---------------------------------+---------------------------------+
|                 Persistence & Utilities                           |
|  DatabaseManager (SQLite WAL + schema_migrations)                 |
|  powershell.py | device_mapping.py | logger.py | helpers.py       |
+-------------------------------------------------------------------+
```

---

## Persistent Hardware Identity

Windows `DiskNumber` (e.g., `Disk 1`, `Disk 2`) and drive letters (`E:`, `F:`) can change across USB re-enumeration or reboot. `utils/device_mapping.py` resolves a persistent `hardware_uid` using a 3-tier hierarchy:

1. **HIGH confidence (`SERIAL:<serial>`)**: Validated non-zero hardware serial number (explicitly rejecting `0000000000000000`, `0000_0000_0000_0000`, `N/A`, `Unknown`).
2. **MEDIUM confidence (`PNP:<pnp_id>`)**: USB/PnP device instance ID (e.g., `USB\VID_0BDA&PID_9201\MSFT30012345679017`).
3. **LOW confidence (`COMP:<sha256_16>`)**: Composite fingerprint of `model | bus_type | size_bytes`.

---

## Event Correlation Precedence

`EventCorrelationEngine` in `core/event_monitor.py` correlates Windows Event Log entries without guessing:

1. **Tier 1**: Device instance ID / USB VID+PID token in event message.
2. **Tier 2**: PnP device path (`\\?\scsi#disk...`).
3. **Tier 3**: Disk number (`\Device\HarddiskN`, `Disk N`) or volume letter (`C:`, `E:`, `F:`).
4. **Tier 4**: USB parent instance ID.
5. **Tier 5**: Independently verified RAID port mapping only.

If an event (such as `UASPStor` Event ID `129` on `\Device\RaidPort4` or `\Device\RaidPort9`) lacks an unambiguous device reference while multiple USB drives are present, it is classified as `POSSIBLE DEVICE CORRELATION` or `UNMAPPED STORAGE EVENT` with `hardware_uid = None` and `drive_letter = None`.

---

## 5-Dimension Health Model

`HealthAnalyzer` evaluates each drive independently across 5 dimensions:

1. **Hardware Health**: Windows `HealthStatus`, Disk Event ID `7` (bad blocks), SMART temperature, wear, and error counters.
2. **Storage Communication Reliability**: `UASPStor` / `StorPort` Event `129` resets, Disk Event `11`/`15`/`51`/`153`/`157`, USB unexpected removals/re-enumerations.
3. **Filesystem Status**: Volume `HealthStatus`, `Ntfs` / `Microsoft-Windows-Ntfs` Event IDs `50`, `55`, `98`, `140`.
4. **Capacity**: Free-space percentage against configurable warning (`20%`) and critical (`10%`) thresholds.
5. **Monitoring-Data Completeness**: Presence of live connection, volume telemetry, SMART counters, temperature sensor, and unique serial.

---

## Threading & Lifecycle Isolation

- `MonitoringService` runs 7 independent daemon worker threads (`availability`, `disk`, `events`, `filesystem`, `smart`, `usb`, `health_eval`) started inside the FastAPI `lifespan` context manager.
- Repeated identical consecutive worker errors are deduplicated in logs (`ERROR` once, `DEBUG` thereafter) while `error_count` and `last_error` are exposed via `/api/v1/system/workers`.
- Monitoring continues uninterrupted whether zero, one, or multiple browser tabs are open.
