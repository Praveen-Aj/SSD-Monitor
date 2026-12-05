"""Windows Event Log storage monitoring and strict EventCorrelationEngine."""

from __future__ import annotations

import logging
import re
from typing import Any

from core.database import DatabaseManager
from utils.helpers import safe_int, utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.event_monitor")

# Candidate providers and their monitored Event IDs.
# Note: 'StorPort' and 'Kernel-PnP' are NOT registered on many Windows 11 hosts;
# we verify provider registration before querying so Get-WinEvent never fails with exit code 1.
PROVIDER_EVENT_IDS: dict[str, list[int]] = {
    "disk": [7, 11, 15, 51, 153, 157],
    "UASPStor": [129],
    "StorPort": [129],
    "Microsoft-Windows-StorPort": [129],
    "Ntfs": [50, 55, 98, 140],
    "Microsoft-Windows-Ntfs": [50, 55, 98, 140],
    "storahci": [129, 153],
    "stornvme": [11, 129],
    "Microsoft-Windows-Kernel-PnP": [219, 400, 410, 420],
}

_DISK_NUM_RE = re.compile(r"(?:\\Device\\Harddisk|Disk\s+)(\d+)", re.IGNORECASE)
_DRIVE_LETTER_RE = re.compile(r"\b([A-Z]):(?:\\|(?![A-Za-z0-9]))", re.IGNORECASE)
_USB_VID_PID_RE = re.compile(r"(USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4}[^\s\"'<>]*)", re.IGNORECASE)
_SCSI_DISK_PATH_RE = re.compile(r"(\\\\\?\\scsi#disk[^\s\"'<>]+|SCSI\\DISK[^\s\"'<>]+)", re.IGNORECASE)
_RAID_PORT_RE = re.compile(r"(?:\\Device\\)?(RaidPort\d+)", re.IGNORECASE)


def _as_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


class EventCorrelationEngine:
    """Correlates Windows storage events to known devices using strict 5-tier precedence.

    Tier 1: Device instance ID
    Tier 2: PnP device path
    Tier 3: Disk number / volume letter
    Tier 4: USB parent
    Tier 5: Verified RAID port ONLY if independently established and unambiguous

    Never falsely blames E: when an event only mentions RaidPort4/RaidPort9 across shared UASPStor devices.
    """

    def __init__(self, verified_raid_ports: dict[str, str] | None = None) -> None:
        # Optional map of RaidPortN -> hardware_uid ONLY when independently verified
        self.verified_raid_ports: dict[str, str] = {
            k.lower(): v for k, v in (verified_raid_ports or {}).items()
        }

    def correlate(
        self,
        event: dict[str, Any],
        devices: list[dict[str, Any]],
        volumes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Return correlation metadata for a single Windows event."""
        msg = str(event.get("message") or "")
        msg_upper = msg.upper()
        provider = str(event.get("provider") or "")

        # Tier 1: Device instance ID
        for dev in devices:
            pnp_id = str(dev.get("pnp_device_id") or "").strip()
            if pnp_id and pnp_id.upper() in msg_upper:
                return self._matched(dev, 1, "CONFIRMED", f"Matched PnP instance ID {pnp_id}")

        vid_match = _USB_VID_PID_RE.search(msg)
        if vid_match:
            token = vid_match.group(1).upper()
            for dev in devices:
                pnp_id = str(dev.get("pnp_device_id") or "").upper()
                parent_id = str(dev.get("usb_parent_id") or "").upper()
                if token in pnp_id or token in parent_id:
                    return self._matched(dev, 1, "CONFIRMED", f"Matched USB instance token {token}")

        # Tier 2: PnP device path
        path_match = _SCSI_DISK_PATH_RE.search(msg)
        if path_match:
            token = path_match.group(1).upper()
            for dev in devices:
                dev_path = str(dev.get("device_path") or "").upper()
                pnp_id = str(dev.get("pnp_device_id") or "").upper()
                if (dev_path and token in dev_path) or (pnp_id and token in pnp_id):
                    return self._matched(dev, 2, "CONFIRMED", f"Matched PnP device path {token}")

        # Tier 3: Disk number / volume letter
        disk_match = _DISK_NUM_RE.search(msg)
        if disk_match:
            dnum = safe_int(disk_match.group(1))
            if dnum is not None:
                for dev in devices:
                    if safe_int(dev.get("disk_number")) == dnum:
                        return self._matched(dev, 3, "CONFIRMED", f"Matched Disk {dnum}")

        for m in _DRIVE_LETTER_RE.finditer(msg):
            dl = m.group(1).upper()
            for dev in devices:
                if dl in [x.upper() for x in dev.get("drive_letters", [])]:
                    return self._matched(dev, 3, "CONFIRMED", f"Matched volume letter {dl}:")
            if volumes:
                for vol in volumes:
                    if str(vol.get("drive_letter") or "").upper() == dl:
                        return {
                            "correlation_status": "CONFIRMED",
                            "correlation_tier": 3,
                            "hardware_uid": vol.get("hardware_uid"),
                            "drive_letter": dl,
                            "disk_number": vol.get("disk_number"),
                            "correlation_reason": f"Matched volume letter {dl}:",
                        }

        # Tier 4: USB parent
        for dev in devices:
            parent_id = str(dev.get("usb_parent_id") or "").strip()
            if parent_id and parent_id.upper() in msg_upper:
                return self._matched(dev, 4, "CONFIRMED", f"Matched USB parent {parent_id}")

        # Tier 5: Verified RAID port ONLY if independently established; otherwise never guess
        raid_match = _RAID_PORT_RE.search(msg)
        if raid_match:
            raid_port = raid_match.group(1).lower()
            verified_uid = self.verified_raid_ports.get(raid_port)
            if verified_uid:
                for dev in devices:
                    if dev.get("hardware_uid") == verified_uid:
                        return self._matched(
                            dev,
                            5,
                            "CONFIRMED",
                            f"Matched independently verified {raid_port}",
                        )
            usb_devices = [d for d in devices if str(d.get("bus_type") or "").upper() == "USB"]
            if provider.lower() == "uaspstor" and len(usb_devices) > 1:
                candidate_drives = ",".join(
                    sorted({dl for d in usb_devices for dl in d.get("drive_letters", [])})
                )
                return {
                    "correlation_status": "POSSIBLE DEVICE CORRELATION",
                    "correlation_tier": 0,
                    "hardware_uid": None,
                    "drive_letter": None,
                    "disk_number": None,
                    "correlation_reason": (
                        f"Unverified {raid_match.group(1)} on UASPStor with multiple USB drives "
                        f"({candidate_drives or 'USB'}); cannot attribute without blaming E: falsely"
                    ),
                }
            return {
                "correlation_status": "UNMAPPED STORAGE EVENT",
                "correlation_tier": 0,
                "hardware_uid": None,
                "drive_letter": None,
                "disk_number": None,
                "correlation_reason": f"Unverified {raid_match.group(1)} has no independent device mapping",
            }

        return {
            "correlation_status": "UNMAPPED STORAGE EVENT",
            "correlation_tier": 0,
            "hardware_uid": None,
            "drive_letter": None,
            "disk_number": None,
            "correlation_reason": "No device instance ID, PnP path, disk number, volume, or USB parent in event",
        }

    @staticmethod
    def _matched(
        dev: dict[str, Any],
        tier: int,
        status: str,
        reason: str,
    ) -> dict[str, Any]:
        letters = dev.get("drive_letters") or []
        return {
            "correlation_status": status,
            "correlation_tier": tier,
            "hardware_uid": dev.get("hardware_uid"),
            "drive_letter": letters[0] if letters else None,
            "disk_number": dev.get("disk_number"),
            "correlation_reason": reason,
        }


class EventMonitor:
    """Queries registered Windows storage event providers with DB-persisted RecordId watermarks."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        correlation_engine: EventCorrelationEngine | None = None,
        max_events_per_provider: int = 100,
    ) -> None:
        self.db = db
        self.correlation_engine = correlation_engine or EventCorrelationEngine()
        self.max_events_per_provider = max_events_per_provider
        self._valid_providers: list[str] | None = None
        self._memory_watermarks: dict[str, int] = {}

    def discover_valid_providers(self, force_refresh: bool = False) -> list[str]:
        """Verify which candidate event providers are actually registered on this Windows host."""
        if self._valid_providers is not None and not force_refresh:
            return list(self._valid_providers)

        candidates = list(PROVIDER_EVENT_IDS.keys())
        ps_array = ",".join(f"'{p}'" for p in candidates)
        script = (
            f"$names = @({ps_array}); "
            "$valid = @(); "
            "foreach ($n in $names) { "
            "  try { $null = Get-WinEvent -ListProvider $n -ErrorAction Stop; $valid += $n } catch {} "
            "}; "
            "$valid | ConvertTo-Json -Compress"
        )
        res = run_powershell(script, timeout=15, parse_json=True)
        if not res.ok:
            logger.warning("Failed to probe event providers: %s", res.error or res.stderr)
            return []

        if isinstance(res.data, list):
            valid = [str(x) for x in res.data if x]
        elif isinstance(res.data, str) and res.data:
            valid = [res.data]
        else:
            valid = []

        self._valid_providers = valid
        logger.info("Registered Windows storage event providers: %s", ", ".join(valid) or "none")
        return list(valid)

    def _get_watermark(self, provider: str) -> int:
        if self.db is not None:
            try:
                wm = self.db.get_watermark(provider)
                if wm is not None:
                    return int(wm)
            except Exception as exc:
                logger.error("Failed reading watermark for %s: %s", provider, exc)
        return self._memory_watermarks.get(provider, 0)

    def _set_watermark(self, provider: str, record_id: int) -> None:
        self._memory_watermarks[provider] = record_id
        if self.db is not None:
            try:
                self.db.set_watermark(provider, record_id)
            except Exception as exc:
                logger.error("Failed saving watermark for %s: %s", provider, exc)

    def poll(
        self,
        devices: list[dict[str, Any]] | None = None,
        volumes: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Poll all valid registered providers in a single batched PowerShell call."""
        now = utc_now_iso()
        providers = self.discover_valid_providers()
        if not providers:
            return {"ok": True, "timestamp_utc": now, "events": [], "providers_checked": []}

        dev_list = devices or []
        vol_list = volumes or []
        new_events: list[dict[str, Any]] = []

        provider_specs: list[tuple[str, int, list[int]]] = []
        for provider in providers:
            event_ids = PROVIDER_EVENT_IDS.get(provider, [])
            if not event_ids:
                continue
            provider_specs.append((provider, self._get_watermark(provider), event_ids))

        if not provider_specs:
            return {"ok": True, "timestamp_utc": now, "events": [], "providers_checked": providers}

        ps_specs = []
        for provider, watermark, event_ids in provider_specs:
            ids_str = ",".join(str(i) for i in event_ids)
            ps_specs.append(f"@{{Provider='{provider}';Watermark={int(watermark)};Ids=@({ids_str})}}")

        script = (
            f"$specs = @({','.join(ps_specs)}); "
            "$results = @{}; "
            "foreach ($s in $specs) { "
            "  $p = $s.Provider; "
            "  $wm = [long]$s.Watermark; "
            "  $ids = $s.Ids; "
            "  try { "
            f"    $evts = @(Get-WinEvent -FilterHashtable @{{ProviderName=$p; Id=$ids}} -MaxEvents {self.max_events_per_provider} -ErrorAction Stop "
            "      | Where-Object { $_.RecordId -gt $wm } "
            "      | Sort-Object RecordId "
            "      | Select-Object RecordId, Id, LevelDisplayName, ProviderName, LogName, TimeCreated, Message); "
            "    $results[$p] = @{ ok = $true; events = $evts; error = $null } "
            "  } catch [System.Exception] { "
            "    if ($_.Exception.Message -match 'No events were found') { "
            "      $results[$p] = @{ ok = $true; events = @(); error = $null } "
            "    } else { "
            "      $results[$p] = @{ ok = $false; events = @(); error = $_.Exception.Message } "
            "    } "
            "  } "
            "}; "
            "$results | ConvertTo-Json -Depth 4 -Compress"
        )
        res = run_powershell(script, timeout=30, parse_json=True)
        if not res.ok:
            logger.warning("Batched event query failed: %s", res.error or res.stderr)
            return {
                "ok": True,
                "timestamp_utc": now,
                "events": [],
                "providers_checked": providers,
            }

        payload = res.data if isinstance(res.data, dict) else {}

        for provider, watermark, _ in provider_specs:
            entry = payload.get(provider)
            if isinstance(entry, dict):
                if not entry.get("ok", True):
                    logger.warning(
                        "Event query failed for provider %s: %s",
                        provider,
                        entry.get("error"),
                    )
                    continue
                raw_events = _as_list(entry.get("events"))
            else:
                raw_events = _as_list(entry)

            max_record_id = watermark

            for ev in raw_events:
                rec_id = safe_int(ev.get("RecordId"))
                ev_id = safe_int(ev.get("Id"))
                if rec_id is None or ev_id is None:
                    continue
                if rec_id <= watermark:
                    continue
                if rec_id > max_record_id:
                    max_record_id = rec_id

                event_obj = {
                    "provider": ev.get("ProviderName") or provider,
                    "record_id": rec_id,
                    "event_id": ev_id,
                    "level": ev.get("LevelDisplayName") or "Information",
                    "log_name": ev.get("LogName") or "System",
                    "time_created_utc": str(ev.get("TimeCreated") or now),
                    "message": str(ev.get("Message") or "").strip(),
                    "discovered_utc": now,
                }
                corr = self.correlation_engine.correlate(event_obj, dev_list, vol_list)
                event_obj.update(corr)

                inserted = True
                if self.db is not None:
                    try:
                        inserted = self.db.insert_event(event_obj)
                    except Exception as exc:
                        logger.error("Failed inserting event %s#%s: %s", provider, rec_id, exc)
                if inserted:
                    new_events.append(event_obj)

            if max_record_id > watermark:
                self._set_watermark(provider, max_record_id)

        return {
            "ok": True,
            "timestamp_utc": now,
            "events": new_events,
            "providers_checked": providers,
        }
