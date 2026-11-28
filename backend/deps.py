"""Shared application state, configuration helpers, and FastAPI dependencies."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import Request

from core.database import DatabaseManager
from core.report_generator import ReportGenerator
from services.monitoring_service import MonitoringService
from services.notification_service import NotificationService
from services.scheduler import SchedulerService
from utils.helpers import utc_now_iso

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load config.json with safe defaults."""
    defaults: dict[str, Any] = {
        "target_drives": ["C", "E", "F"],
        "intervals": {
            "availability": 15,
            "disk": 30,
            "events": 10,
            "filesystem": 60,
            "smart": 300,
            "report_hour": 0,
        },
        "thresholds": {
            "capacity": {"warning_pct": 20, "critical_pct": 10},
            "temperature": {"warning_c": 55, "critical_c": 70},
            "event_alert_thresholds": {
                "window_minutes": 15,
                "warning_count": 3,
                "critical_count": 10,
                "reset_storm_count": 3,
                "critical_event_ids": [7, 15, 55, 98, 153, 157],
            },
        },
        "notifications": {
            "enabled": True,
            "toast_on_critical": True,
            "toast_on_warning": False,
            "sound_enabled": False,
            "cooldown_seconds": 300,
        },
        "retention_days": 90,
        "theme": "dark_cockpit",
        "paths": {
            "database": "data/ssd_monitor.db",
            "logs": "logs",
            "backups": "backups",
            "reports": "reports",
        },
        "logging": {"level": "INFO", "max_bytes": 5242880, "backup_count": 5},
    }
    if config_path.exists():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                defaults.update(loaded)
        except Exception:
            pass
    return defaults


def save_config(config_data: dict[str, Any], config_path: Path = CONFIG_PATH) -> None:
    """Persist configuration dictionary to config.json."""
    config_path.write_text(json.dumps(config_data, indent=2) + "\n", encoding="utf-8")


def build_report_payload(
    db: DatabaseManager,
    service: MonitoringService,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the payload dictionary expected by ReportGenerator / SchedulerService."""
    state = service.get_latest_state()
    devices = state.get("devices") or db.get_devices()
    volumes = state.get("volumes") or db.get_volumes()
    smart_map = state.get("smart") or {
        str(s.get("hardware_uid")): s for s in db.get_latest_smart() if s.get("hardware_uid")
    }
    health_reports = state.get("health_reports") or {}
    events = state.get("events") or db.get_events(limit=300)
    alerts = state.get("alerts") or db.get_alerts(limit=200)
    active_alerts = [a for a in alerts if str(a.get("status", "")).upper() == "ACTIVE"]

    csv_rows: list[dict[str, Any]] = []
    drive_reports: list[dict[str, Any]] = []
    availability_stats: dict[str, float] = {}
    error_reset_counts: dict[str, dict[str, int]] = {}
    capacity_trends: list[dict[str, Any]] = []

    for dev in devices:
        uid = str(dev.get("hardware_uid") or "")
        if not uid:
            continue
        dev_vols = [v for v in volumes if v.get("hardware_uid") == uid]
        primary_vol = dev_vols[0] if dev_vols else {}
        letter = str(primary_vol.get("drive_letter") or "").rstrip(":")
        label = f"{letter}: ({dev.get('model') or 'Unknown'})" if letter else str(dev.get("model") or uid)
        smart = smart_map.get(uid, {})
        rep = health_reports.get(uid, {})

        snaps = db.get_snapshots(hardware_uid=uid, limit=100)
        if snaps:
            conn_cnt = sum(1 for s in snaps if s.get("is_connected"))
            avail_pct = round((conn_cnt / len(snaps)) * 100.0, 1)
        else:
            avail_pct = 100.0 if dev.get("is_connected") else 0.0
        availability_stats[label] = avail_pct

        dev_evts = [e for e in events if e.get("hardware_uid") == uid]
        err_cnt = sum(1 for e in dev_evts if str(e.get("level") or "").upper() in ("ERROR", "CRITICAL"))
        rst_cnt = sum(1 for e in dev_evts if int(e.get("event_id") or 0) == 129)
        fs_cnt = sum(1 for e in dev_evts if "ntfs" in str(e.get("provider") or "").lower())
        error_reset_counts[label] = {"errors": err_cnt, "resets": rst_cnt, "fs_events": fs_cnt}

        total_b = primary_vol.get("total_bytes")
        free_b = primary_vol.get("free_bytes")
        used_pct = primary_vol.get("used_pct")
        free_pct = round(100.0 - float(used_pct), 1) if used_pct is not None else None

        csv_rows.append(
            {
                "timestamp_utc": utc_now_iso(),
                "hardware_uid": uid,
                "drive_label": label,
                "model": dev.get("model") or "",
                "bus_type": dev.get("bus_type") or "",
                "is_connected": bool(dev.get("is_connected", False)),
                "availability_pct": avail_pct,
                "overall_status": rep.get("overall_status", "UNKNOWN"),
                "headline_reason": rep.get("headline_reason", ""),
                "temperature_c": smart.get("temperature_c"),
                "smart_status": smart.get("query_status", "NOT AVAILABLE"),
                "total_bytes": total_b,
                "free_bytes": free_b,
                "free_pct": free_pct if free_pct is not None else "",
                "error_count": err_cnt,
                "reset_count": rst_cnt,
                "filesystem_event_count": fs_cnt,
                "active_alert_count": len(active_alerts),
            }
        )
        if rep:
            drive_reports.append(rep)
        if primary_vol:
            capacity_trends.append(
                {
                    "drive_label": label,
                    "total_bytes": total_b,
                    "free_bytes": free_b,
                    "free_pct": free_pct,
                }
            )

    fs_events = [e for e in events if "ntfs" in str(e.get("provider") or "").lower()][:50]
    return {
        "csv_rows": csv_rows,
        "drive_reports": drive_reports,
        "inventory": devices,
        "availability_stats": availability_stats,
        "error_reset_counts": error_reset_counts,
        "filesystem_events": fs_events,
        "smart_rows": list(smart_map.values()),
        "capacity_trends": capacity_trends,
        "active_alerts": active_alerts,
    }


@dataclass
class AppState:
    config: dict[str, Any]
    config_path: Path
    base_dir: Path
    db: DatabaseManager
    notifier: NotificationService
    service: MonitoringService
    report_gen: ReportGenerator
    scheduler: SchedulerService
    start_services: bool = True
    started_at_monotonic: float = field(default_factory=time.monotonic)


def get_app_state(request: Request) -> AppState:
    """FastAPI dependency returning the initialized AppState."""
    return request.app.state.monitor_state
