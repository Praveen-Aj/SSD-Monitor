"""Thread-safe SQLite database manager using WAL mode for SSD-Monitor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any

from utils.helpers import safe_float, safe_int, utc_now_iso

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS devices (
    hardware_uid TEXT PRIMARY KEY,
    uid_confidence TEXT NOT NULL,
    friendly_name TEXT,
    model TEXT,
    serial_number TEXT,
    bus_type TEXT,
    media_type TEXT,
    size_bytes INTEGER,
    disk_number INTEGER,
    pnp_device_id TEXT,
    usb_vid TEXT,
    usb_pid TEXT,
    usb_parent_id TEXT,
    driver_name TEXT,
    driver_version TEXT,
    is_connected INTEGER NOT NULL DEFAULT 1,
    is_target INTEGER NOT NULL DEFAULT 0,
    first_seen_utc TEXT NOT NULL,
    last_seen_utc TEXT NOT NULL,
    metadata_json TEXT
);

CREATE TABLE IF NOT EXISTS volumes (
    volume_uid TEXT PRIMARY KEY,
    hardware_uid TEXT REFERENCES devices(hardware_uid) ON DELETE SET NULL,
    drive_letter TEXT,
    label TEXT,
    filesystem TEXT,
    total_bytes INTEGER,
    free_bytes INTEGER,
    used_bytes INTEGER,
    used_pct REAL,
    health_status TEXT,
    operational_status TEXT,
    is_mounted INTEGER NOT NULL DEFAULT 1,
    last_seen_utc TEXT NOT NULL,
    metadata_json TEXT
);

CREATE TABLE IF NOT EXISTS monitoring_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    hardware_uid TEXT REFERENCES devices(hardware_uid) ON DELETE SET NULL,
    drive_letter TEXT,
    disk_number INTEGER,
    availability_status TEXT,
    operational_status TEXT,
    health_status TEXT,
    total_bytes INTEGER,
    free_bytes INTEGER,
    used_bytes INTEGER,
    used_pct REAL,
    is_connected INTEGER,
    raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_snapshots_time ON monitoring_snapshots(timestamp_utc DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_uid ON monitoring_snapshots(hardware_uid, timestamp_utc DESC);

CREATE TABLE IF NOT EXISTS windows_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    event_id INTEGER NOT NULL,
    level TEXT,
    time_created_utc TEXT NOT NULL,
    captured_utc TEXT NOT NULL,
    message TEXT,
    correlation_status TEXT,
    hardware_uid TEXT REFERENCES devices(hardware_uid) ON DELETE SET NULL,
    drive_letter TEXT,
    disk_number INTEGER,
    correlation_reason TEXT,
    raw_xml TEXT,
    UNIQUE(provider, record_id)
);
CREATE INDEX IF NOT EXISTS idx_events_time ON windows_events(time_created_utc DESC);
CREATE INDEX IF NOT EXISTS idx_events_provider ON windows_events(provider, record_id DESC);

CREATE TABLE IF NOT EXISTS usb_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    event_type TEXT NOT NULL,
    hardware_uid TEXT REFERENCES devices(hardware_uid) ON DELETE SET NULL,
    pnp_device_id TEXT,
    vid TEXT,
    pid TEXT,
    drive_letter TEXT,
    description TEXT,
    unexpected_removal INTEGER NOT NULL DEFAULT 0,
    details_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_usb_time ON usb_history(timestamp_utc DESC);

CREATE TABLE IF NOT EXISTS smart_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    hardware_uid TEXT NOT NULL REFERENCES devices(hardware_uid) ON DELETE CASCADE,
    query_status TEXT NOT NULL,
    temperature_c REAL,
    wear_pct REAL,
    read_errors_total INTEGER,
    read_errors_uncorrected INTEGER,
    write_errors_total INTEGER,
    write_errors_uncorrected INTEGER,
    power_on_hours INTEGER,
    start_stop_cycles INTEGER,
    raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_smart_uid_time ON smart_snapshots(hardware_uid, timestamp_utc DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_key TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    hardware_uid TEXT REFERENCES devices(hardware_uid) ON DELETE SET NULL,
    drive_letter TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    first_seen_utc TEXT NOT NULL,
    last_seen_utc TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    acknowledged_utc TEXT,
    resolved_utc TEXT,
    metadata_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status, last_seen_utc DESC);

CREATE TABLE IF NOT EXISTS application_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    module TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    traceback TEXT,
    context_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_app_errors_time ON application_errors(timestamp_utc DESC);

CREATE TABLE IF NOT EXISTS config_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    changed_by TEXT,
    config_json TEXT NOT NULL,
    summary TEXT
);

CREATE TABLE IF NOT EXISTS event_watermarks (
    provider TEXT PRIMARY KEY,
    last_record_id INTEGER NOT NULL,
    updated_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_utc TEXT NOT NULL
);
"""


class DatabaseManager:
    """Thread-safe SQLite persistence layer for SSD-Monitor."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        try:
            self._configure_connection()
            self._init_schema()
        except Exception:
            self._conn.close()
            raise

    def _configure_connection(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.execute("PRAGMA busy_timeout=5000;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA_SQL)
            now = utc_now_iso()
            migrations = [
                (1, "initial_schema"),
                (2, "api_query_helpers"),
            ]
            for version, name in migrations:
                self._conn.execute(
                    "INSERT OR IGNORE INTO schema_migrations (version, name, applied_utc) VALUES (?, ?, ?)",
                    (version, name, now),
                )
            self._conn.commit()

    def get_schema_migrations(self) -> list[dict[str, Any]]:
        """Return applied schema migration records ordered by version."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT version, name, applied_utc FROM schema_migrations ORDER BY version ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def close(self) -> None:
        """Close the SQLite connection."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()

    def __enter__(self) -> DatabaseManager:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def upsert_device(self, device: dict[str, Any]) -> str:
        """Insert or update a physical storage device record. Returns hardware_uid."""
        now = utc_now_iso()
        hardware_uid = str(device["hardware_uid"])
        metadata = _dump_json(device.get("metadata") or device.get("metadata_json"))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO devices (
                    hardware_uid, uid_confidence, friendly_name, model, serial_number,
                    bus_type, media_type, size_bytes, disk_number, pnp_device_id,
                    usb_vid, usb_pid, usb_parent_id, driver_name, driver_version,
                    is_connected, is_target, first_seen_utc, last_seen_utc, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(hardware_uid) DO UPDATE SET
                    uid_confidence = excluded.uid_confidence,
                    friendly_name = COALESCE(excluded.friendly_name, devices.friendly_name),
                    model = COALESCE(excluded.model, devices.model),
                    serial_number = COALESCE(excluded.serial_number, devices.serial_number),
                    bus_type = COALESCE(excluded.bus_type, devices.bus_type),
                    media_type = COALESCE(excluded.media_type, devices.media_type),
                    size_bytes = COALESCE(excluded.size_bytes, devices.size_bytes),
                    disk_number = excluded.disk_number,
                    pnp_device_id = COALESCE(excluded.pnp_device_id, devices.pnp_device_id),
                    usb_vid = COALESCE(excluded.usb_vid, devices.usb_vid),
                    usb_pid = COALESCE(excluded.usb_pid, devices.usb_pid),
                    usb_parent_id = COALESCE(excluded.usb_parent_id, devices.usb_parent_id),
                    driver_name = COALESCE(excluded.driver_name, devices.driver_name),
                    driver_version = COALESCE(excluded.driver_version, devices.driver_version),
                    is_connected = excluded.is_connected,
                    is_target = excluded.is_target,
                    last_seen_utc = excluded.last_seen_utc,
                    metadata_json = COALESCE(excluded.metadata_json, devices.metadata_json)
                """,
                (
                    hardware_uid,
                    str(device.get("uid_confidence", "LOW")),
                    device.get("friendly_name"),
                    device.get("model"),
                    device.get("serial_number"),
                    device.get("bus_type"),
                    device.get("media_type"),
                    safe_int(device.get("size_bytes")),
                    safe_int(device.get("disk_number")),
                    device.get("pnp_device_id"),
                    device.get("usb_vid"),
                    device.get("usb_pid"),
                    device.get("usb_parent_id"),
                    device.get("driver_name"),
                    device.get("driver_version"),
                    1 if device.get("is_connected", True) else 0,
                    1 if device.get("is_target", False) else 0,
                    device.get("first_seen_utc") or now,
                    device.get("last_seen_utc") or now,
                    metadata,
                ),
            )
            self._conn.commit()
        return hardware_uid

    def upsert_volume(self, volume: dict[str, Any]) -> str:
        """Insert or update a logical volume record. Returns volume_uid."""
        now = utc_now_iso()
        volume_uid = str(
            volume.get("volume_uid")
            or volume.get("drive_letter")
            or volume.get("path")
            or "UNKNOWN_VOLUME"
        )
        metadata = _dump_json(volume.get("metadata") or volume.get("metadata_json"))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO volumes (
                    volume_uid, hardware_uid, drive_letter, label, filesystem,
                    total_bytes, free_bytes, used_bytes, used_pct,
                    health_status, operational_status, is_mounted, last_seen_utc, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(volume_uid) DO UPDATE SET
                    hardware_uid = COALESCE(excluded.hardware_uid, volumes.hardware_uid),
                    drive_letter = COALESCE(excluded.drive_letter, volumes.drive_letter),
                    label = COALESCE(excluded.label, volumes.label),
                    filesystem = COALESCE(excluded.filesystem, volumes.filesystem),
                    total_bytes = excluded.total_bytes,
                    free_bytes = excluded.free_bytes,
                    used_bytes = excluded.used_bytes,
                    used_pct = excluded.used_pct,
                    health_status = excluded.health_status,
                    operational_status = excluded.operational_status,
                    is_mounted = excluded.is_mounted,
                    last_seen_utc = excluded.last_seen_utc,
                    metadata_json = COALESCE(excluded.metadata_json, volumes.metadata_json)
                """,
                (
                    volume_uid,
                    volume.get("hardware_uid"),
                    volume.get("drive_letter"),
                    volume.get("label"),
                    volume.get("filesystem"),
                    safe_int(volume.get("total_bytes")),
                    safe_int(volume.get("free_bytes")),
                    safe_int(volume.get("used_bytes")),
                    safe_float(volume.get("used_pct")),
                    volume.get("health_status"),
                    volume.get("operational_status"),
                    1 if volume.get("is_mounted", True) else 0,
                    volume.get("last_seen_utc") or now,
                    metadata,
                ),
            )
            self._conn.commit()
        return volume_uid

    def insert_snapshot(self, snapshot: dict[str, Any]) -> int:
        """Insert a periodic monitoring snapshot. Returns the new row ID."""
        now = utc_now_iso()
        raw_json = _dump_json(snapshot.get("raw") or snapshot.get("raw_json"))
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO monitoring_snapshots (
                    timestamp_utc, hardware_uid, drive_letter, disk_number,
                    availability_status, operational_status, health_status,
                    total_bytes, free_bytes, used_bytes, used_pct, is_connected, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.get("timestamp_utc") or now,
                    snapshot.get("hardware_uid"),
                    snapshot.get("drive_letter"),
                    safe_int(snapshot.get("disk_number")),
                    snapshot.get("availability_status"),
                    snapshot.get("operational_status"),
                    snapshot.get("health_status"),
                    safe_int(snapshot.get("total_bytes")),
                    safe_int(snapshot.get("free_bytes")),
                    safe_int(snapshot.get("used_bytes")),
                    safe_float(snapshot.get("used_pct")),
                    None if snapshot.get("is_connected") is None else (1 if snapshot["is_connected"] else 0),
                    raw_json,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def insert_event(self, event: dict[str, Any]) -> bool:
        """Insert a Windows Event Log record. Returns True if newly inserted, False if duplicate."""
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO windows_events (
                    provider, record_id, event_id, level, time_created_utc,
                    captured_utc, message, correlation_status, hardware_uid,
                    drive_letter, disk_number, correlation_reason, raw_xml
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(event["provider"]),
                    int(event["record_id"]),
                    int(event["event_id"]),
                    event.get("level"),
                    str(event.get("time_created_utc") or now),
                    event.get("captured_utc") or now,
                    event.get("message"),
                    event.get("correlation_status"),
                    event.get("hardware_uid"),
                    event.get("drive_letter"),
                    safe_int(event.get("disk_number")),
                    event.get("correlation_reason"),
                    event.get("raw_xml"),
                ),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def resolve_benign_ntfs98_alerts(self) -> list[str]:
        """Safely and auditably resolve historical false-positive NTFS Event 98 healthy alerts.

        Never deletes any windows_events or genuine alerts.
        """
        now = utc_now_iso()
        resolved_keys: list[str] = []
        audit_note = " [AUTO-RESOLVED: Benign NTFS Event 98 volume healthy report]"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, alert_key, message FROM alerts
                WHERE status IN ('ACTIVE', 'ACKNOWLEDGED')
                  AND (alert_key LIKE '%:EVENT:%:98' OR title LIKE '%Event 98%')
                  AND (LOWER(message) LIKE '%is healthy%' OR LOWER(message) LIKE '%no action is needed%')
                """
            ).fetchall()
            for r in rows:
                msg = str(r["message"] or "")
                new_msg = msg if audit_note in msg else f"{msg}{audit_note}"
                self._conn.execute(
                    "UPDATE alerts SET status = 'RESOLVED', resolved_utc = ?, message = ? WHERE id = ?",
                    (now, new_msg, r["id"]),
                )
                resolved_keys.append(str(r["alert_key"]))
            if resolved_keys:
                self._conn.commit()
        return resolved_keys

    def get_watermark(self, provider: str) -> int | None:
        """Return the last processed RecordId for a Windows event provider, or None."""
        with self._lock:
            row = self._conn.execute(
                "SELECT last_record_id FROM event_watermarks WHERE provider = ?",
                (provider,),
            ).fetchone()
            return int(row["last_record_id"]) if row is not None else None

    def set_watermark(self, provider: str, last_record_id: int) -> None:
        """Persist the last processed RecordId for a Windows event provider."""
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO event_watermarks (provider, last_record_id, updated_utc)
                VALUES (?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    last_record_id = excluded.last_record_id,
                    updated_utc = excluded.updated_utc
                """,
                (provider, int(last_record_id), now),
            )
            self._conn.commit()

    def insert_usb_event(self, usb_event: dict[str, Any]) -> int:
        """Insert a USB lifecycle event (arrival, removal, reset, re-enumeration)."""
        now = utc_now_iso()
        details_json = _dump_json(usb_event.get("details") or usb_event.get("details_json"))
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO usb_history (
                    timestamp_utc, event_type, hardware_uid, pnp_device_id,
                    vid, pid, drive_letter, description, unexpected_removal, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usb_event.get("timestamp_utc") or now,
                    str(usb_event["event_type"]),
                    usb_event.get("hardware_uid"),
                    usb_event.get("pnp_device_id"),
                    usb_event.get("vid"),
                    usb_event.get("pid"),
                    usb_event.get("drive_letter"),
                    usb_event.get("description"),
                    1 if usb_event.get("unexpected_removal", False) else 0,
                    details_json,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def insert_smart_snapshot(self, smart: dict[str, Any]) -> int:
        """Insert a SMART reliability snapshot, strictly preserving NULL vs 0."""
        now = utc_now_iso()
        raw_json = _dump_json(smart.get("raw") or smart.get("raw_json"))
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO smart_snapshots (
                    timestamp_utc, hardware_uid, query_status, temperature_c, wear_pct,
                    read_errors_total, read_errors_uncorrected,
                    write_errors_total, write_errors_uncorrected,
                    power_on_hours, start_stop_cycles, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    smart.get("timestamp_utc") or now,
                    str(smart["hardware_uid"]),
                    str(smart.get("query_status", "OK")),
                    safe_float(smart.get("temperature_c")),
                    safe_float(smart.get("wear_pct")),
                    safe_int(smart.get("read_errors_total")),
                    safe_int(smart.get("read_errors_uncorrected")),
                    safe_int(smart.get("write_errors_total")),
                    safe_int(smart.get("write_errors_uncorrected")),
                    safe_int(smart.get("power_on_hours")),
                    safe_int(smart.get("start_stop_cycles")),
                    raw_json,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def upsert_alert(self, alert: dict[str, Any]) -> int:
        """Insert or group an alert by alert_key, incrementing occurrence_count."""
        now = utc_now_iso()
        alert_key = str(alert["alert_key"])
        metadata_json = _dump_json(alert.get("metadata") or alert.get("metadata_json"))
        ts = alert.get("timestamp_utc") or now
        with self._lock:
            existing = self._conn.execute(
                "SELECT id, status FROM alerts WHERE alert_key = ?",
                (alert_key,),
            ).fetchone()
            if existing is None:
                cur = self._conn.execute(
                    """
                    INSERT INTO alerts (
                        alert_key, category, severity, title, message,
                        hardware_uid, drive_letter, status,
                        first_seen_utc, last_seen_utc, occurrence_count, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        alert_key,
                        str(alert.get("category", "GENERAL")),
                        str(alert.get("severity", "WARNING")),
                        str(alert.get("title", alert_key)),
                        str(alert.get("message", "")),
                        alert.get("hardware_uid"),
                        alert.get("drive_letter"),
                        str(alert.get("status", "ACTIVE")),
                        ts,
                        ts,
                        metadata_json,
                    ),
                )
                self._conn.commit()
                return int(cur.lastrowid)

            new_status = "ACTIVE" if existing["status"] == "RESOLVED" else existing["status"]
            resolved_utc = None if existing["status"] == "RESOLVED" else None
            self._conn.execute(
                """
                UPDATE alerts SET
                    category = ?,
                    severity = ?,
                    title = ?,
                    message = ?,
                    hardware_uid = COALESCE(?, hardware_uid),
                    drive_letter = COALESCE(?, drive_letter),
                    status = ?,
                    last_seen_utc = ?,
                    occurrence_count = occurrence_count + 1,
                    resolved_utc = CASE WHEN ? = 'ACTIVE' THEN NULL ELSE resolved_utc END,
                    metadata_json = COALESCE(?, metadata_json)
                WHERE id = ?
                """,
                (
                    str(alert.get("category", "GENERAL")),
                    str(alert.get("severity", "WARNING")),
                    str(alert.get("title", alert_key)),
                    str(alert.get("message", "")),
                    alert.get("hardware_uid"),
                    alert.get("drive_letter"),
                    new_status,
                    ts,
                    new_status,
                    metadata_json,
                    int(existing["id"]),
                ),
            )
            self._conn.commit()
            return int(existing["id"])

    def acknowledge_alert(self, alert_identifier: int | str) -> bool:
        """Mark an alert (by numeric id or alert_key) as ACKNOWLEDGED."""
        now = utc_now_iso()
        with self._lock:
            if isinstance(alert_identifier, int):
                cur = self._conn.execute(
                    "UPDATE alerts SET status = 'ACKNOWLEDGED', acknowledged_utc = ? WHERE id = ? AND status = 'ACTIVE'",
                    (now, alert_identifier),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE alerts SET status = 'ACKNOWLEDGED', acknowledged_utc = ? WHERE alert_key = ? AND status = 'ACTIVE'",
                    (now, str(alert_identifier)),
                )
            self._conn.commit()
            return cur.rowcount > 0

    def resolve_benign_ntfs98_alerts(self) -> list[str]:
        """Safely and auditably resolve historical false-positive NTFS Event 98 healthy alerts.

        Never deletes any windows_events or genuine alerts.
        """
        now = utc_now_iso()
        resolved_keys: list[str] = []
        audit_note = " [AUTO-RESOLVED: Benign NTFS Event 98 volume healthy report]"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, alert_key, message FROM alerts
                WHERE status IN ('ACTIVE', 'ACKNOWLEDGED')
                  AND (alert_key LIKE '%:EVENT:%:98' OR title LIKE '%Event 98%')
                  AND (LOWER(message) LIKE '%is healthy%' OR LOWER(message) LIKE '%no action is needed%')
                """
            ).fetchall()
            for r in rows:
                msg = str(r["message"] or "")
                new_msg = msg if audit_note in msg else f"{msg}{audit_note}"
                self._conn.execute(
                    "UPDATE alerts SET status = 'RESOLVED', resolved_utc = ?, message = ? WHERE id = ?",
                    (now, new_msg, r["id"]),
                )
                resolved_keys.append(str(r["alert_key"]))
            if resolved_keys:
                self._conn.commit()
        return resolved_keys

    def resolve_alert(self, alert_identifier: int | str) -> bool:
        """Mark an alert (by numeric id or alert_key) as RESOLVED."""
        now = utc_now_iso()
        with self._lock:
            if isinstance(alert_identifier, int):
                cur = self._conn.execute(
                    "UPDATE alerts SET status = 'RESOLVED', resolved_utc = ? WHERE id = ? AND status != 'RESOLVED'",
                    (now, alert_identifier),
                )
            else:
                cur = self._conn.execute(
                    "UPDATE alerts SET status = 'RESOLVED', resolved_utc = ? WHERE alert_key = ? AND status != 'RESOLVED'",
                    (now, str(alert_identifier)),
                )
            self._conn.commit()
            return cur.rowcount > 0

    def resolve_benign_ntfs98_alerts(self) -> list[str]:
        """Safely and auditably resolve historical false-positive NTFS Event 98 healthy alerts.

        Never deletes any windows_events or genuine alerts.
        """
        now = utc_now_iso()
        resolved_keys: list[str] = []
        audit_note = " [AUTO-RESOLVED: Benign NTFS Event 98 volume healthy report]"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, alert_key, message FROM alerts
                WHERE status IN ('ACTIVE', 'ACKNOWLEDGED')
                  AND (alert_key LIKE '%:EVENT:%:98' OR title LIKE '%Event 98%')
                  AND (LOWER(message) LIKE '%is healthy%' OR LOWER(message) LIKE '%no action is needed%')
                """
            ).fetchall()
            for r in rows:
                msg = str(r["message"] or "")
                new_msg = msg if audit_note in msg else f"{msg}{audit_note}"
                self._conn.execute(
                    "UPDATE alerts SET status = 'RESOLVED', resolved_utc = ?, message = ? WHERE id = ?",
                    (now, new_msg, r["id"]),
                )
                resolved_keys.append(str(r["alert_key"]))
            if resolved_keys:
                self._conn.commit()
        return resolved_keys

    def get_devices(self, connected_only: bool = False) -> list[dict[str, Any]]:
        """Return all tracked physical devices."""
        sql = "SELECT * FROM devices"
        if connected_only:
            sql += " WHERE is_connected = 1"
        sql += " ORDER BY is_target DESC, disk_number ASC, hardware_uid ASC"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
            return [dict(r) for r in rows]

    def get_volumes(self, drive_letter: str | None = None) -> list[dict[str, Any]]:
        """Return tracked logical volumes, optionally filtered by drive_letter."""
        with self._lock:
            if drive_letter:
                rows = self._conn.execute(
                    "SELECT * FROM volumes WHERE UPPER(drive_letter) = UPPER(?) ORDER BY drive_letter ASC",
                    (drive_letter.rstrip(":\\"),),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM volumes ORDER BY drive_letter ASC, volume_uid ASC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_events(
        self,
        provider: str | None = None,
        hardware_uid: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return stored Windows events, newest first."""
        clauses: list[str] = []
        params: list[Any] = []
        if provider:
            clauses.append("provider = ?")
            params.append(provider)
        if hardware_uid:
            clauses.append("hardware_uid = ?")
            params.append(hardware_uid)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM windows_events {where} ORDER BY time_created_utc DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_alerts(self, status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        """Return alerts, optionally filtered by status ('ACTIVE', 'ACKNOWLEDGED', 'RESOLVED')."""
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM alerts WHERE status = ? ORDER BY last_seen_utc DESC, id DESC LIMIT ?",
                    (status, int(limit)),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM alerts ORDER BY last_seen_utc DESC, id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(r) for r in rows]

    def get_latest_smart(self, hardware_uid: str | None = None) -> list[dict[str, Any]]:
        """Return the latest SMART snapshot per device (or for a single hardware_uid)."""
        with self._lock:
            if hardware_uid:
                rows = self._conn.execute(
                    "SELECT * FROM smart_snapshots WHERE hardware_uid = ? ORDER BY timestamp_utc DESC, id DESC LIMIT 1",
                    (hardware_uid,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT s.*
                    FROM smart_snapshots s
                    INNER JOIN (
                        SELECT hardware_uid, MAX(id) AS max_id
                        FROM smart_snapshots
                        GROUP BY hardware_uid
                    ) latest ON s.id = latest.max_id
                    ORDER BY s.hardware_uid ASC
                    """
                ).fetchall()
            return [dict(r) for r in rows]

    def get_snapshots(
        self,
        hardware_uid: str | None = None,
        drive_letter: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return monitoring snapshots, newest first."""
        clauses: list[str] = []
        params: list[Any] = []
        if hardware_uid:
            clauses.append("hardware_uid = ?")
            params.append(hardware_uid)
        if drive_letter:
            clauses.append("UPPER(drive_letter) = UPPER(?)")
            params.append(drive_letter.rstrip(":\\"))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM monitoring_snapshots {where} ORDER BY timestamp_utc DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def get_events_paginated(
        self,
        page: int = 1,
        page_size: int = 50,
        drive_letter: str | None = None,
        hardware_uid: str | None = None,
        provider: str | None = None,
        event_id: int | None = None,
        severity: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        search: str | None = None,
        sort_by: str = "time_created_utc",
        sort_dir: str = "desc",
    ) -> dict[str, Any]:
        """Return paginated, filtered, sorted Windows events."""
        page = max(1, int(page))
        page_size = max(1, min(500, int(page_size)))
        allowed_sort = {
            "time_created_utc": "time_created_utc",
            "id": "id",
            "event_id": "event_id",
            "provider": "provider",
            "level": "level",
            "record_id": "record_id",
            "drive_letter": "drive_letter",
        }
        sort_col = allowed_sort.get(sort_by, "time_created_utc")
        direction = "ASC" if str(sort_dir).lower() == "asc" else "DESC"

        clauses: list[str] = []
        params: list[Any] = []
        if drive_letter:
            cleaned_drive = drive_letter.strip().upper().rstrip(":\\")
            if cleaned_drive == "UNMAPPED":
                clauses.append("(drive_letter IS NULL OR TRIM(drive_letter) = '')")
            else:
                clauses.append("UPPER(RTRIM(drive_letter, ':\\\\')) = UPPER(?)")
                params.append(cleaned_drive)
        if hardware_uid:
            clauses.append("hardware_uid = ?")
            params.append(hardware_uid)
        if provider:
            clauses.append("LOWER(provider) = LOWER(?)")
            params.append(provider.strip())
        if event_id is not None:
            clauses.append("event_id = ?")
            params.append(int(event_id))
        if severity:
            clauses.append("UPPER(level) = UPPER(?)")
            params.append(severity.strip())
        if date_from:
            clauses.append("time_created_utc >= ?")
            params.append(date_from.strip())
        if date_to:
            dt_to = date_to.strip()
            if len(dt_to) == 10:
                dt_to = f"{dt_to}T23:59:59Z"
            clauses.append("time_created_utc <= ?")
            params.append(dt_to)
        if search:
            clauses.append("(message LIKE ? OR provider LIKE ? OR correlation_reason LIKE ?)")
            like = f"%{search.strip()}%"
            params.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        offset = (page - 1) * page_size

        with self._lock:
            total_row = self._conn.execute(
                f"SELECT COUNT(*) AS cnt FROM windows_events {where}",
                params,
            ).fetchone()
            total = int(total_row["cnt"]) if total_row is not None else 0
            rows = self._conn.execute(
                f"SELECT * FROM windows_events {where} ORDER BY {sort_col} {direction}, id {direction} LIMIT ? OFFSET ?",
                [*params, page_size, offset],
            ).fetchall()

        total_pages = max(1, (total + page_size - 1) // page_size) if total > 0 else 1
        return {
            "items": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        }

    def get_smart_history(
        self,
        hardware_uid: str,
        limit: int = 200,
        hours: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return historical SMART snapshots for a device, ordered oldest-to-newest for charting."""
        limit = max(1, min(2000, int(limit)))
        clauses = ["hardware_uid = ?"]
        params: list[Any] = [hardware_uid]
        if hours is not None and hours > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=int(hours))).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            clauses.append("timestamp_utc >= ?")
            params.append(cutoff)
        where = " AND ".join(clauses)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT * FROM (
                    SELECT * FROM smart_snapshots
                    WHERE {where}
                    ORDER BY timestamp_utc DESC, id DESC
                    LIMIT ?
                ) sub
                ORDER BY timestamp_utc ASC, id ASC
                """,
                [*params, limit],
            ).fetchall()
            return [dict(r) for r in rows]

    def get_snapshot_history(
        self,
        hardware_uid: str,
        limit: int = 200,
        hours: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return historical monitoring/capacity snapshots for a device, ordered oldest-to-newest."""
        limit = max(1, min(2000, int(limit)))
        clauses = ["hardware_uid = ?"]
        params: list[Any] = [hardware_uid]
        if hours is not None and hours > 0:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=int(hours))).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            clauses.append("timestamp_utc >= ?")
            params.append(cutoff)
        where = " AND ".join(clauses)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT * FROM (
                    SELECT * FROM monitoring_snapshots
                    WHERE {where}
                    ORDER BY timestamp_utc DESC, id DESC
                    LIMIT ?
                ) sub
                ORDER BY timestamp_utc ASC, id ASC
                """,
                [*params, limit],
            ).fetchall()
            return [dict(r) for r in rows]

    def get_usb_history(
        self,
        hardware_uid: str | None = None,
        drive_letter: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Return USB lifecycle history events, newest first."""
        limit = max(1, min(1000, int(limit)))
        clauses: list[str] = []
        params: list[Any] = []
        if hardware_uid:
            clauses.append("hardware_uid = ?")
            params.append(hardware_uid)
        if drive_letter:
            cleaned_drive = drive_letter.strip().upper().rstrip(":\\")
            if cleaned_drive == "UNMAPPED":
                clauses.append("(drive_letter IS NULL OR TRIM(drive_letter) = '')")
            else:
                clauses.append("UPPER(RTRIM(drive_letter, ':\\\\')) = UPPER(?)")
                params.append(cleaned_drive)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM usb_history {where} ORDER BY timestamp_utc DESC, id DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
            return [dict(r) for r in rows]

    def log_app_error(
        self,
        module: str,
        message: str,
        severity: str = "ERROR",
        traceback_str: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> int:
        """Persist an application error record."""
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO application_errors (
                    timestamp_utc, module, severity, message, traceback, context_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, module, severity, message, traceback_str, _dump_json(context)),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def record_config_change(
        self,
        config_data: dict[str, Any],
        changed_by: str = "system",
        summary: str | None = None,
    ) -> int:
        """Record a configuration snapshot in config_history."""
        now = utc_now_iso()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO config_history (timestamp_utc, changed_by, config_json, summary)
                VALUES (?, ?, ?, ?)
                """,
                (now, changed_by, json.dumps(config_data, sort_keys=True), summary),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def prune_old_records(self, retention_days: int = 90) -> dict[str, int]:
        """Delete time-series records older than retention_days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=int(retention_days))).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        deleted: dict[str, int] = {}
        with self._lock:
            for table, col in (
                ("monitoring_snapshots", "timestamp_utc"),
                ("windows_events", "captured_utc"),
                ("usb_history", "timestamp_utc"),
                ("smart_snapshots", "timestamp_utc"),
                ("application_errors", "timestamp_utc"),
            ):
                cur = self._conn.execute(f"DELETE FROM {table} WHERE {col} < ?", (cutoff,))
                deleted[table] = cur.rowcount
            self._conn.commit()
        return deleted

    def backup_database(self, backup_dir: str | Path) -> Path:
        """Create a consistent SQLite online backup in backup_dir."""
        target_dir = Path(backup_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = target_dir / f"ssd_monitor_backup_{stamp}.db"
        with self._lock:
            dest = sqlite3.connect(str(backup_path))
            try:
                self._conn.backup(dest)
            finally:
                dest.close()
        return backup_path

    def verify_integrity(self) -> tuple[bool, str]:
        """Run SQLite PRAGMA integrity_check and return (is_ok, detail)."""
        with self._lock:
            rows = self._conn.execute("PRAGMA integrity_check;").fetchall()
            messages = [str(r[0]) for r in rows]
            detail = "; ".join(messages)
            return (len(messages) == 1 and messages[0].lower() == "ok"), detail


def _dump_json(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, default=str)
