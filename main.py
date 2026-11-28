"""SSD-Monitor entry point, CLI modes, and Dark Technical Cockpit Tkinter application."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import queue
import signal
import sys
import threading
import tkinter as tk
from typing import Any, Optional

from core.database import DatabaseManager
from core.report_generator import ReportGenerator
from services.monitoring_service import MonitoringService
from services.notification_service import NotificationService
from services.scheduler import SchedulerService
from ui import COLORS, FONTS, StatusDot, configure_dark_theme
from ui.alerts import AlertsPage
from ui.dashboard import DashboardPage
from ui.drive_details import DriveDetailsPage
from ui.event_history import EventHistoryPage
from ui.settings import SettingsPage
from utils.helpers import SingleInstanceLock, utc_now_iso
from utils.logger import get_logger, log_essential_error, setup_logging

BASE_DIR = Path(__file__).resolve().parent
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


def build_report_payload(db: DatabaseManager, service: MonitoringService, config: dict[str, Any]) -> dict[str, Any]:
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


class SSDMonitorApp:
    """Main Tkinter Dark Technical Cockpit application."""

    def __init__(self, root: tk.Tk, config: dict[str, Any], db: DatabaseManager, lock: SingleInstanceLock) -> None:
        self.root = root
        self.config = config
        self.db = db
        self.lock = lock
        self.logger = get_logger("ui")

        self.ui_queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=500)
        self._last_poll_utc: Optional[str] = None
        self._target_drives = [d.upper().rstrip(":") for d in config.get("target_drives", ["C", "E", "F"])]

        notif_cfg = config.get("notifications", {})
        self.notifier = NotificationService(
            enabled=bool(notif_cfg.get("enabled", True)),
            ui_callback=self._on_toast_fallback,
            logger=get_logger("notifications"),
        )
        self.service = MonitoringService(
            db=self.db,
            config=self.config,
            ui_queue=self.ui_queue,
            notification_service=self.notifier,
            logger=get_logger("monitoring"),
        )
        self.report_gen = ReportGenerator(base_dir=BASE_DIR)
        backup_dir = BASE_DIR / config.get("paths", {}).get("backups", "backups")
        report_hour = int(config.get("intervals", {}).get("report_hour", 0))
        self.scheduler = SchedulerService(
            db=self.db,
            report_generator=self.report_gen,
            report_data_provider=lambda: build_report_payload(self.db, self.service, self.config),
            backup_dir=backup_dir,
            report_hour_local=report_hour,
            logger=get_logger("scheduler"),
        )

        self._setup_window()
        self._build_layout()
        self._load_initial_db_state()

        self.service.start()
        self.scheduler.start()
        self.root.after(250, self._poll_queue)
        self.root.protocol("WM_DELETE_WINDOW", self.shutdown)

    def _setup_window(self) -> None:
        self.root.title("SSD-Monitor // Storage Reliability Cockpit")
        self.root.geometry("1360x840")
        self.root.minsize(1100, 700)
        configure_dark_theme(self.root)

    def _build_layout(self) -> None:
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=1)

        # Left navigation rail
        nav = tk.Frame(self.root, bg=COLORS["panel_alt"], width=210, highlightbackground=COLORS["border"], highlightthickness=1)
        nav.grid(row=0, column=0, sticky="nsw")
        nav.grid_propagate(False)
        nav.grid_rowconfigure(7, weight=1)

        brand = tk.Frame(nav, bg=COLORS["panel_alt"])
        brand.grid(row=0, column=0, sticky="ew", padx=14, pady=(16, 14))
        tk.Label(
            brand,
            text="SSD-MONITOR",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_primary"],
            font=FONTS["header"],
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="STORAGE RELIABILITY",
            bg=COLORS["panel_alt"],
            fg=COLORS["healthy"],
            font=FONTS["mono_sm"],
            anchor="w",
        ).pack(anchor="w")

        tk.Frame(nav, bg=COLORS["border"], height=1).grid(row=1, column=0, sticky="ew", pady=(0, 8))

        self._nav_buttons: dict[str, tk.Button] = {}
        nav_items = [
            ("dashboard", "Dashboard"),
            ("details", "Drive Details"),
            ("events", "Event History"),
            ("alerts", "Alerts"),
            ("settings", "Settings"),
        ]
        for idx, (key, label) in enumerate(nav_items, start=2):
            btn = tk.Button(
                nav,
                text=label,
                anchor="w",
                bg=COLORS["panel_alt"],
                fg=COLORS["text_secondary"],
                activebackground=COLORS["panel_hover"],
                activeforeground=COLORS["text_primary"],
                relief="flat",
                bd=0,
                padx=16,
                pady=10,
                font=FONTS["label_bold"],
                cursor="hand2",
                command=lambda k=key: self._show_page(k),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=6, pady=2)
            self._nav_buttons[key] = btn

        # Bottom rail status
        rail_ftr = tk.Frame(nav, bg=COLORS["panel_alt"])
        rail_ftr.grid(row=8, column=0, sticky="ew", padx=14, pady=14)
        self._daemon_dot = StatusDot(rail_ftr, size=9, bg=COLORS["panel_alt"], status="HEALTHY")
        self._daemon_dot.pack(side="left", padx=(0, 8))
        tk.Label(
            rail_ftr,
            text=f"TARGETS: {','.join(self._target_drives)}",
            bg=COLORS["panel_alt"],
            fg=COLORS["text_muted"],
            font=FONTS["mono_sm"],
        ).pack(side="left")

        # Main page container
        container = tk.Frame(self.root, bg=COLORS["bg"])
        container.grid(row=0, column=1, sticky="nsew")
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.pages: dict[str, tk.Frame] = {
            "dashboard": DashboardPage(
                container,
                target_drives=self._target_drives,
                on_refresh=self._trigger_refresh,
                on_export_report=self._trigger_export_report,
                on_inspect_drive=self._inspect_drive,
            ),
            "details": DriveDetailsPage(container, target_drives=self._target_drives),
            "events": EventHistoryPage(container, target_drives=self._target_drives),
            "alerts": AlertsPage(
                container,
                on_acknowledge=self._ack_alert,
                on_resolve=self._resolve_alert,
                on_refresh=self._refresh_alerts_from_db,
            ),
            "settings": SettingsPage(container, config=self.config, on_save=self._save_settings),
        }
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")

        self._show_page("dashboard")

    def _show_page(self, key: str) -> None:
        for name, btn in self._nav_buttons.items():
            if name == key:
                btn.configure(bg=COLORS["panel"], fg=COLORS["text_primary"])
            else:
                btn.configure(bg=COLORS["panel_alt"], fg=COLORS["text_secondary"])
        self.pages[key].tkraise()

    def _inspect_drive(self, drive_letter: str) -> None:
        details_page: DriveDetailsPage = self.pages["details"]  # type: ignore[assignment]
        details_page.select_drive(drive_letter)
        self._show_page("details")

    def _on_toast_fallback(self, title: str, message: str, severity: str) -> None:
        self.ui_queue.put_nowait({"type": "toast_fallback", "title": title, "message": message, "severity": severity})

    def _trigger_refresh(self) -> None:
        def _worker() -> None:
            try:
                self.service.run_once()
                self.ui_queue.put_nowait({"type": "refresh_complete", "timestamp_utc": utc_now_iso()})
            except Exception as exc:
                self.logger.error("Manual refresh failed: %s", exc, exc_info=True)

        threading.Thread(target=_worker, name="ManualRefresh", daemon=True).start()

    def _trigger_export_report(self) -> None:
        def _worker() -> None:
            try:
                payload = build_report_payload(self.db, self.service, self.config)
                csv_p = self.report_gen.generate_daily_csv(payload["csv_rows"])
                html_p = self.report_gen.generate_health_html(
                    drive_reports=payload["drive_reports"],
                    inventory=payload["inventory"],
                    availability_stats=payload["availability_stats"],
                    error_reset_counts=payload["error_reset_counts"],
                    filesystem_events=payload["filesystem_events"],
                    smart_rows=payload["smart_rows"],
                    capacity_trends=payload["capacity_trends"],
                    active_alerts=payload["active_alerts"],
                )
                self.ui_queue.put_nowait(
                    {"type": "report_complete", "csv_path": str(csv_p), "html_path": str(html_p)}
                )
            except Exception as exc:
                self.logger.error("Report export failed: %s", exc, exc_info=True)
                self.ui_queue.put_nowait({"type": "report_error", "error": str(exc)})

        threading.Thread(target=_worker, name="ReportExport", daemon=True).start()

    def _ack_alert(self, alert_key: str) -> None:
        self.service.alert_manager.acknowledge_alert(alert_key)
        self._refresh_alerts_from_db()

    def _resolve_alert(self, alert_key: str) -> None:
        self.service.alert_manager.resolve_alert(alert_key)
        self._refresh_alerts_from_db()

    def _refresh_alerts_from_db(self) -> None:
        alerts = self.service.alert_manager.get_alerts() or self.db.get_alerts(limit=200)
        alerts_page: AlertsPage = self.pages["alerts"]  # type: ignore[assignment]
        alerts_page.update_alerts(alerts)

    def _save_settings(self, updated_cfg: dict[str, Any]) -> tuple[bool, str]:
        try:
            save_config(updated_cfg)
            self.config = updated_cfg
            self.db.record_config_change(updated_cfg, changed_by="ui_user", summary="Saved from Settings UI")
            log_cfg = updated_cfg.get("logging", {})
            setup_logging(
                log_dir=BASE_DIR / updated_cfg.get("paths", {}).get("logs", "logs"),
                level=log_cfg.get("level", "INFO"),
            )
            return True, "Settings saved to config.json and logged to config_history."
        except Exception as exc:
            log_essential_error("Failed to save settings: %s", exc, exc_info=True)
            return False, f"Save failed: {exc}"

    def _load_initial_db_state(self) -> None:
        self._render_full_state(from_db_only=True)

    def _poll_queue(self) -> None:
        updated = False
        dash: DashboardPage = self.pages["dashboard"]  # type: ignore[assignment]
        for _ in range(30):
            try:
                msg = self.ui_queue.get_nowait()
            except queue.Empty:
                break

            mtype = msg.get("type")
            if mtype in (
                "availability_update",
                "disk_update",
                "events_update",
                "filesystem_update",
                "smart_update",
                "usb_update",
                "health_update",
                "refresh_complete",
            ):
                self._last_poll_utc = msg.get("timestamp_utc") or utc_now_iso()
                updated = True
                if mtype == "refresh_complete":
                    dash.set_banner("Telemetry refresh complete.", COLORS["healthy"])
            elif mtype == "report_complete":
                dash.set_banner(
                    f"Reports exported: {msg.get('csv_path')} | {msg.get('html_path')}",
                    COLORS["healthy"],
                )
            elif mtype == "report_error":
                dash.set_banner(f"Report export failed: {msg.get('error')}", COLORS["critical"])
            elif mtype == "worker_error":
                dash.set_banner(f"Worker {msg.get('worker')} warning: {msg.get('error')}", COLORS["warning"])
            elif mtype == "toast_fallback":
                dash.set_banner(f"[{msg.get('severity')}] {msg.get('title')}: {msg.get('message')}", COLORS["warning"])

        if updated:
            self._render_full_state(from_db_only=False)

        self.root.after(250, self._poll_queue)

    def _render_full_state(self, from_db_only: bool) -> None:
        state = self.service.get_latest_state() if not from_db_only else {}
        devices = state.get("devices") or self.db.get_devices()
        volumes = state.get("volumes") or self.db.get_volumes()
        smart_map = state.get("smart") or {
            str(s.get("hardware_uid")): s for s in self.db.get_latest_smart() if s.get("hardware_uid")
        }
        events = state.get("events") or self.db.get_events(limit=300)
        if from_db_only and not events:
            events = self.db.get_events(limit=300)
        else:
            db_events = self.db.get_events(limit=300)
            if len(db_events) > len(events):
                events = db_events
        alerts = state.get("alerts") or self.db.get_alerts(limit=200)
        health_reports = state.get("health_reports") or {}

        # Map drive letters to device + volumes + smart + health
        dev_by_uid = {str(d.get("hardware_uid")): d for d in devices if d.get("hardware_uid")}
        vols_by_letter: dict[str, list[dict[str, Any]]] = {}
        for v in volumes:
            dl = str(v.get("drive_letter") or "").upper().rstrip(":")
            if dl:
                vols_by_letter.setdefault(dl, []).append(v)

        dash_summaries: dict[str, dict[str, Any]] = {}
        detail_payloads: dict[str, dict[str, Any]] = {}
        connected_targets = 0

        for letter in self._target_drives:
            l_vols = vols_by_letter.get(letter, [])
            primary_vol = l_vols[0] if l_vols else {}
            uid = str(primary_vol.get("hardware_uid") or "")
            dev = dev_by_uid.get(uid) if uid else None
            if dev is None:
                # Fallback: check if any device metadata mentions this target drive
                for candidate in devices:
                    meta = str(candidate.get("metadata_json") or "")
                    if f'"{letter}"' in meta or f"'{letter}'" in meta:
                        dev = candidate
                        uid = str(candidate.get("hardware_uid") or "")
                        break

            is_conn = bool(dev.get("is_connected")) if dev else bool(primary_vol.get("is_mounted"))
            if is_conn:
                connected_targets += 1

            smart = smart_map.get(uid, {})
            rep = health_reports.get(uid, {})
            dev_evts = [
                e for e in events
                if (uid and e.get("hardware_uid") == uid) or str(e.get("drive_letter") or "").upper().rstrip(":") == letter
            ]
            latest_err = None
            for e in dev_evts:
                if str(e.get("level") or "").upper() in ("ERROR", "CRITICAL", "WARNING"):
                    latest_err = f"{e.get('provider')} {e.get('event_id')}"
                    break

            dash_summaries[letter] = {
                "model": dev.get("model") if dev else None,
                "bus_type": dev.get("bus_type") if dev else None,
                "is_connected": is_conn,
                "overall_status": rep.get("overall_status") or ("UNKNOWN" if not is_conn else "HEALTHY"),
                "headline_reason": rep.get("headline_reason") or ("Disconnected" if not is_conn else "Nominal"),
                "total_bytes": primary_vol.get("total_bytes"),
                "free_bytes": primary_vol.get("free_bytes"),
                "used_pct": primary_vol.get("used_pct"),
                "temperature_c": smart.get("temperature_c"),
                "smart_status": smart.get("query_status"),
                "last_seen_utc": (dev or {}).get("last_seen_utc") or primary_vol.get("last_seen_utc"),
                "latest_error": latest_err,
            }
            detail_payloads[letter] = {
                "device": dev or {},
                "volumes": l_vols,
                "smart": smart,
                "health_report": rep,
            }

        active_alerts_cnt = sum(1 for a in alerts if str(a.get("status", "")).upper() == "ACTIVE")
        summary_stats = {
            "last_poll_utc": self._last_poll_utc,
            "active_alerts": active_alerts_cnt,
            "recent_events": len(events),
            "connected_targets": connected_targets,
            "db_ok": True,
        }

        self.pages["dashboard"].update_dashboard(dash_summaries, summary_stats)  # type: ignore[attr-defined]
        self.pages["details"].update_drives(detail_payloads)  # type: ignore[attr-defined]
        self.pages["events"].update_events(events)  # type: ignore[attr-defined]
        self.pages["alerts"].update_alerts(alerts)  # type: ignore[attr-defined]

    def shutdown(self) -> None:
        """Cleanly stop background threads, close DB, and release single-instance lock."""
        try:
            self.service.stop(timeout=3.0)
        except Exception:
            pass
        try:
            self.scheduler.stop(timeout=3.0)
        except Exception:
            pass
        try:
            self.db.close()
        except Exception:
            pass
        try:
            self.lock.release()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


def run_verify_discovery(config: dict[str, Any]) -> int:
    """Run read-only hardware discovery and print summary to stdout."""
    from core.device_manager import DeviceManager
    from core.event_monitor import EventMonitor

    dm = DeviceManager(db=None, target_drives=config.get("target_drives", ["C", "E", "F"]))
    inv = dm.discover_all(persist=False)
    em = EventMonitor(db=None)
    providers = em.discover_valid_providers()

    summary = {
        "ok": inv.get("ok", False),
        "target_drives": config.get("target_drives", ["C", "E", "F"]),
        "devices_found": len(inv.get("devices", [])),
        "volumes_found": len(inv.get("volumes", [])),
        "valid_event_providers": providers,
        "devices": [
            {
                "hardware_uid": d.get("hardware_uid"),
                "uid_confidence": d.get("uid_confidence"),
                "model": d.get("model"),
                "bus_type": d.get("bus_type"),
                "disk_number": d.get("disk_number"),
                "usb_vid": d.get("usb_vid"),
                "usb_pid": d.get("usb_pid"),
                "pnp_device_id": d.get("pnp_device_id"),
            }
            for d in inv.get("devices", [])
        ],
        "volumes": [
            {
                "drive_letter": v.get("drive_letter"),
                "label": v.get("label"),
                "filesystem": v.get("filesystem"),
                "total_bytes": v.get("total_bytes"),
                "free_bytes": v.get("free_bytes"),
                "hardware_uid": v.get("hardware_uid"),
            }
            for v in inv.get("volumes", [])
        ],
    }
    print(json.dumps(summary, indent=2))
    return 0 if inv.get("ok", False) else 1


def run_report_now(config: dict[str, Any]) -> int:
    """Run one telemetry pass and immediately generate CSV & HTML health reports."""
    db_path = BASE_DIR / config.get("paths", {}).get("database", "data/ssd_monitor.db")
    db = DatabaseManager(db_path)
    try:
        service = MonitoringService(db=db, config=config, logger=get_logger("monitoring"))
        service.run_once()
        payload = build_report_payload(db, service, config)
        rg = ReportGenerator(base_dir=BASE_DIR)
        csv_path = rg.generate_daily_csv(payload["csv_rows"])
        html_path = rg.generate_health_html(
            drive_reports=payload["drive_reports"],
            inventory=payload["inventory"],
            availability_stats=payload["availability_stats"],
            error_reset_counts=payload["error_reset_counts"],
            filesystem_events=payload["filesystem_events"],
            smart_rows=payload["smart_rows"],
            capacity_trends=payload["capacity_trends"],
            active_alerts=payload["active_alerts"],
        )
        print(f"CSV Report:  {csv_path}")
        print(f"HTML Report: {html_path}")
        return 0
    finally:
        db.close()


def run_headless(config: dict[str, Any], lock: SingleInstanceLock) -> int:
    """Run background monitoring and daily scheduler without Tkinter UI."""
    db_path = BASE_DIR / config.get("paths", {}).get("database", "data/ssd_monitor.db")
    db = DatabaseManager(db_path)
    notifier = NotificationService(
        enabled=bool(config.get("notifications", {}).get("enabled", True)),
        logger=get_logger("notifications"),
    )
    service = MonitoringService(db=db, config=config, notification_service=notifier, logger=get_logger("monitoring"))
    scheduler = SchedulerService(
        db=db,
        report_generator=ReportGenerator(base_dir=BASE_DIR),
        report_data_provider=lambda: build_report_payload(db, service, config),
        backup_dir=BASE_DIR / config.get("paths", {}).get("backups", "backups"),
        report_hour_local=int(config.get("intervals", {}).get("report_hour", 0)),
        logger=get_logger("scheduler"),
    )

    stop_event = threading.Event()

    def _sig_handler(_signum, _frame) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    service.start()
    scheduler.start()
    print("SSD-Monitor running in headless mode. Press Ctrl+C to stop.")
    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=1.0)
    finally:
        service.stop(timeout=5.0)
        scheduler.stop(timeout=5.0)
        db.close()
        lock.release()
    return 0


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SSD-Monitor Storage Reliability Cockpit")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ui", action="store_true", help="Launch Tkinter cockpit UI (default)")
    mode.add_argument("--headless", action="store_true", help="Run background monitoring without UI")
    mode.add_argument("--verify-discovery", action="store_true", help="Run read-only hardware discovery and exit")
    mode.add_argument("--report-now", action="store_true", help="Generate CSV and HTML health reports and exit")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    config = load_config()
    log_cfg = config.get("logging", {})
    log_dir = BASE_DIR / config.get("paths", {}).get("logs", "logs")
    setup_logging(
        log_dir=log_dir,
        level=log_cfg.get("level", "INFO"),
        max_bytes=int(log_cfg.get("max_bytes", 5242880)),
        backup_count=int(log_cfg.get("backup_count", 5)),
        console=bool(args.headless or args.verify_discovery or args.report_now),
    )

    if args.verify_discovery:
        return run_verify_discovery(config)
    if args.report_now:
        return run_report_now(config)

    lock = SingleInstanceLock()
    if not lock.acquire():
        print("SSD-Monitor is already running (SingleInstanceLock active).", file=sys.stderr)
        return 1

    if args.headless:
        return run_headless(config, lock)

    db_path = BASE_DIR / config.get("paths", {}).get("database", "data/ssd_monitor.db")
    db = DatabaseManager(db_path)
    root = tk.Tk()
    SSDMonitorApp(root, config=config, db=db, lock=lock)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
