"""Explainable 5-dimension storage health analyzer for SSD Monitor."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


STATUS_HEALTHY = "HEALTHY"
STATUS_GOOD_WITH_WARNINGS = "GOOD WITH WARNINGS"
STATUS_DEGRADED = "DEGRADED"
STATUS_CRITICAL = "CRITICAL"
STATUS_UNKNOWN = "UNKNOWN"

STATUS_SEVERITY: dict[str, int] = {
    STATUS_HEALTHY: 0,
    STATUS_GOOD_WITH_WARNINGS: 1,
    STATUS_UNKNOWN: 2,
    STATUS_DEGRADED: 3,
    STATUS_CRITICAL: 4,
}

DIMENSION_HARDWARE = "Hardware Health"
DIMENSION_COMMUNICATION = "Storage Communication Reliability"
DIMENSION_FILESYSTEM = "Filesystem Status"
DIMENSION_CAPACITY = "Capacity"
DIMENSION_COMPLETENESS = "Monitoring-Data Completeness"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _worst_status(statuses: list[str]) -> str:
    if not statuses:
        return STATUS_UNKNOWN
    return max(statuses, key=lambda s: STATUS_SEVERITY.get(s, 2))


@dataclass
class DimensionResult:
    """Assessment of a single health dimension."""

    name: str
    status: str
    summary: str
    confirmed_facts: list[str] = field(default_factory=list)
    possible_causes: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DriveHealthReport:
    """Complete 5-dimension explainable health report for a drive."""

    hardware_uid: str
    drive_label: str
    overall_status: str
    headline_reason: str
    evaluated_at_utc: str
    dimensions: dict[str, DimensionResult]
    confirmed_facts: list[str] = field(default_factory=list)
    possible_causes: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "hardware_uid": self.hardware_uid,
            "drive_label": self.drive_label,
            "overall_status": self.overall_status,
            "headline_reason": self.headline_reason,
            "evaluated_at_utc": self.evaluated_at_utc,
            "dimensions": {k: v.to_dict() for k, v in self.dimensions.items()},
            "confirmed_facts": list(self.confirmed_facts),
            "possible_causes": list(self.possible_causes),
            "recommendations": list(self.recommendations),
        }


class HealthAnalyzer:
    """Evaluates drive health across 5 independent, explainable dimensions."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        thresholds = self.config.get("thresholds", {})
        cap_cfg = thresholds.get("capacity") or self.config.get("capacity_thresholds", {})
        temp_cfg = thresholds.get("temperature") or self.config.get("temperature_thresholds", {})
        evt_cfg = thresholds.get("event_alert_thresholds") or self.config.get("event_alert_thresholds", {})

        self.cap_warning_free_pct = float(cap_cfg.get("warning_pct", 20.0))
        self.cap_critical_free_pct = float(cap_cfg.get("critical_pct", 10.0))
        self.temp_warning_c = float(temp_cfg.get("warning_c", 55.0))
        self.temp_critical_c = float(temp_cfg.get("critical_c", 70.0))
        self.reset_warning_count = int(evt_cfg.get("uasp_reset_warning", 1))
        self.reset_degraded_count = int(evt_cfg.get("reset_storm_count", evt_cfg.get("uasp_reset_degraded", 3)))
        self.io_retry_warning_count = int(evt_cfg.get("io_retry_warning", 2))

    def analyze_drive(
        self,
        device: dict[str, Any],
        volumes: list[dict[str, Any]] | None = None,
        smart: dict[str, Any] | None = None,
        events: list[dict[str, Any]] | None = None,
        usb_events: list[dict[str, Any]] | None = None,
        snapshot: dict[str, Any] | None = None,
    ) -> DriveHealthReport:
        """Evaluate a single drive across all 5 health dimensions."""
        volumes = volumes or []
        events = events or []
        usb_events = usb_events or []
        smart = smart or {}
        snapshot = snapshot or {}

        hw_uid = str(device.get("hardware_uid") or device.get("device_id") or "unknown")
        letters = [
            str(v.get("drive_letter", "")).rstrip(":")
            for v in volumes
            if v.get("drive_letter")
        ]
        model = str(device.get("model") or device.get("friendly_name") or "Unknown Drive")
        drive_label = f"{'/'.join(letters)}: ({model})" if letters else model

        hw_dim = self._eval_hardware_health(device, smart, events)
        comm_dim = self._eval_communication_reliability(device, events, usb_events, snapshot)
        fs_dim = self._eval_filesystem_status(volumes, events)
        cap_dim = self._eval_capacity(volumes)
        comp_dim = self._eval_data_completeness(device, volumes, smart, snapshot)

        dimensions = {
            "hardware_health": hw_dim,
            "communication_reliability": comm_dim,
            "filesystem_status": fs_dim,
            "capacity": cap_dim,
            "data_completeness": comp_dim,
        }

        overall_status, headline_reason = self._synthesize_overall(
            device, dimensions, events
        )

        confirmed_facts: list[str] = []
        possible_causes: list[str] = []
        for dim in dimensions.values():
            for fact in dim.confirmed_facts:
                if fact not in confirmed_facts:
                    confirmed_facts.append(fact)
            for cause in dim.possible_causes:
                if cause not in possible_causes:
                    possible_causes.append(cause)

        recommendations = self._build_recommendations(overall_status, dimensions, device)

        return DriveHealthReport(
            hardware_uid=hw_uid,
            drive_label=drive_label,
            overall_status=overall_status,
            headline_reason=headline_reason,
            evaluated_at_utc=_utc_now_iso(),
            dimensions=dimensions,
            confirmed_facts=confirmed_facts,
            possible_causes=possible_causes,
            recommendations=recommendations,
        )

    def _eval_hardware_health(
        self,
        device: dict[str, Any],
        smart: dict[str, Any],
        events: list[dict[str, Any]],
    ) -> DimensionResult:
        facts: list[str] = []
        causes: list[str] = []
        metrics: dict[str, Any] = {}

        is_connected = device.get("is_connected", True)
        if not is_connected:
            facts.append("Device is currently disconnected or offline.")
            return DimensionResult(
                name=DIMENSION_HARDWARE,
                status=STATUS_UNKNOWN,
                summary="Device disconnected; current hardware state cannot be polled.",
                confirmed_facts=facts,
                possible_causes=["Drive intentionally unplugged", "USB link or power loss"],
                metrics={"is_connected": False},
            )

        statuses: list[str] = []
        win_health = str(device.get("health_status") or "").strip()
        if win_health:
            metrics["windows_health_status"] = win_health
            facts.append(f"Windows PhysicalDisk HealthStatus reported as '{win_health}'.")
            lh = win_health.lower()
            if lh in ("unhealthy", "failed"):
                statuses.append(STATUS_CRITICAL)
            elif lh in ("warning", "degraded"):
                statuses.append(STATUS_DEGRADED)
            elif lh == "healthy":
                statuses.append(STATUS_HEALTHY)
            else:
                statuses.append(STATUS_UNKNOWN)

        # Check media errors from Windows Event Log (Disk Event ID 7 = bad block)
        media_errors = [
            e for e in events
            if str(e.get("provider", "")).lower() == "disk"
            and int(e.get("event_id", -1) or -1) == 7
            and e.get("correlation_confidence", "CONFIRMED") != "UNMAPPED"
        ]
        if media_errors:
            facts.append(
                f"Confirmed Disk Event ID 7 (bad block / media error) x{len(media_errors)}."
            )
            causes.append("NAND flash degradation or failing SSD controller.")
            statuses.append(STATUS_CRITICAL)
            metrics["media_error_events"] = len(media_errors)

        # SMART / StorageReliabilityCounter evaluation (preserve None vs 0!)
        smart_state = str(smart.get("status") or smart.get("smart_status") or "").upper()
        temp_c = smart.get("temperature_c")
        wear = smart.get("wear")
        read_err = smart.get("read_errors_total")
        write_err = smart.get("write_errors_total")

        metrics["smart_state"] = smart_state or ("AVAILABLE" if smart else "NOT_AVAILABLE")
        metrics["temperature_c"] = temp_c
        metrics["wear_pct"] = wear
        metrics["read_errors_total"] = read_err
        metrics["write_errors_total"] = write_err

        if temp_c is not None:
            temp_val = float(temp_c)
            facts.append(f"Reported drive temperature: {temp_val:.1f} °C.")
            if temp_val >= self.temp_critical_c:
                statuses.append(STATUS_CRITICAL)
                causes.append("Insufficient cooling, heavy sustained write load, or thermal sensor fault.")
            elif temp_val >= self.temp_warning_c:
                statuses.append(STATUS_GOOD_WITH_WARNINGS)
                causes.append("Elevated enclosure or ambient temperature.")

        if wear is not None:
            wear_val = float(wear)
            facts.append(f"Reported SSD wear indicator: {wear_val:.0f}%.")
            if wear_val >= 95:
                statuses.append(STATUS_CRITICAL)
                causes.append("SSD approaching or exceeding rated endurance.")
            elif wear_val >= 80:
                statuses.append(STATUS_GOOD_WITH_WARNINGS)

        for err_name, err_val in (
            ("read_errors_total", read_err),
            ("write_errors_total", write_err),
        ):
            if err_val is not None and int(err_val) > 0:
                facts.append(f"SMART {err_name} = {int(err_val)}.")
                statuses.append(STATUS_DEGRADED)
                causes.append("Media wear, marginal power, or signaling errors.")

        if not smart or smart_state in ("NOT AVAILABLE", "NOT_AVAILABLE", "UNSUPPORTED", "QUERY_FAILED"):
            facts.append(
                f"SMART / StorageReliabilityCounter telemetry is {smart_state or 'NOT AVAILABLE'}."
            )
            causes.append("USB-to-NVMe/SATA bridge may not pass through SMART counters.")
            if not statuses:
                statuses.append(STATUS_UNKNOWN)

        final = _worst_status(statuses) if statuses else STATUS_UNKNOWN
        summary = (
            "Media or hardware fault detected."
            if final == STATUS_CRITICAL
            else "Hardware telemetry indicates degradation."
            if final == STATUS_DEGRADED
            else "Hardware nominal with minor warnings."
            if final == STATUS_GOOD_WITH_WARNINGS
            else "Limited hardware visibility (SMART unavailable)."
            if final == STATUS_UNKNOWN
            else "Hardware health indicators nominal."
        )
        return DimensionResult(
            name=DIMENSION_HARDWARE,
            status=final,
            summary=summary,
            confirmed_facts=facts,
            possible_causes=causes,
            metrics=metrics,
        )

    def _eval_communication_reliability(
        self,
        device: dict[str, Any],
        events: list[dict[str, Any]],
        usb_events: list[dict[str, Any]],
        snapshot: dict[str, Any],
    ) -> DimensionResult:
        facts: list[str] = []
        causes: list[str] = []
        statuses: list[str] = []

        confirmed_resets = 0
        unmapped_resets = 0
        io_retries = 0
        surprise_removals = 0

        for evt in events:
            eid = int(evt.get("event_id", -1) or -1)
            provider = str(evt.get("provider", "")).lower()
            conf = str(evt.get("correlation_confidence", "CONFIRMED")).upper()

            if eid == 129 and provider in ("uaspstor", "storport"):
                if conf in ("UNMAPPED", "POSSIBLE"):
                    unmapped_resets += 1
                else:
                    confirmed_resets += 1
            elif eid == 153 and provider == "disk":
                io_retries += 1
            elif eid == 157 and provider == "disk":
                surprise_removals += 1
            elif eid in (11, 15, 51) and provider == "disk":
                io_retries += 1

        unexpected_usb_drops = sum(
            1 for u in usb_events
            if str(u.get("event_type", "")).upper() in ("UNEXPECTED_REMOVAL", "RE_ENUMERATION")
        )

        if confirmed_resets > 0:
            facts.append(
                f"Confirmed {confirmed_resets} bus/device reset event(s) (Event ID 129) correlated to this drive."
            )
            causes.extend([
                "USB bridge chip instability or thermal throttling",
                "Faulty or marginal USB cable / loose connector",
                "Host USB port power droop or hub brownout",
                "Enclosure firmware bug",
                "SSD controller hang triggering host reset",
            ])
            if confirmed_resets >= self.reset_degraded_count:
                statuses.append(STATUS_DEGRADED)
            elif confirmed_resets >= self.reset_warning_count:
                statuses.append(STATUS_GOOD_WITH_WARNINGS)

        if unmapped_resets > 0:
            facts.append(
                f"Observed {unmapped_resets} unmapped/ambiguous storage reset event(s) (e.g. RaidPort/UASPStor); NOT conclusively attributed to this specific drive."
            )
            causes.append("Shared UASPStor/host controller reset affecting one of the connected USB drives.")
            statuses.append(STATUS_GOOD_WITH_WARNINGS)

        if io_retries > 0:
            facts.append(f"Recorded {io_retries} disk I/O retry or controller error event(s) (Event ID 11/15/51/153).")
            causes.append("Transient bus contention, cable signal integrity issue, or drive latency spike.")
            statuses.append(
                STATUS_DEGRADED if io_retries >= self.io_retry_warning_count else STATUS_GOOD_WITH_WARNINGS
            )

        if surprise_removals > 0 or unexpected_usb_drops > 0:
            facts.append(
                f"Detected unexpected removal / re-enumeration (Disk 157={surprise_removals}, USB drops={unexpected_usb_drops})."
            )
            causes.extend([
                "Physical cable movement or loose USB-C/USB-A port",
                "USB selective suspend or power delivery interruption",
            ])
            statuses.append(STATUS_DEGRADED)

        if not statuses:
            if device.get("is_connected", True):
                facts.append("No storage bus resets, I/O retries, or unexpected USB drops observed.")
                statuses.append(STATUS_HEALTHY)
            else:
                statuses.append(STATUS_UNKNOWN)

        final = _worst_status(statuses)
        summary = (
            "Storage communication instability detected (resets/retries/drops)."
            if final == STATUS_DEGRADED
            else "Minor communication warnings or unmapped bus events observed."
            if final == STATUS_GOOD_WITH_WARNINGS
            else "Drive disconnected; communication state unknown."
            if final == STATUS_UNKNOWN
            else "Storage bus communication stable."
        )
        return DimensionResult(
            name=DIMENSION_COMMUNICATION,
            status=final,
            summary=summary,
            confirmed_facts=facts,
            possible_causes=causes,
            metrics={
                "confirmed_resets": confirmed_resets,
                "unmapped_resets": unmapped_resets,
                "io_retries": io_retries,
                "surprise_removals": surprise_removals,
                "unexpected_usb_drops": unexpected_usb_drops,
            },
        )

    def _eval_filesystem_status(
        self,
        volumes: list[dict[str, Any]],
        events: list[dict[str, Any]],
    ) -> DimensionResult:
        facts: list[str] = []
        causes: list[str] = []
        statuses: list[str] = []

        if not volumes:
            facts.append("No mounted volumes currently associated with this drive.")
            return DimensionResult(
                name=DIMENSION_FILESYSTEM,
                status=STATUS_UNKNOWN,
                summary="No mounted volume telemetry available.",
                confirmed_facts=facts,
                metrics={"volume_count": 0},
            )

        for vol in volumes:
            letter = vol.get("drive_letter") or "?"
            fs_type = vol.get("filesystem") or "UNKNOWN"
            v_health = str(vol.get("health_status") or "Unknown")
            op_status = str(vol.get("operational_status") or "Unknown")
            facts.append(
                f"Volume {letter} ({fs_type}): HealthStatus={v_health}, OperationalStatus={op_status}."
            )
            lh = v_health.lower()
            if lh in ("unhealthy", "scanneeded", "spotfixneeded"):
                statuses.append(STATUS_CRITICAL if lh == "unhealthy" else STATUS_DEGRADED)
                causes.append("Unclean dismount, delayed write failure, or filesystem metadata corruption.")
            elif lh in ("warning",):
                statuses.append(STATUS_GOOD_WITH_WARNINGS)
            elif lh == "healthy":
                statuses.append(STATUS_HEALTHY)
            else:
                statuses.append(STATUS_UNKNOWN)

        ntfs_events = [
            e for e in events
            if "ntfs" in str(e.get("provider", "")).lower()
            and int(e.get("event_id", -1) or -1) in (50, 55, 98, 140)
        ]
        if ntfs_events:
            eids = sorted({int(e.get("event_id", 0)) for e in ntfs_events})
            facts.append(f"Recorded {len(ntfs_events)} NTFS event(s) (IDs: {eids}).")
            if any(eid in (55, 98) for eid in eids):
                statuses.append(STATUS_CRITICAL)
                causes.append("NTFS metadata corruption or volume dirty bit set; read-only verification recommended.")
            else:
                statuses.append(STATUS_DEGRADED)
                causes.append("Delayed write or flush failure (often caused by sudden USB disconnect).")

        final = _worst_status(statuses)
        summary = (
            "Filesystem corruption or critical NTFS error reported."
            if final == STATUS_CRITICAL
            else "Filesystem warnings or delayed write errors detected."
            if final in (STATUS_DEGRADED, STATUS_GOOD_WITH_WARNINGS)
            else "Filesystem status nominal."
            if final == STATUS_HEALTHY
            else "Filesystem status unknown."
        )
        return DimensionResult(
            name=DIMENSION_FILESYSTEM,
            status=final,
            summary=summary,
            confirmed_facts=facts,
            possible_causes=causes,
            metrics={"volume_count": len(volumes), "ntfs_error_events": len(ntfs_events)},
        )

    def _eval_capacity(self, volumes: list[dict[str, Any]]) -> DimensionResult:
        facts: list[str] = []
        causes: list[str] = []
        statuses: list[str] = []
        min_free_pct: float | None = None

        for vol in volumes:
            letter = vol.get("drive_letter") or "?"
            total = vol.get("size_bytes") or vol.get("total_bytes")
            free = vol.get("free_bytes")
            if total and float(total) > 0 and free is not None:
                free_pct = (float(free) / float(total)) * 100.0
                if min_free_pct is None or free_pct < min_free_pct:
                    min_free_pct = free_pct
                facts.append(f"Volume {letter}: {free_pct:.1f}% free.")
                if free_pct <= self.cap_critical_free_pct:
                    statuses.append(STATUS_CRITICAL)
                    causes.append("Low free space can degrade SSD wear-leveling and write performance.")
                elif free_pct <= self.cap_warning_free_pct:
                    statuses.append(STATUS_GOOD_WITH_WARNINGS)
                else:
                    statuses.append(STATUS_HEALTHY)

        if not statuses:
            facts.append("Capacity metrics unavailable (no mounted volumes with size info).")
            return DimensionResult(
                name=DIMENSION_CAPACITY,
                status=STATUS_UNKNOWN,
                summary="Capacity telemetry unavailable.",
                confirmed_facts=facts,
                metrics={"min_free_pct": None},
            )

        final = _worst_status(statuses)
        summary = (
            f"Critical low disk space ({min_free_pct:.1f}% free)."
            if final == STATUS_CRITICAL and min_free_pct is not None
            else f"Low disk space warning ({min_free_pct:.1f}% free)."
            if final == STATUS_GOOD_WITH_WARNINGS and min_free_pct is not None
            else "Capacity within healthy thresholds."
        )
        return DimensionResult(
            name=DIMENSION_CAPACITY,
            status=final,
            summary=summary,
            confirmed_facts=facts,
            possible_causes=causes,
            metrics={"min_free_pct": round(min_free_pct, 2) if min_free_pct is not None else None},
        )

    def _eval_data_completeness(
        self,
        device: dict[str, Any],
        volumes: list[dict[str, Any]],
        smart: dict[str, Any],
        snapshot: dict[str, Any],
    ) -> DimensionResult:
        facts: list[str] = []
        causes: list[str] = []
        missing: list[str] = []

        if not device.get("is_connected", True):
            missing.append("live_connection")
        if not volumes:
            missing.append("volume_telemetry")

        smart_state = str(smart.get("status") or smart.get("smart_status") or "").upper()
        if not smart or smart_state in ("NOT AVAILABLE", "NOT_AVAILABLE", "UNSUPPORTED", "QUERY_FAILED"):
            missing.append("smart_counters")
        elif smart.get("temperature_c") is None:
            missing.append("temperature_sensor")

        if not device.get("serial_number") or str(device.get("uid_confidence", "")).upper() == "LOW":
            missing.append("unique_serial")

        if not missing:
            facts.append("All expected telemetry streams (disk, volume, SMART, serial) are present.")
            return DimensionResult(
                name=DIMENSION_COMPLETENESS,
                status=STATUS_HEALTHY,
                summary="Full monitoring telemetry available.",
                confirmed_facts=facts,
                metrics={"completeness_pct": 100, "missing_fields": []},
            )

        completeness_pct = max(0, int(round((1 - len(missing) / 5.0) * 100)))
        facts.append(f"Missing telemetry streams: {', '.join(missing)} ({completeness_pct}% complete).")
        causes.append("USB bridge/enclosure limitation, disconnected drive, or restricted SMART pass-through.")

        status = (
            STATUS_UNKNOWN
            if "live_connection" in missing or "smart_counters" in missing
            else STATUS_GOOD_WITH_WARNINGS
        )
        return DimensionResult(
            name=DIMENSION_COMPLETENESS,
            status=status,
            summary="Partial monitoring visibility; missing fields reduce diagnostic certainty.",
            confirmed_facts=facts,
            possible_causes=causes,
            metrics={"completeness_pct": completeness_pct, "missing_fields": missing},
        )

    def _synthesize_overall(
        self,
        device: dict[str, Any],
        dimensions: dict[str, DimensionResult],
        events: list[dict[str, Any]],
    ) -> tuple[str, str]:
        hw = dimensions["hardware_health"]
        comm = dimensions["communication_reliability"]
        fs = dimensions["filesystem_status"]
        cap = dimensions["capacity"]
        comp = dimensions["data_completeness"]

        # Priority 1: Critical faults
        if hw.status == STATUS_CRITICAL:
            if hw.metrics.get("media_error_events", 0) > 0:
                return STATUS_CRITICAL, "CRITICAL - MEDIA ERROR REPORTED"
            return STATUS_CRITICAL, "CRITICAL - HARDWARE HEALTH FAILURE"
        if fs.status == STATUS_CRITICAL:
            return STATUS_CRITICAL, "CRITICAL - FILESYSTEM CORRUPTION OR ERROR"
        if cap.status == STATUS_CRITICAL:
            return STATUS_CRITICAL, "CRITICAL - CRITICALLY LOW FREE SPACE"

        # Priority 2: Degraded communication or hardware
        if comm.status == STATUS_DEGRADED:
            return STATUS_DEGRADED, "DEGRADED - STORAGE COMMUNICATION INSTABILITY"
        if hw.status == STATUS_DEGRADED:
            return STATUS_DEGRADED, "DEGRADED - HARDWARE ERRORS DETECTED"
        if fs.status == STATUS_DEGRADED:
            return STATUS_DEGRADED, "DEGRADED - FILESYSTEM ERRORS REPORTED"

        # Priority 3: Unknown / limited visibility (when disconnected or SMART unavailable and no other faults)
        if not device.get("is_connected", True):
            return STATUS_UNKNOWN, "UNKNOWN - DRIVE DISCONNECTED"
        if hw.status == STATUS_UNKNOWN or comp.status == STATUS_UNKNOWN:
            return STATUS_UNKNOWN, "UNKNOWN - LIMITED HARDWARE VISIBILITY"

        # Priority 4: Good with warnings
        if any(
            d.status == STATUS_GOOD_WITH_WARNINGS
            for d in (hw, comm, fs, cap, comp)
        ):
            return STATUS_GOOD_WITH_WARNINGS, "GOOD WITH WARNINGS - REVIEW NON-CRITICAL ALERTS"

        return STATUS_HEALTHY, "HEALTHY - ALL DIMENSIONS NOMINAL"

    def _build_recommendations(
        self,
        overall_status: str,
        dimensions: dict[str, DimensionResult],
        device: dict[str, Any],
    ) -> list[str]:
        recs: list[str] = []
        if overall_status == STATUS_CRITICAL:
            recs.append("Back up critical data immediately to a separate healthy drive.")
        if dimensions["communication_reliability"].status in (STATUS_DEGRADED, STATUS_GOOD_WITH_WARNINGS):
            recs.append("Inspect USB cable, host port, and enclosure power; avoid unpowered hubs.")
        if dimensions["filesystem_status"].status in (STATUS_CRITICAL, STATUS_DEGRADED):
            recs.append("Run a read-only filesystem check (chkdsk without /f) after ensuring backups are current.")
        if dimensions["data_completeness"].status == STATUS_UNKNOWN and device.get("is_connected", True):
            recs.append("Hardware SMART counters are hidden by the USB bridge; rely on bus/event monitoring and periodic backups.")
        if not recs:
            recs.append("No action required; continue passive monitoring.")
        return recs
