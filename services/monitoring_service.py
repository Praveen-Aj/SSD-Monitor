"""Independent, exception-isolated monitoring worker threads and UI queue bridge."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from core.alert_manager import AlertManager
from core.device_manager import DeviceManager
from core.disk_monitor import DiskMonitor
from core.event_monitor import EventMonitor
from core.filesystem_monitor import FilesystemMonitor
from core.health_analyzer import HealthAnalyzer
from core.smart_monitor import SMARTMonitor
from core.usb_monitor import USBMonitor


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class MonitoringService:
    """Orchestrates independent daemon workers for all storage telemetry streams."""

    def __init__(
        self,
        db: Any | None = None,
        config: dict[str, Any] | None = None,
        ui_queue: queue.Queue[dict[str, Any]] | None = None,
        notification_service: Any | None = None,
        logger: logging.Logger | None = None,
        device_manager: DeviceManager | None = None,
        disk_monitor: DiskMonitor | None = None,
        event_monitor: EventMonitor | None = None,
        filesystem_monitor: FilesystemMonitor | None = None,
        smart_monitor: SMARTMonitor | None = None,
        usb_monitor: USBMonitor | None = None,
        health_analyzer: HealthAnalyzer | None = None,
        alert_manager: AlertManager | None = None,
    ) -> None:
        self.db = db
        self.config = config or {}
        self.ui_queue = ui_queue
        self.notification_service = notification_service
        self.logger = logger or logging.getLogger("ssd_monitor.monitoring")

        target_drives = self.config.get("target_drives", ["C", "E", "F"])
        intervals = self.config.get("intervals", {})

        self.intervals: dict[str, float] = {
            "availability": float(intervals.get("availability", 15)),
            "disk": float(intervals.get("disk", 30)),
            "events": float(intervals.get("events", 10)),
            "filesystem": float(intervals.get("filesystem", 60)),
            "smart": float(intervals.get("smart", 300)),
            "usb": float(intervals.get("usb", intervals.get("availability", 15))),
            "health_eval": float(intervals.get("health_eval", 15)),
        }

        self.device_manager = device_manager or DeviceManager(db=db, target_drives=target_drives)
        self.disk_monitor = disk_monitor or DiskMonitor(db=db, target_drives=target_drives)
        self.event_monitor = event_monitor or EventMonitor(db=db)
        self.filesystem_monitor = filesystem_monitor or FilesystemMonitor(db=db, target_drives=target_drives)
        self.smart_monitor = smart_monitor or SMARTMonitor(db=db)
        self.usb_monitor = usb_monitor or USBMonitor(db=db, target_drives=[d for d in target_drives if d.upper() != "C"])

        self.health_analyzer = health_analyzer or HealthAnalyzer(config=self.config)
        self.alert_manager = alert_manager or AlertManager(
            db=db,
            config=self.config,
            notify_callback=self._on_new_alert,
        )

        self._stop_event = threading.Event()
        self._threads: dict[str, threading.Thread] = {}
        self._state_lock = threading.RLock()
        self._run_once_lock = threading.Lock()

        self._devices: list[dict[str, Any]] = []
        self._volumes: list[dict[str, Any]] = []
        self._smart_by_uid: dict[str, dict[str, Any]] = {}
        self._recent_events: list[dict[str, Any]] = []
        self._recent_usb_events: list[dict[str, Any]] = []
        self._health_reports: dict[str, dict[str, Any]] = {}
        self._worker_status: dict[str, dict[str, Any]] = {
            name: {
                "ok": True,
                "last_poll_utc": None,
                "last_success_utc": None,
                "last_run_utc": None,
                "last_error": None,
                "error_count": 0,
                "interval_sec": interval,
                "running": False,
                "duration_ms": None,
            }
            for name, interval in self.intervals.items()
        }
        self._last_logged_errors: dict[str, str] = {}

    def _on_new_alert(self, alert: Any) -> None:
        if self.notification_service is not None:
            notif_cfg = self.config.get("notifications", {})
            sev = str(getattr(alert, "severity", "INFO")).upper()
            should_toast = (
                (sev == "CRITICAL" and notif_cfg.get("toast_on_critical", True))
                or (sev in ("WARNING", "DEGRADED") and notif_cfg.get("toast_on_warning", False))
            )
            if should_toast:
                self.notification_service.notify(
                    title=str(getattr(alert, "title", "SSD Monitor Alert")),
                    message=str(getattr(alert, "message", "")),
                    severity=sev,
                )

    def _push_ui(self, msg_type: str, payload: dict[str, Any]) -> None:
        if self.ui_queue is None:
            return
        try:
            self.ui_queue.put_nowait({"type": msg_type, "timestamp_utc": _utc_now_iso(), **payload})
        except queue.Full:
            pass

    def start(self) -> None:
        """Start all independent daemon worker threads."""
        if self._threads and any(t.is_alive() for t in self._threads.values()):
            return
        self._stop_event.clear()

        # Seed devices table before concurrent workers (availability/smart) run
        # to avoid first-tick FOREIGN KEY races on a brand-new database.
        try:
            self._poll_disk()
        except Exception as exc:
            self.logger.warning("Initial disk discovery before worker start failed: %s", exc)

        workers: list[tuple[str, Callable[[], None], float]] = [
            ("availability", self._poll_availability, self.intervals["availability"]),
            ("disk", self._poll_disk, self.intervals["disk"]),
            ("events", self._poll_events, self.intervals["events"]),
            ("filesystem", self._poll_filesystem, self.intervals["filesystem"]),
            ("smart", self._poll_smart, self.intervals["smart"]),
            ("usb", self._poll_usb, self.intervals["usb"]),
            ("health_eval", self._evaluate_health_and_alerts, self.intervals["health_eval"]),
        ]

        for name, fn, interval in workers:
            t = threading.Thread(
                target=self._worker_loop,
                args=(name, fn, interval),
                name=f"Worker-{name}",
                daemon=True,
            )
            self._threads[name] = t
            t.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Signal all worker threads to stop and wait briefly for exit."""
        self._stop_event.set()
        for t in self._threads.values():
            if t.is_alive():
                t.join(timeout=timeout)
        with self._state_lock:
            for status in self._worker_status.values():
                status["running"] = False

    def _worker_loop(self, name: str, fn: Callable[[], None], interval_sec: float) -> None:
        """Exception-isolated worker loop: one failure never kills other workers."""
        with self._state_lock:
            entry = self._worker_status.setdefault(
                name,
                {
                    "ok": True,
                    "last_poll_utc": None,
                    "last_success_utc": None,
                    "last_run_utc": None,
                    "last_error": None,
                    "error_count": 0,
                    "interval_sec": interval_sec,
                    "running": True,
                    "duration_ms": None,
                },
            )
            entry["running"] = True
            entry["interval_sec"] = self.intervals.get(name, interval_sec)

        while not self._stop_event.is_set():
            started = time.monotonic()
            poll_ts = _utc_now_iso()
            try:
                fn()
                duration_ms = int((time.monotonic() - started) * 1000)
                with self._state_lock:
                    prev = self._worker_status.get(name, {})
                    if self._last_logged_errors.pop(name, None) is not None:
                        self.logger.info("Worker '%s' recovered after previous error.", name)
                    self._worker_status[name] = {
                        "ok": True,
                        "last_poll_utc": poll_ts,
                        "last_success_utc": poll_ts,
                        "last_run_utc": poll_ts,
                        "last_error": None,
                        "error_count": int(prev.get("error_count", 0)),
                        "interval_sec": self.intervals.get(name, interval_sec),
                        "running": not self._stop_event.is_set(),
                        "duration_ms": duration_ms,
                    }
            except Exception as exc:
                err_str = str(exc)
                duration_ms = int((time.monotonic() - started) * 1000)
                is_duplicate_err = False
                with self._state_lock:
                    prev = self._worker_status.get(name, {})
                    error_count = int(prev.get("error_count", 0)) + 1
                    if self._last_logged_errors.get(name) == err_str:
                        is_duplicate_err = True
                    else:
                        self._last_logged_errors[name] = err_str
                    self._worker_status[name] = {
                        "ok": False,
                        "last_poll_utc": poll_ts,
                        "last_success_utc": prev.get("last_success_utc"),
                        "last_run_utc": poll_ts,
                        "last_error": err_str,
                        "error_count": error_count,
                        "interval_sec": self.intervals.get(name, interval_sec),
                        "running": not self._stop_event.is_set(),
                        "duration_ms": duration_ms,
                    }

                if is_duplicate_err:
                    self.logger.debug("Worker '%s' repeated error (suppressed): %s", name, err_str)
                else:
                    self.logger.error("Worker '%s' failed: %s", name, err_str, exc_info=True)
                    if self.db is not None and hasattr(self.db, "log_app_error"):
                        try:
                            self.db.log_app_error(f"Worker:{name}", err_str)
                        except Exception:
                            pass
                self._push_ui("worker_error", {"worker": name, "error": err_str})

            wait_sec = self.intervals.get(name, interval_sec)
            self._stop_event.wait(timeout=max(0.5, float(wait_sec)))

        with self._state_lock:
            if name in self._worker_status:
                self._worker_status[name]["running"] = False

    def run_once(self) -> dict[str, Any]:
        """Run one synchronous pass across all monitors (coalescing concurrent calls)."""
        if not self._run_once_lock.acquire(blocking=False):
            return self.get_latest_state()
        try:
            for name, fn in (
                ("disk", self._poll_disk),
                ("availability", self._poll_availability),
                ("filesystem", self._poll_filesystem),
                ("events", self._poll_events),
                ("usb", self._poll_usb),
                ("smart", self._poll_smart),
                ("health_eval", self._evaluate_health_and_alerts),
            ):
                try:
                    fn()
                except Exception as exc:
                    self.logger.error("run_once step '%s' failed: %s", name, exc, exc_info=True)
        finally:
            self._run_once_lock.release()
        return self.get_latest_state()

    def _poll_availability(self) -> None:
        res = self.disk_monitor.poll()
        if isinstance(res, dict) and res.get("ok"):
            self._push_ui("availability_update", {"target_status": res.get("target_status", {})})

    def _poll_disk(self) -> None:
        inv = self.device_manager.discover_all(persist=True)
        if isinstance(inv, dict) and inv.get("ok"):
            with self._state_lock:
                self._devices = list(inv.get("devices", []))
                self._volumes = list(inv.get("volumes", []))
                devices_snap = list(self._devices)
                volumes_snap = list(self._volumes)
            self._push_ui("disk_update", {"devices": devices_snap, "volumes": volumes_snap})

    def _poll_events(self) -> None:
        with self._state_lock:
            devices = list(self._devices)
            volumes = list(self._volumes)
        res = self.event_monitor.poll(devices=devices, volumes=volumes)
        if isinstance(res, dict) and res.get("ok"):
            new_evts = list(res.get("events", []))
            if new_evts:
                with self._state_lock:
                    self._recent_events = (new_evts + self._recent_events)[:500]
                self._push_ui("events_update", {"events": new_evts})

    def _poll_filesystem(self) -> None:
        res = self.filesystem_monitor.poll()
        if isinstance(res, dict) and res.get("ok"):
            vols = list(res.get("volumes", []))
            with self._state_lock:
                self._volumes = vols
            self._push_ui("filesystem_update", {"volumes": vols})

    def _poll_smart(self) -> None:
        res = self.smart_monitor.poll()
        if isinstance(res, dict) and res.get("ok"):
            snaps = list(res.get("snapshots", []))
            with self._state_lock:
                for s in snaps:
                    uid = str(s.get("hardware_uid") or "")
                    if uid:
                        self._smart_by_uid[uid] = s
            self._push_ui("smart_update", {"snapshots": snaps})

    def _poll_usb(self) -> None:
        with self._state_lock:
            devices = list(self._devices)
            events = list(self._recent_events[:50])
        res = self.usb_monitor.poll(inventory_devices=devices, recent_events=events)
        if isinstance(res, dict) and res.get("ok"):
            usb_evts = list(res.get("usb_events", []))
            if usb_evts:
                with self._state_lock:
                    self._recent_usb_events = (usb_evts + self._recent_usb_events)[:200]
                self._push_ui("usb_update", {"usb_events": usb_evts})

    def _evaluate_health_and_alerts(self) -> None:
        with self._state_lock:
            devices = list(self._devices)
            volumes = list(self._volumes)
            smart_map = dict(self._smart_by_uid)
            events = list(self._recent_events)
            usb_events = list(self._recent_usb_events)

        if not devices and self.db is not None and hasattr(self.db, "get_devices"):
            devices = self.db.get_devices()
        if not volumes and self.db is not None and hasattr(self.db, "get_volumes"):
            volumes = self.db.get_volumes()

        reports: dict[str, dict[str, Any]] = {}
        for dev in devices:
            uid = str(dev.get("hardware_uid") or "")
            if not uid:
                continue
            dev_vols = [v for v in volumes if v.get("hardware_uid") == uid]
            dev_smart = smart_map.get(uid)
            if dev_smart is None and self.db is not None and hasattr(self.db, "get_latest_smart"):
                rows = self.db.get_latest_smart(hardware_uid=uid)
                if rows:
                    dev_smart = rows[0]

            dev_events = [
                e for e in events
                if e.get("hardware_uid") == uid or e.get("correlation_confidence") in ("UNMAPPED", "POSSIBLE")
            ]
            dev_usb = [u for u in usb_events if u.get("hardware_uid") == uid]

            rep = self.health_analyzer.analyze_drive(
                device=dev,
                volumes=dev_vols,
                smart=dev_smart,
                events=dev_events,
                usb_events=dev_usb,
            )
            reports[uid] = rep.to_dict()

            self.alert_manager.evaluate_drive(
                device=dev,
                volumes=dev_vols,
                smart=dev_smart,
                events=dev_events,
                usb_events=dev_usb,
            )

        with self._state_lock:
            self._health_reports = reports

        alerts = self.alert_manager.get_alerts()
        self._push_ui(
            "health_update",
            {"reports": reports, "alerts": alerts, "devices": devices, "volumes": volumes},
        )

    @staticmethod
    def _clamp_interval(value: Any, min_sec: float = 5.0, max_sec: float = 86400.0) -> float:
        return max(min_sec, min(max_sec, float(value)))

    def update_intervals(self, intervals: dict[str, Any]) -> None:
        """Update worker polling intervals at runtime with safe min/max bounds."""
        with self._state_lock:
            for key in ("availability", "disk", "events", "filesystem", "smart", "usb"):
                if key in intervals and intervals[key] is not None:
                    self.intervals[key] = self._clamp_interval(intervals[key], 5.0, 86400.0)
            if (
                "usb" not in intervals or intervals["usb"] is None
            ) and "availability" in intervals and intervals["availability"] is not None:
                self.intervals["usb"] = self.intervals["availability"]
            if "health_eval" in intervals and intervals["health_eval"] is not None:
                self.intervals["health_eval"] = self._clamp_interval(intervals["health_eval"], 2.0, 86400.0)
            for name, status in self._worker_status.items():
                if name in self.intervals:
                    status["interval_sec"] = self.intervals[name]

    def get_worker_status(self) -> dict[str, dict[str, Any]]:
        """Return a thread-safe copy of per-worker status telemetry."""
        with self._state_lock:
            result: dict[str, dict[str, Any]] = {}
            for name, status in self._worker_status.items():
                thread = self._threads.get(name)
                is_running = bool(thread is not None and thread.is_alive() and not self._stop_event.is_set())
                item = dict(status)
                item["running"] = is_running
                item["interval_sec"] = self.intervals.get(name, item.get("interval_sec", 0.0))
                result[name] = item
            return result

    def get_latest_state(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of the current monitoring state."""
        with self._state_lock:
            return {
                "devices": list(self._devices),
                "volumes": list(self._volumes),
                "smart": dict(self._smart_by_uid),
                "events": list(self._recent_events),
                "usb_events": list(self._recent_usb_events),
                "health_reports": dict(self._health_reports),
                "alerts": self.alert_manager.get_alerts(),
                "worker_status": self.get_worker_status(),
            }
