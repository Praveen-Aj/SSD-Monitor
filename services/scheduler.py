"""Daily report/backup scheduler and opt-in Windows Task Scheduler integration."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CREATE_NO_WINDOW = 0x08000000


class SchedulerService:
    """Runs daily report + DB backup jobs and manages opt-in Windows startup tasks."""

    def __init__(
        self,
        db: Any | None = None,
        report_generator: Any | None = None,
        report_data_provider: Callable[[], dict[str, Any]] | None = None,
        backup_dir: str | Path = "backups",
        report_hour_local: int = 0,
        task_name: str = "SSDMonitorStartup",
        logger: logging.Logger | None = None,
        retention_days: int = 90,
        max_backups: int = 30,
        config_provider: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self.db = db
        self.report_generator = report_generator
        self.report_data_provider = report_data_provider
        self.backup_dir = Path(backup_dir)
        self.report_hour_local = int(report_hour_local)
        self.task_name = task_name
        self.logger = logger or logging.getLogger("ssd_monitor.application")
        self.retention_days = int(retention_days)
        self.max_backups = int(max_backups)
        self.config_provider = config_provider

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_run_date: str | None = None

    def start(self) -> None:
        """Start the background daily scheduler thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="SchedulerService", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the background scheduler thread."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                now_local = datetime.now()
                today = now_local.strftime("%Y-%m-%d")
                if (
                    now_local.hour >= self.report_hour_local
                    and self._last_run_date != today
                ):
                    self.run_daily_maintenance()
                    self._last_run_date = today
            except Exception as exc:
                self.logger.error("Scheduler loop error: %s", exc, exc_info=True)
            self._stop_event.wait(timeout=60.0)

    def run_daily_maintenance(self) -> dict[str, Any]:
        """Execute daily CSV/HTML report generation and SQLite DB backup."""
        result: dict[str, Any] = {
            "timestamp_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "csv_path": None,
            "html_path": None,
            "backup_path": None,
            "errors": [],
        }

        if self.db is not None and hasattr(self.db, "backup_database"):
            try:
                self.backup_dir.mkdir(parents=True, exist_ok=True)
                bp = self.db.backup_database(str(self.backup_dir))
                result["backup_path"] = str(bp)
            except Exception as exc:
                msg = f"DB backup failed: {exc}"
                result["errors"].append(msg)
                self.logger.error(msg)

            try:
                backups = sorted(
                    self.backup_dir.glob("ssd_monitor_backup_*.db"),
                    key=lambda p: (p.stat().st_mtime, p.name),
                    reverse=True,
                )
                for old_backup in backups[self.max_backups:]:
                    old_backup.unlink(missing_ok=True)
            except Exception as exc:
                msg = f"Backup pruning failed: {exc}"
                result["errors"].append(msg)
                self.logger.error(msg)

        if self.db is not None and hasattr(self.db, "prune_old_records"):
            try:
                retention_days = self.retention_days
                if self.config_provider is not None:
                    cfg = self.config_provider() or {}
                    retention_days = int(cfg.get("retention_days", retention_days))
                result["pruned"] = self.db.prune_old_records(retention_days)
            except Exception as exc:
                msg = f"Record pruning failed: {exc}"
                result["errors"].append(msg)
                self.logger.error(msg)

        if self.report_generator is not None and self.report_data_provider is not None:
            try:
                payload = self.report_data_provider()
                csv_rows = payload.get("csv_rows", [])
                csv_path = self.report_generator.generate_daily_csv(csv_rows)
                html_path = self.report_generator.generate_health_html(
                    drive_reports=payload.get("drive_reports", []),
                    inventory=payload.get("inventory", []),
                    availability_stats=payload.get("availability_stats", {}),
                    error_reset_counts=payload.get("error_reset_counts", {}),
                    filesystem_events=payload.get("filesystem_events", []),
                    smart_rows=payload.get("smart_rows", []),
                    capacity_trends=payload.get("capacity_trends", []),
                    active_alerts=payload.get("active_alerts", []),
                )
                result["csv_path"] = str(csv_path)
                result["html_path"] = str(html_path)
            except Exception as exc:
                msg = f"Report generation failed: {exc}"
                result["errors"].append(msg)
                self.logger.error(msg)

        return result


# ---------------------------------------------------------------------------
# Opt-in Windows Task Scheduler helpers (schtasks.exe)
# ---------------------------------------------------------------------------

def is_startup_task_registered(task_name: str = "SSDMonitorStartup") -> bool:
    """Return True if the Windows Task Scheduler startup task exists."""
    try:
        proc = subprocess.run(
            ["schtasks.exe", "/Query", "/TN", task_name],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        return proc.returncode == 0
    except Exception:
        return False


def register_startup_task(
    task_name: str = "SSDMonitorStartup",
    script_path: str | Path | None = None,
    python_exe: str | Path | None = None,
) -> tuple[bool, str]:
    """Opt-in: register a Windows Task Scheduler ONLOGON task via schtasks.exe."""
    py = str(python_exe or sys.executable)
    target_script = str(Path(script_path or "main.py").resolve())
    tr_cmd = f'"{py}" "{target_script}"'

    try:
        proc = subprocess.run(
            [
                "schtasks.exe",
                "/Create",
                "/F",
                "/SC",
                "ONLOGON",
                "/TN",
                task_name,
                "/TR",
                tr_cmd,
            ],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if proc.returncode == 0:
            return True, proc.stdout.strip() or f"Registered task {task_name}"
        return False, (proc.stderr or proc.stdout).strip()
    except Exception as exc:
        return False, str(exc)


def unregister_startup_task(task_name: str = "SSDMonitorStartup") -> tuple[bool, str]:
    """Opt-in: remove the Windows Task Scheduler startup task via schtasks.exe."""
    try:
        proc = subprocess.run(
            ["schtasks.exe", "/Delete", "/F", "/TN", task_name],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if proc.returncode == 0:
            return True, proc.stdout.strip() or f"Unregistered task {task_name}"
        return False, (proc.stderr or proc.stdout).strip()
    except Exception as exc:
        return False, str(exc)
