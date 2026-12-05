"""SSD-Monitor pure web & headless entry point (FastAPI + React/Vite)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import signal
import sys
import threading
from typing import Any

import uvicorn

from backend.deps import BASE_DIR, CONFIG_PATH, build_report_payload, load_config, save_config
from core.database import DatabaseManager
from core.device_manager import DeviceManager
from core.event_monitor import EventMonitor
from core.report_generator import ReportGenerator
from services.monitoring_service import MonitoringService
from services.notification_service import NotificationService
from services.scheduler import SchedulerService
from services.tray_service import WindowsTrayIcon, open_app_window
from utils.helpers import SingleInstanceLock
from utils.logger import get_logger, log_essential_error, setup_logging


def run_verify_discovery(config: dict[str, Any]) -> int:
    """Run read-only hardware and event provider discovery and print JSON summary."""
    target_drives = [d.upper().rstrip(":") for d in config.get("target_drives", ["C", "E", "F"])]
    dm = DeviceManager(db=None, target_drives=target_drives)
    inv = dm.discover_all(persist=False)

    em = EventMonitor(db=None)
    providers = em.discover_valid_providers()

    summary = {
        "ok": inv.get("ok", False),
        "target_drives": target_drives,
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
    print(json.dumps(summary, indent=2, default=str))
    return 0 if inv.get("ok", False) else 1


def run_report_now(config: dict[str, Any], db: DatabaseManager) -> int:
    """Run one monitoring pass and immediately generate CSV & HTML reports."""
    svc = MonitoringService(db=db, config=config, logger=get_logger("monitoring"))
    svc.run_once()
    payload = build_report_payload(db, svc, config)
    gen = ReportGenerator(base_dir=BASE_DIR)
    csv_path = gen.generate_daily_csv(payload["csv_rows"])
    html_path = gen.generate_health_html(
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


def run_headless(config: dict[str, Any], db: DatabaseManager, lock: SingleInstanceLock) -> int:
    """Run monitoring & scheduling continuously without the HTTP server."""
    logger = get_logger("app")
    notif_cfg = config.get("notifications", {})
    notifier = NotificationService(
        enabled=bool(notif_cfg.get("enabled", True)),
        logger=get_logger("notifications"),
    )
    service = MonitoringService(
        db=db,
        config=config,
        notification_service=notifier,
        logger=get_logger("monitoring"),
    )
    report_gen = ReportGenerator(base_dir=BASE_DIR)
    backup_dir = BASE_DIR / config.get("paths", {}).get("backups", "backups")
    report_hour = int(config.get("intervals", {}).get("report_hour", 0))
    scheduler = SchedulerService(
        db=db,
        report_generator=report_gen,
        report_data_provider=lambda: build_report_payload(db, service, config),
        backup_dir=backup_dir,
        report_hour_local=report_hour,
        logger=get_logger("scheduler"),
    )

    stop_event = threading.Event()

    def _sig_handler(signum: int, _frame: Any) -> None:
        logger.info("Received signal %s; stopping headless monitor...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    service.start()
    scheduler.start()
    logger.info("SSD-Monitor headless mode started.")
    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=1.0)
    finally:
        service.stop(timeout=5.0)
        scheduler.stop(timeout=5.0)
        db.close()
        lock.release()
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for SSD-Monitor."""
    parser = argparse.ArgumentParser(description="SSD-Monitor Web & Storage Reliability Cockpit")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--web", action="store_true", help="Launch the FastAPI web backend (default)")
    mode_group.add_argument("--headless", action="store_true", help="Run background monitoring without HTTP server")
    mode_group.add_argument("--verify-discovery", action="store_true", help="Run read-only discovery check and exit")
    mode_group.add_argument("--report-now", action="store_true", help="Generate CSV and HTML reports now and exit")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for web mode (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Bind port for web mode (default: 8000)")
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow binding to non-loopback host addresses",
    )
    parser.add_argument("--app", action="store_true", help="Open dedicated frameless browser app window on startup")
    parser.add_argument("--tray", action="store_true", help="Show Windows system tray icon in web mode")
    args = parser.parse_args(argv)

    loopback_hosts = {"127.0.0.1", "localhost", "::1"}
    if args.host.strip().lower() not in loopback_hosts and not args.allow_remote:
        print(
            f"Refusing to bind to non-loopback host '{args.host}' without --allow-remote.",
            file=sys.stderr,
        )
        return 1

    config = load_config(CONFIG_PATH)
    log_cfg = config.get("logging", {})
    log_dir = BASE_DIR / config.get("paths", {}).get("logs", "logs")
    setup_logging(
        log_dir=log_dir,
        level=log_cfg.get("level", "INFO"),
        max_bytes=int(log_cfg.get("max_bytes", 5242880)),
        backup_count=int(log_cfg.get("backup_count", 5)),
        console=args.headless or args.verify_discovery or args.report_now,
    )

    if args.verify_discovery:
        return run_verify_discovery(config)

    db_path = BASE_DIR / config.get("paths", {}).get("database", "data/ssd_monitor.db")

    if args.report_now:
        db = DatabaseManager(db_path)
        try:
            return run_report_now(config, db)
        finally:
            db.close()

    lock = SingleInstanceLock()
    if not lock.acquire():
        print("Another SSD-Monitor instance is already running.", file=sys.stderr)
        return 1

    if args.headless:
        db = DatabaseManager(db_path)
        return run_headless(config, db, lock)

    # Default: launch FastAPI + Uvicorn (serving built frontend/dist when present)
    url = f"http://{args.host}:{args.port}"
    tray: WindowsTrayIcon | None = None
    if args.tray:
        tray = WindowsTrayIcon(url=url)
        tray.start()
    if args.app:
        threading.Timer(1.2, lambda: open_app_window(url)).start()
    try:
        uvicorn.run("backend.app:app", host=args.host, port=args.port, log_level="info")
        return 0
    except Exception as exc:
        log_essential_error("Failed to start SSD-Monitor web server: %s", exc, exc_info=True)
        return 1
    finally:
        if tray is not None:
            tray.stop()
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
