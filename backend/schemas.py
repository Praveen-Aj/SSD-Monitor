"""Pydantic v2 request and response models for SSD-Monitor API."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class WorkerStatusItem(BaseModel):
    name: str
    ok: bool = True
    running: bool = False
    interval_sec: float = 0.0
    last_poll_utc: str | None = None
    last_success_utc: str | None = None
    last_error: str | None = None
    error_count: int = 0
    duration_ms: int | None = None


class WorkersResponse(BaseModel):
    workers: list[WorkerStatusItem]
    by_name: dict[str, WorkerStatusItem]
    timestamp_utc: str


class SystemHealthResponse(BaseModel):
    status: str
    db_ok: bool
    db_detail: str
    schema_version: int
    uptime_sec: float
    service_running: bool
    scheduler_running: bool
    active_alerts: int
    connected_targets: int
    total_targets: int
    target_drives: list[str]
    is_elevated: bool | None = None
    timestamp_utc: str


class DiscoveryResponse(BaseModel):
    ok: bool
    target_drives: list[str]
    devices_found: int
    volumes_found: int
    valid_event_providers: list[str]
    devices: list[dict[str, Any]]
    volumes: list[dict[str, Any]]
    timestamp_utc: str


class RefreshResponse(BaseModel):
    ok: bool
    timestamp_utc: str
    devices_count: int
    volumes_count: int


class VolumeItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    volume_uid: str
    hardware_uid: str | None = None
    drive_letter: str | None = None
    label: str | None = None
    filesystem: str | None = None
    total_bytes: int | None = None
    free_bytes: int | None = None
    used_bytes: int | None = None
    used_pct: float | None = None
    health_status: str | None = None
    operational_status: str | None = None
    is_mounted: int | bool = 1
    last_seen_utc: str | None = None


class DimensionResultModel(BaseModel):
    name: str
    status: str
    summary: str
    confirmed_facts: list[str] = Field(default_factory=list)
    possible_causes: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)


class HealthReportModel(BaseModel):
    hardware_uid: str
    drive_label: str
    overall_status: str
    headline_reason: str
    evaluated_at_utc: str
    dimensions: dict[str, DimensionResultModel] = Field(default_factory=dict)
    confirmed_facts: list[str] = Field(default_factory=list)
    possible_causes: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class SmartSnapshotItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    timestamp_utc: str
    hardware_uid: str
    query_status: str = "UNKNOWN"
    temperature_c: float | None = None
    wear_pct: float | None = None
    read_errors_total: int | None = None
    read_errors_uncorrected: int | None = None
    write_errors_total: int | None = None
    write_errors_uncorrected: int | None = None
    power_on_hours: int | None = None
    start_stop_cycles: int | None = None


class SnapshotHistoryItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    timestamp_utc: str
    hardware_uid: str | None = None
    drive_letter: str | None = None
    disk_number: int | None = None
    availability_status: str | None = None
    operational_status: str | None = None
    health_status: str | None = None
    total_bytes: int | None = None
    free_bytes: int | None = None
    used_bytes: int | None = None
    used_pct: float | None = None
    is_connected: int | bool | None = None


class UsbHistoryItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    timestamp_utc: str
    event_type: str
    hardware_uid: str | None = None
    pnp_device_id: str | None = None
    vid: str | None = None
    pid: str | None = None
    drive_letter: str | None = None
    description: str | None = None
    unexpected_removal: int | bool = 0
    details_json: str | None = None


class DriveSummary(BaseModel):
    model_config = ConfigDict(extra="allow")

    hardware_uid: str
    uid_confidence: str | None = None
    drive_letter: str | None = None
    drive_letters: list[str] = Field(default_factory=list)
    friendly_name: str | None = None
    model: str | None = None
    serial_number: str | None = None
    bus_type: str | None = None
    media_type: str | None = None
    size_bytes: int | None = None
    disk_number: int | None = None
    pnp_device_id: str | None = None
    usb_vid: str | None = None
    usb_pid: str | None = None
    usb_parent_id: str | None = None
    driver_name: str | None = None
    driver_version: str | None = None
    is_connected: bool = False
    is_target: bool = False
    first_seen_utc: str | None = None
    last_seen_utc: str | None = None
    overall_status: str = "UNKNOWN"
    headline_reason: str = ""
    total_bytes: int | None = None
    free_bytes: int | None = None
    used_bytes: int | None = None
    used_pct: float | None = None
    temperature_c: float | None = None
    wear_pct: float | None = None
    smart_status: str | None = None
    latest_smart: SmartSnapshotItem | None = None
    latest_error: str | None = None


class DriveDetailResponse(BaseModel):
    device: dict[str, Any]
    volumes: list[VolumeItem]
    smart: SmartSnapshotItem | None = None
    health_report: HealthReportModel | None = None
    usb_history: list[UsbHistoryItem] = Field(default_factory=list)


class EventItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    provider: str
    record_id: int
    event_id: int
    level: str | None = None
    time_created_utc: str
    captured_utc: str | None = None
    message: str | None = None
    correlation_status: str | None = None
    hardware_uid: str | None = None
    drive_letter: str | None = None
    disk_number: int | None = None
    correlation_reason: str | None = None


class PaginatedEventsResponse(BaseModel):
    items: list[EventItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class AlertItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    alert_key: str
    category: str
    severity: str
    title: str
    message: str
    hardware_uid: str | None = None
    drive_letter: str | None = None
    status: str
    first_seen_utc: str | None = None
    last_seen_utc: str | None = None
    occurrence_count: int = 1
    acknowledged_utc: str | None = None
    resolved_utc: str | None = None


class AlertsResponse(BaseModel):
    items: list[AlertItem]
    total: int
    active_count: int
    acknowledged_count: int
    resolved_count: int


class AlertActionResponse(BaseModel):
    ok: bool
    alert_key: str
    status: str
    message: str


class ReportFileItem(BaseModel):
    filename: str
    report_type: Literal["daily_csv", "health_html"]
    size_bytes: int
    modified_utc: str
    download_url: str


class ReportsListResponse(BaseModel):
    items: list[ReportFileItem]
    total: int


class ReportGenerateRequest(BaseModel):
    format: Literal["both", "csv", "html"] = "both"


class ReportGenerateResponse(BaseModel):
    ok: bool
    csv_filename: str | None = None
    html_filename: str | None = None
    generated_at_utc: str


class IntervalsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    availability: int = Field(default=15, ge=1, le=86400)
    disk: int = Field(default=30, ge=1, le=86400)
    events: int = Field(default=10, ge=1, le=86400)
    filesystem: int = Field(default=60, ge=1, le=86400)
    smart: int = Field(default=300, ge=1, le=86400)
    report_hour: int = Field(default=0, ge=0, le=23)


class CapacityThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    warning_pct: float = Field(default=20.0, ge=1.0, le=99.0)
    critical_pct: float = Field(default=10.0, ge=1.0, le=98.0)

    @model_validator(mode="after")
    def _validate_order(self) -> CapacityThresholds:
        if self.warning_pct <= self.critical_pct:
            raise ValueError("capacity.warning_pct must be greater than capacity.critical_pct")
        return self


class TemperatureThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    warning_c: float = Field(default=55.0, ge=20.0, le=120.0)
    critical_c: float = Field(default=70.0, ge=25.0, le=130.0)

    @model_validator(mode="after")
    def _validate_order(self) -> TemperatureThresholds:
        if self.critical_c <= self.warning_c:
            raise ValueError("temperature.critical_c must be greater than temperature.warning_c")
        return self


class EventAlertThresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_minutes: int = Field(default=15, ge=1, le=1440)
    warning_count: int = Field(default=3, ge=1, le=1000)
    critical_count: int = Field(default=10, ge=1, le=10000)
    reset_storm_count: int = Field(default=3, ge=1, le=1000)
    critical_event_ids: list[int] = Field(default_factory=lambda: [7, 15, 55, 98, 153, 157])

    @model_validator(mode="after")
    def _validate_counts(self) -> EventAlertThresholds:
        if self.critical_count < self.warning_count:
            raise ValueError("event_alert_thresholds.critical_count must be >= warning_count")
        return self


class ThresholdsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capacity: CapacityThresholds = Field(default_factory=CapacityThresholds)
    temperature: TemperatureThresholds = Field(default_factory=TemperatureThresholds)
    event_alert_thresholds: EventAlertThresholds = Field(default_factory=EventAlertThresholds)


class NotificationsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    toast_on_critical: bool = True
    toast_on_warning: bool = False
    sound_enabled: bool = False
    cooldown_seconds: int = Field(default=300, ge=0, le=86400)


class PathsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: str = Field(default="data/ssd_monitor.db", min_length=1, max_length=260)
    logs: str = Field(default="logs", min_length=1, max_length=260)
    backups: str = Field(default="backups", min_length=1, max_length=260)
    reports: str = Field(default="reports", min_length=1, max_length=260)

    @field_validator("database", "logs", "backups", "reports")
    @classmethod
    def _validate_safe_relative_path(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Path cannot be empty")
        if re.match(r"^[A-Za-z]:", cleaned) or cleaned.startswith(("/", "\\")):
            raise ValueError("Absolute or drive-qualified paths are not permitted")
        if ".." in cleaned.replace("\\", "/").split("/"):
            raise ValueError("Parent directory traversal ('..') is not permitted")
        return cleaned


class LoggingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    max_bytes: int = Field(default=5242880, ge=65536, le=104857600)
    backup_count: int = Field(default=5, ge=1, le=50)


class SettingsModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_drives: list[str] = Field(default_factory=lambda: ["C", "E", "F"], min_length=1, max_length=26)
    intervals: IntervalsConfig = Field(default_factory=IntervalsConfig)
    thresholds: ThresholdsConfig = Field(default_factory=ThresholdsConfig)
    notifications: NotificationsConfig = Field(default_factory=NotificationsConfig)
    retention_days: int = Field(default=90, ge=1, le=3650)
    theme: str = Field(default="dark_cockpit", min_length=1, max_length=64)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    essential_error_logging: bool = True

    @field_validator("target_drives")
    @classmethod
    def _validate_drives(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for item in value:
            letter = item.strip().upper().rstrip(":\\")
            if not re.fullmatch(r"[A-Z]", letter):
                raise ValueError(f"Invalid drive letter '{item}'; expected A-Z")
            if letter not in seen:
                seen.add(letter)
                normalized.append(letter)
        return normalized

    @field_validator("essential_error_logging")
    @classmethod
    def _must_keep_essential_logging(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Essential error logging cannot be disabled")
        return True


class SettingsUpdateResponse(BaseModel):
    ok: bool
    message: str
    settings: SettingsModel
