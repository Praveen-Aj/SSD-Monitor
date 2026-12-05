"""Threshold & event evaluation with alert deduplication and grouping."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

ALERT_ACTIVE = "ACTIVE"
ALERT_ACKNOWLEDGED = "ACKNOWLEDGED"
ALERT_RESOLVED = "RESOLVED"

SEVERITY_INFO = "INFO"
SEVERITY_WARNING = "WARNING"
SEVERITY_DEGRADED = "DEGRADED"
SEVERITY_CRITICAL = "CRITICAL"


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        cleaned = ts.replace("Z", "+00:00")
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def _compute_time_window(first_seen: str, last_seen: str) -> str:
    dt1 = _parse_iso(first_seen)
    dt2 = _parse_iso(last_seen)
    if not dt1 or not dt2:
        return "0s"
    delta = max(0, int((dt2 - dt1).total_seconds()))
    if delta < 60:
        return f"{delta}s"
    if delta < 3600:
        return f"{delta // 60}m {delta % 60}s"
    hours = delta // 3600
    mins = (delta % 3600) // 60
    return f"{hours}h {mins}m"


@dataclass
class GroupedAlert:
    """Deduplicated, grouped alert record."""

    alert_key: str
    hardware_uid: str
    drive_label: str
    severity: str
    category: str
    title: str
    message: str
    first_seen: str
    last_seen: str
    total_count: int
    time_window: str
    status: str = ALERT_ACTIVE

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AlertManager:
    """Evaluates telemetry & events and maintains deduplicated grouped alerts."""

    def __init__(
        self,
        db: Any | None = None,
        config: dict[str, Any] | None = None,
        notify_callback: Callable[[GroupedAlert], None] | None = None,
    ) -> None:
        self.db = db
        self.config = config or {}
        self.notify_callback = notify_callback
        self._lock = threading.RLock()
        self._alerts: dict[str, GroupedAlert] = {}

        thresholds = self.config.get("thresholds", {})
        cap_cfg = thresholds.get("capacity") or self.config.get("capacity_thresholds", {})
        temp_cfg = thresholds.get("temperature") or self.config.get("temperature_thresholds", {})
        self.cap_warning_free_pct = float(cap_cfg.get("warning_pct", 20.0))
        self.cap_critical_free_pct = float(cap_cfg.get("critical_pct", 10.0))
        self.temp_warning_c = float(temp_cfg.get("warning_c", 55.0))
        self.temp_critical_c = float(temp_cfg.get("critical_c", 70.0))

    def record_alert(
        self,
        alert_key: str,
        hardware_uid: str,
        drive_label: str,
        severity: str,
        category: str,
        title: str,
        message: str,
        timestamp_utc: str | None = None,
        count_increment: int = 1,
    ) -> GroupedAlert:
        """Create or update a grouped alert, deduplicating by alert_key."""
        now = timestamp_utc or _utc_now_iso()
        with self._lock:
            existing = self._alerts.get(alert_key)
            is_new_or_reopened = False

            if existing is None:
                is_new_or_reopened = True
                grouped = GroupedAlert(
                    alert_key=alert_key,
                    hardware_uid=hardware_uid,
                    drive_label=drive_label,
                    severity=severity,
                    category=category,
                    title=title,
                    message=message,
                    first_seen=now,
                    last_seen=now,
                    total_count=max(1, count_increment),
                    time_window="0s",
                    status=ALERT_ACTIVE,
                )
                self._alerts[alert_key] = grouped
            else:
                if existing.status == ALERT_RESOLVED:
                    existing.status = ALERT_ACTIVE
                    is_new_or_reopened = True
                existing.last_seen = now
                existing.total_count += max(1, count_increment)
                existing.severity = severity
                existing.message = message
                existing.time_window = _compute_time_window(existing.first_seen, existing.last_seen)
                grouped = existing

            db_payload = {
                "alert_key": grouped.alert_key,
                "hardware_uid": grouped.hardware_uid,
                "severity": grouped.severity,
                "category": grouped.category,
                "title": grouped.title,
                "message": grouped.message,
                "status": grouped.status,
                "timestamp_utc": now,
            }

        if self.db is not None and hasattr(self.db, "upsert_alert"):
            try:
                self.db.upsert_alert(db_payload)
            except Exception:
                pass

        if is_new_or_reopened and self.notify_callback is not None:
            try:
                self.notify_callback(grouped)
            except Exception:
                pass

        return grouped

    def evaluate_drive(
        self,
        device: dict[str, Any],
        volumes: list[dict[str, Any]] | None = None,
        smart: dict[str, Any] | None = None,
        events: list[dict[str, Any]] | None = None,
        usb_events: list[dict[str, Any]] | None = None,
    ) -> list[GroupedAlert]:
        """Evaluate thresholds and events for a drive and return triggered/updated alerts."""
        volumes = volumes or []
        smart = smart or {}
        events = events or []
        usb_events = usb_events or []

        hw_uid = str(device.get("hardware_uid") or device.get("device_id") or "unknown")
        letters = [
            str(v.get("drive_letter", "")).rstrip(":")
            for v in volumes
            if v.get("drive_letter")
        ]
        model = str(device.get("model") or device.get("friendly_name") or "Unknown Drive")
        drive_label = f"{'/'.join(letters)}: ({model})" if letters else model

        triggered: list[GroupedAlert] = []

        # 1. Temperature thresholds (only when temperature_c is not None)
        temp_c = smart.get("temperature_c")
        if temp_c is not None:
            t_val = float(temp_c)
            if t_val >= self.temp_critical_c:
                triggered.append(
                    self.record_alert(
                        alert_key=f"{hw_uid}:THERMAL:CRITICAL",
                        hardware_uid=hw_uid,
                        drive_label=drive_label,
                        severity=SEVERITY_CRITICAL,
                        category="THERMAL",
                        title="Critical Drive Temperature",
                        message=f"{drive_label} temperature reached {t_val:.1f} °C (>= {self.temp_critical_c:.0f} °C).",
                    )
                )
            elif t_val >= self.temp_warning_c:
                triggered.append(
                    self.record_alert(
                        alert_key=f"{hw_uid}:THERMAL:WARNING",
                        hardware_uid=hw_uid,
                        drive_label=drive_label,
                        severity=SEVERITY_WARNING,
                        category="THERMAL",
                        title="Elevated Drive Temperature",
                        message=f"{drive_label} temperature is {t_val:.1f} °C (>= {self.temp_warning_c:.0f} °C).",
                    )
                )
            else:
                self.resolve_alert(f"{hw_uid}:THERMAL:CRITICAL")
                self.resolve_alert(f"{hw_uid}:THERMAL:WARNING")

        # 2. Capacity thresholds
        for vol in volumes:
            letter = str(vol.get("drive_letter") or "?").rstrip(":")
            total = vol.get("size_bytes") or vol.get("total_bytes")
            free = vol.get("free_bytes")
            if total and float(total) > 0 and free is not None:
                free_pct = (float(free) / float(total)) * 100.0
                if free_pct <= self.cap_critical_free_pct:
                    triggered.append(
                        self.record_alert(
                            alert_key=f"{hw_uid}:CAPACITY:{letter}:CRITICAL",
                            hardware_uid=hw_uid,
                            drive_label=drive_label,
                            severity=SEVERITY_CRITICAL,
                            category="CAPACITY",
                            title=f"Critical Low Space on {letter}:",
                            message=f"Volume {letter}: has only {free_pct:.1f}% free space.",
                        )
                    )
                elif free_pct <= self.cap_warning_free_pct:
                    triggered.append(
                        self.record_alert(
                            alert_key=f"{hw_uid}:CAPACITY:{letter}:WARNING",
                            hardware_uid=hw_uid,
                            drive_label=drive_label,
                            severity=SEVERITY_WARNING,
                            category="CAPACITY",
                            title=f"Low Space Warning on {letter}:",
                            message=f"Volume {letter}: has {free_pct:.1f}% free space.",
                        )
                    )
                else:
                    self.resolve_alert(f"{hw_uid}:CAPACITY:{letter}:CRITICAL")
                    self.resolve_alert(f"{hw_uid}:CAPACITY:{letter}:WARNING")

        # 3. Windows Storage/Filesystem events (grouped by provider + event_id + confidence)
        for evt in events:
            provider = str(evt.get("provider") or "Unknown")
            eid = int(evt.get("event_id") or 0)
            conf = str(evt.get("correlation_confidence") or "CONFIRMED").upper()
            ts = evt.get("time_created_utc") or _utc_now_iso()

            severity = self._classify_event_severity(provider, eid, conf, str(evt.get("message") or ""))
            if severity is None:
                continue

            scope = hw_uid if conf == "CONFIRMED" else "UNMAPPED"
            scope_label = drive_label if conf == "CONFIRMED" else "Unmapped Storage Bus"
            alert_key = f"{scope}:EVENT:{provider}:{eid}"
            msg = (
                f"{provider} Event ID {eid} ({conf}): "
                f"{str(evt.get('message') or '').strip()[:220]}"
            )
            triggered.append(
                self.record_alert(
                    alert_key=alert_key,
                    hardware_uid=scope,
                    drive_label=scope_label,
                    severity=severity,
                    category="EVENT",
                    title=f"{provider} Event {eid}",
                    message=msg,
                    timestamp_utc=ts,
                )
            )

        # 4. USB unexpected removals / re-enumerations
        for u in usb_events:
            utype = str(u.get("event_type") or "").upper()
            if utype in ("UNEXPECTED_REMOVAL", "RE_ENUMERATION"):
                ts = u.get("timestamp_utc") or _utc_now_iso()
                triggered.append(
                    self.record_alert(
                        alert_key=f"{hw_uid}:USB:{utype}",
                        hardware_uid=hw_uid,
                        drive_label=drive_label,
                        severity=SEVERITY_DEGRADED,
                        category="USB",
                        title=f"USB {utype.replace('_', ' ').title()}",
                        message=f"{drive_label} experienced {utype.lower().replace('_', ' ')}.",
                        timestamp_utc=ts,
                    )
                )

        return triggered

    @staticmethod
    def _classify_event_severity(
        provider: str,
        event_id: int,
        confidence: str,
        message: str = "",
    ) -> str | None:
        p = provider.lower()
        if p == "disk":
            if event_id == 7:
                return SEVERITY_CRITICAL if confidence == "CONFIRMED" else SEVERITY_WARNING
            if event_id == 157:
                return SEVERITY_DEGRADED
            if event_id in (11, 15, 51, 153):
                return SEVERITY_WARNING
        elif p in ("uaspstor", "storport") and event_id == 129:
            return SEVERITY_DEGRADED if confidence == "CONFIRMED" else SEVERITY_WARNING
        elif "ntfs" in p:
            if event_id == 55:
                return SEVERITY_CRITICAL
            if event_id == 98:
                msg_lower = message.lower()
                if "is healthy" in msg_lower or "no action is needed" in msg_lower:
                    return None
                return SEVERITY_CRITICAL
            if event_id in (50, 140):
                return SEVERITY_DEGRADED
        return None

    def has_alert(self, alert_key: str) -> bool:
        """Return True if alert_key is currently tracked in memory."""
        with self._lock:
            return alert_key in self._alerts

    def acknowledge_alert(self, alert_key: str) -> bool:
        """Mark an alert as ACKNOWLEDGED."""
        found = False
        with self._lock:
            if alert_key in self._alerts:
                self._alerts[alert_key].status = ALERT_ACKNOWLEDGED
                found = True
        if self.db is not None and hasattr(self.db, "acknowledge_alert"):
            try:
                self.db.acknowledge_alert(alert_key)
                found = True
            except Exception:
                pass
        return found

    def resolve_alert(self, alert_key: str) -> bool:
        """Mark an alert as RESOLVED."""
        found = False
        with self._lock:
            if alert_key in self._alerts:
                self._alerts[alert_key].status = ALERT_RESOLVED
                found = True
        if self.db is not None and hasattr(self.db, "resolve_alert"):
            try:
                self.db.resolve_alert(alert_key)
                found = True
            except Exception:
                pass
        return found

    def get_alerts(self, status: str | None = None) -> list[dict[str, Any]]:
        """Return grouped alerts, optionally filtered by status."""
        with self._lock:
            if self._alerts:
                items = [
                    dict(a.to_dict())
                    for a in self._alerts.values()
                    if status is None or a.status == status
                ]
                items.sort(key=lambda x: x["last_seen"], reverse=True)
                return items

        if self.db is not None and hasattr(self.db, "get_alerts"):
            try:
                return [dict(item) for item in self.db.get_alerts(status=status)]
            except Exception:
                return []
        return []
