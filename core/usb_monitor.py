"""USB storage arrival, removal, unexpected disappearance, re-enumeration, and UASPStor reset tracking."""

from __future__ import annotations

import logging
from typing import Any

from core.database import DatabaseManager
from core.device_manager import extract_vid_pid
from utils.helpers import utc_now_iso
from utils.powershell import run_powershell

logger = logging.getLogger("ssd_monitor.usb_monitor")

_USB_POLL_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
$pnp = @(Get-PnpDevice -Class DiskDrive,USB -ErrorAction SilentlyContinue | Where-Object {
    $_.InstanceId -match 'USB|USBSTOR|VEN_CABLET' -or $_.FriendlyName -match 'USB|Mass Storage|UASP|SSD|Hard Disk'
} | ForEach-Object {
    $parent = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_Parent' -ErrorAction SilentlyContinue).Data
    [PSCustomObject]@{
        InstanceId = $_.InstanceId
        FriendlyName = $_.FriendlyName
        Status = $_.Status
        Class = $_.Class
        Present = [bool]$_.Present
        ParentId = $parent
    }
})
$pnp | ConvertTo-Json -Depth 3 -Compress
"""


def _as_list(val: Any) -> list[dict[str, Any]]:
    if val is None:
        return []
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(val, dict):
        return [val]
    return []


class USBMonitor:
    """Tracks USB device arrival, removal, unexpected disappearance, re-enumeration, and UASPStor resets."""

    def __init__(
        self,
        db: DatabaseManager | None = None,
        target_drives: list[str] | None = None,
    ) -> None:
        self.db = db
        self.target_drives = [d.upper().rstrip(":") for d in (target_drives or ["E", "F"])]
        self._known_devices: dict[str, dict[str, Any]] = {}
        self._initialized = False

    def poll(
        self,
        inventory_devices: list[dict[str, Any]] | None = None,
        recent_events: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Poll USB storage PnP state and detect topology changes and UASPStor resets."""
        now = utc_now_iso()
        res = run_powershell(_USB_POLL_PS, timeout=15, parse_json=True)
        if not res.ok:
            err = res.error or res.stderr or "USB PnP query failed"
            logger.error("USBMonitor poll failed: %s", err)
            if self.db is not None:
                self.db.log_app_error("USBMonitor", err)
            return {"ok": False, "timestamp_utc": now, "error": err, "usb_events": [], "connected_count": 0}

        raw_pnp = _as_list(res.data)
        inv_by_pnp = {
            str(d.get("pnp_device_id") or "").upper(): d
            for d in (inventory_devices or [])
            if d.get("pnp_device_id")
        }
        inv_by_parent = {
            str(d.get("usb_parent_id") or "").upper(): d
            for d in (inventory_devices or [])
            if d.get("usb_parent_id")
        }

        current: dict[str, dict[str, Any]] = {}
        for item in raw_pnp:
            inst_id = str(item.get("InstanceId") or "").strip()
            if not inst_id:
                continue
            key = inst_id.upper()
            present = bool(item.get("Present"))
            if not present:
                continue

            parent_id = str(item.get("ParentId") or "")
            vid, pid = extract_vid_pid(inst_id)
            if not vid:
                vid, pid = extract_vid_pid(parent_id)

            matched_dev = inv_by_pnp.get(key) or inv_by_parent.get(key) or inv_by_parent.get(parent_id.upper())
            drive_letters = matched_dev.get("drive_letters", []) if matched_dev else []
            hardware_uid = matched_dev.get("hardware_uid") if matched_dev else inst_id

            current[key] = {
                "instance_id": inst_id,
                "hardware_uid": hardware_uid,
                "friendly_name": item.get("FriendlyName") or "",
                "status": item.get("Status") or "Unknown",
                "device_class": item.get("Class") or "",
                "parent_id": parent_id,
                "vid": vid,
                "pid": pid,
                "drive_letters": drive_letters,
                "present": True,
                "last_seen_utc": now,
            }

        usb_events: list[dict[str, Any]] = []

        if not self._initialized:
            self._known_devices = dict(current)
            self._initialized = True
        else:
            # Arrivals & re-enumerations
            for key, dev in current.items():
                prev = self._known_devices.get(key)
                if prev is None:
                    # Check if same hardware_uid was previously seen under a different instance/port
                    re_enum = any(
                        p.get("hardware_uid") == dev["hardware_uid"] and not p.get("present", True)
                        for p in self._known_devices.values()
                    )
                    ev_type = "RE_ENUMERATION" if re_enum else "ARRIVAL"
                    usb_events.append(self._make_usb_event(now, ev_type, dev, "USB storage device detected"))
                elif not prev.get("present", True):
                    usb_events.append(
                        self._make_usb_event(now, "RE_ENUMERATION", dev, "USB storage device re-appeared")
                    )

            # Disappearances
            for key, prev in self._known_devices.items():
                if key not in current and prev.get("present", True):
                    had_target = any(dl in self.target_drives for dl in prev.get("drive_letters", []))
                    ev_type = "UNEXPECTED_DISAPPEARANCE" if had_target else "REMOVAL"
                    details = (
                        f"Target drive(s) {','.join(prev.get('drive_letters', []))} disappeared unexpectedly"
                        if had_target
                        else "USB storage device removed"
                    )
                    prev_copy = dict(prev)
                    prev_copy["present"] = False
                    self._known_devices[key] = prev_copy
                    usb_events.append(self._make_usb_event(now, ev_type, prev_copy, details))

            for key, dev in current.items():
                self._known_devices[key] = dev

        # Record UASPStor 129 resets from recent correlated events
        for ev in (recent_events or []):
            if str(ev.get("provider") or "").lower() == "uaspstor" and ev.get("event_id") == 129:
                usb_events.append(
                    {
                        "timestamp_utc": ev.get("time_created_utc") or now,
                        "event_type": "UASPSTOR_RESET",
                        "hardware_uid": ev.get("hardware_uid"),
                        "pnp_device_id": None,
                        "instance_id": None,
                        "drive_letter": ev.get("drive_letter"),
                        "vid": None,
                        "pid": None,
                        "unexpected_removal": False,
                        "description": f"UASPStor Event 129 ({ev.get('correlation_status', 'UNMAPPED')})",
                        "details": {"correlation_reason": ev.get("correlation_reason")},
                    }
                )

        if self.db is not None:
            for uev in usb_events:
                try:
                    self.db.insert_usb_event(uev)
                except Exception as exc:
                    logger.error("Failed to insert USB event: %s", exc)

        return {
            "ok": True,
            "timestamp_utc": now,
            "usb_events": usb_events,
            "connected_count": len(current),
            "connected_devices": list(current.values()),
        }

    @staticmethod
    def _make_usb_event(
        timestamp_utc: str,
        event_type: str,
        dev: dict[str, Any],
        details: str,
    ) -> dict[str, Any]:
        letters = dev.get("drive_letters") or []
        return {
            "timestamp_utc": timestamp_utc,
            "event_type": event_type,
            "hardware_uid": dev.get("hardware_uid"),
            "pnp_device_id": dev.get("instance_id"),
            "instance_id": dev.get("instance_id"),
            "drive_letter": letters[0] if letters else None,
            "vid": dev.get("vid"),
            "pid": dev.get("pid"),
            "unexpected_removal": event_type == "UNEXPECTED_DISAPPEARANCE",
            "description": details,
            "details": {"parent_id": dev.get("parent_id"), "status": dev.get("status")},
        }
