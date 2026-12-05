"""Read-only SMART / StorageReliabilityCounter monitoring with NULL vs 0 distinction and USB backoff."""

from __future__ import annotations

import logging
import time
from typing import Any

from core.database import DatabaseManager
from utils.device_mapping import resolve_hardware_uid
from utils.helpers import safe_int, utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.smart_monitor")

_SMART_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$parts = @(Get-Partition | Where-Object { $_.DriveLetter } | Select-Object DiskNumber, DriveLetter)
$wmiByIdx = @{}
Get-CimInstance Win32_DiskDrive | ForEach-Object { $wmiByIdx[[string]$_.Index] = $_.PNPDeviceID }
$out = @(Get-PhysicalDisk | ForEach-Object {
    $pd = $_
    $dl = @($parts | Where-Object { $_.DiskNumber -eq [int]$pd.DeviceId } | Select-Object -ExpandProperty DriveLetter)
    $pnpId = $wmiByIdx[[string]$pd.DeviceId]
    try {
        $rel = $pd | Get-StorageReliabilityCounter -ErrorAction Stop
        if ($null -eq $rel) {
            [PSCustomObject]@{
                DeviceId = $pd.DeviceId
                FriendlyName = $pd.FriendlyName
                SerialNumber = $pd.SerialNumber
                PNPDeviceID = $pnpId
                BusType = $pd.BusType
                Size = $pd.Size
                DriveLetters = $dl
                QueryState = 'UNSUPPORTED'
                Error = 'No StorageReliabilityCounter returned'
            }
        } else {
            [PSCustomObject]@{
                DeviceId = $pd.DeviceId
                FriendlyName = $pd.FriendlyName
                SerialNumber = $pd.SerialNumber
                PNPDeviceID = $pnpId
                BusType = $pd.BusType
                Size = $pd.Size
                DriveLetters = $dl
                QueryState = 'AVAILABLE'
                Temperature = $rel.Temperature
                TemperatureMax = $rel.TemperatureMax
                Wear = $rel.Wear
                ReadErrorsTotal = $rel.ReadErrorsTotal
                ReadErrorsCorrected = $rel.ReadErrorsCorrected
                ReadErrorsUncorrected = $rel.ReadErrorsUncorrected
                WriteErrorsTotal = $rel.WriteErrorsTotal
                WriteErrorsCorrected = $rel.WriteErrorsCorrected
                WriteErrorsUncorrected = $rel.WriteErrorsUncorrected
                PowerOnHours = $rel.PowerOnHours
                StartStopCycleCount = $rel.StartStopCycleCount
                ReadLatencyMax = $rel.ReadLatencyMax
                WriteLatencyMax = $rel.WriteLatencyMax
            }
        }
    } catch {
        $msg = $_.Exception.Message
        $state = if ($msg -match 'Not supported|NotSupported|not support') { 'UNSUPPORTED' } else { 'QUERY_FAILED' }
        [PSCustomObject]@{
            DeviceId = $pd.DeviceId
            FriendlyName = $pd.FriendlyName
            SerialNumber = $pd.SerialNumber
            PNPDeviceID = $pnpId
            BusType = $pd.BusType
            Size = $pd.Size
            DriveLetters = $dl
            QueryState = $state
            Error = $msg
        }
    }
})
$out | ConvertTo-Json -Depth 4 -Compress
"""

_SMART_FIELDS = (
    "Temperature",
    "TemperatureMax",
    "Wear",
    "ReadErrorsTotal",
    "ReadErrorsCorrected",
    "ReadErrorsUncorrected",
    "WriteErrorsTotal",
    "WriteErrorsCorrected",
    "WriteErrorsUncorrected",
    "PowerOnHours",
    "StartStopCycleCount",
    "ReadLatencyMax",
    "WriteLatencyMax",
)


def _as_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


class SMARTMonitor:
    """Polls StorageReliabilityCounter while distinguishing NULL, 0, UNSUPPORTED, and QUERY_FAILED."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        base_backoff_sec: int = 300,
        max_backoff_sec: int = 3600,
    ) -> None:
        self.db = db
        self.base_backoff_sec = base_backoff_sec
        self.max_backoff_sec = max_backoff_sec
        # hardware_uid -> {"failures": int, "next_retry_mono": float}
        self._backoff: dict[str, dict[str, Any]] = {}

    def _is_backed_off(self, hardware_uid: str) -> bool:
        state = self._backoff.get(hardware_uid)
        if not state:
            return False
        return time.monotonic() < float(state.get("next_retry_mono", 0.0))

    def _record_failure(self, hardware_uid: str, bus_type: str) -> None:
        if bus_type.upper() != "USB":
            return
        state = self._backoff.get(hardware_uid, {"failures": 0, "next_retry_mono": 0.0})
        failures = int(state["failures"]) + 1
        delay = min(self.base_backoff_sec * (2 ** (failures - 1)), self.max_backoff_sec)
        self._backoff[hardware_uid] = {
            "failures": failures,
            "next_retry_mono": time.monotonic() + delay,
        }
        logger.warning("SMART backoff for USB device %s: %ds (failure #%d)", hardware_uid, delay, failures)

    def _reset_backoff(self, hardware_uid: str) -> None:
        self._backoff.pop(hardware_uid, None)

    def poll(self) -> dict[str, Any]:
        """Query SMART counters for all physical disks, respecting USB failure backoff."""
        now = utc_now_iso()
        res = run_powershell(_SMART_PS, timeout=20, parse_json=True)
        if not res.ok:
            err = res.error or res.stderr or "SMART PowerShell query failed"
            logger.error("SMARTMonitor poll failed: %s", err)
            if self.db is not None:
                self.db.log_app_error("SMARTMonitor", err)
            return {"ok": False, "timestamp_utc": now, "error": err, "snapshots": []}

        snapshots: list[dict[str, Any]] = []
        for item in _as_list(res.data):
            disk_num = safe_int(item.get("DeviceId"))
            model = str(item.get("FriendlyName") or "").strip()
            serial = str(item.get("SerialNumber") or "").strip()
            bus_type = str(item.get("BusType") or "Unknown")
            size_bytes = safe_int(item.get("Size"))
            raw_letters = item.get("DriveLetters") or []
            if isinstance(raw_letters, str):
                raw_letters = [raw_letters]
            drive_letters = [str(x).strip().rstrip(":").upper() for x in raw_letters if x]

            hardware_uid, _ = resolve_hardware_uid(
                {
                    "serial_number": serial,
                    "pnp_device_id": item.get("PNPDeviceID") or "",
                    "model": model,
                    "bus_type": bus_type,
                    "size_bytes": size_bytes,
                    "disk_number": disk_num,
                }
            )
            if self.db is not None and disk_num is not None:
                for known in self.db.get_devices():
                    if safe_int(known.get("disk_number")) == disk_num:
                        hardware_uid = str(known["hardware_uid"])
                        break

            if self._is_backed_off(hardware_uid):
                snapshots.append(
                    {
                        "timestamp_utc": now,
                        "hardware_uid": hardware_uid,
                        "disk_number": disk_num,
                        "drive_letter": drive_letters[0] if drive_letters else None,
                        "query_state": "BACKED_OFF",
                        "query_status": "BACKED_OFF",
                        "error": "Skipped due to repeated USB SMART failure backoff",
                    }
                )
                continue

            query_state = str(item.get("QueryState") or "QUERY_FAILED")
            if query_state == "AVAILABLE":
                self._reset_backoff(hardware_uid)
            else:
                self._record_failure(hardware_uid, bus_type)

            # Preserve exact None (NOT AVAILABLE) vs 0!
            metrics: dict[str, int | None] = {}
            field_states: dict[str, str] = {}
            for field in _SMART_FIELDS:
                raw_val = item.get(field)
                if query_state != "AVAILABLE":
                    metrics[field] = None
                    field_states[field] = query_state
                elif raw_val is None:
                    metrics[field] = None
                    field_states[field] = "NOT AVAILABLE"
                else:
                    parsed = safe_int(raw_val)
                    metrics[field] = parsed
                    field_states[field] = "AVAILABLE" if parsed is not None else "NOT AVAILABLE"

            snap = {
                "timestamp_utc": now,
                "hardware_uid": hardware_uid,
                "disk_number": disk_num,
                "drive_letter": drive_letters[0] if drive_letters else None,
                "friendly_name": model,
                "bus_type": bus_type,
                "query_state": query_state,
                "query_status": query_state,
                "temperature_c": metrics["Temperature"],
                "temperature_max_c": metrics["TemperatureMax"],
                "wear_pct": metrics["Wear"],
                "read_errors_total": metrics["ReadErrorsTotal"],
                "read_errors_corrected": metrics["ReadErrorsCorrected"],
                "read_errors_uncorrected": metrics["ReadErrorsUncorrected"],
                "write_errors_total": metrics["WriteErrorsTotal"],
                "write_errors_corrected": metrics["WriteErrorsCorrected"],
                "write_errors_uncorrected": metrics["WriteErrorsUncorrected"],
                "power_on_hours": metrics["PowerOnHours"],
                "start_stop_cycles": metrics["StartStopCycleCount"],
                "read_latency_max_ms": metrics["ReadLatencyMax"],
                "write_latency_max_ms": metrics["WriteLatencyMax"],
                "field_states": field_states,
                "error": item.get("Error"),
            }
            snapshots.append(snap)

            if self.db is not None:
                try:
                    self.db.insert_smart_snapshot(snap)
                except Exception as exc:
                    logger.error("Failed to insert SMART snapshot for %s: %s", hardware_uid, exc)

        return {"ok": True, "timestamp_utc": now, "snapshots": snapshots}
