export type HealthStatus =
  | "HEALTHY"
  | "GOOD WITH WARNINGS"
  | "DEGRADED"
  | "CRITICAL"
  | "UNKNOWN"
  | string;

export type AlertStatus = "ACTIVE" | "ACKNOWLEDGED" | "RESOLVED" | string;

export type UidConfidence = "HIGH" | "MEDIUM" | "LOW" | string;

export interface DriveDevice {
  hardware_uid: string;
  uid_confidence: UidConfidence;
  friendly_name: string | null;
  model: string | null;
  serial_number: string | null;
  bus_type: string | null;
  media_type: string | null;
  size_bytes: number | null;
  disk_number: number | null;
  pnp_device_id: string | null;
  usb_vid: string | null;
  usb_pid: string | null;
  usb_parent_id: string | null;
  driver_name: string | null;
  driver_version: string | null;
  is_connected: boolean | number;
  is_target: boolean | number;
  first_seen_utc: string;
  last_seen_utc: string;
  drive_letter?: string | null;
  temperature_c?: number | null;
  wear_pct?: number | null;
  smart_status?: string | null;
  volumes?: VolumeInfo[];
  latest_smart?: SmartSnapshot | null;
  latest_snapshot?: MonitoringSnapshot | null;
  health?: DriveHealthReport | null;
}

export interface VolumeInfo {
  volume_uid: string;
  hardware_uid: string | null;
  drive_letter: string | null;
  label: string | null;
  filesystem: string | null;
  total_bytes: number | null;
  free_bytes: number | null;
  used_bytes: number | null;
  used_pct: number | null;
  health_status: string | null;
  operational_status: string | null;
  is_mounted: boolean | number;
  last_seen_utc: string;
}

export interface SmartSnapshot {
  id?: number;
  timestamp_utc: string;
  hardware_uid: string;
  query_status: string;
  temperature_c: number | null;
  wear_pct: number | null;
  read_errors_total: number | null;
  read_errors_uncorrected: number | null;
  write_errors_total: number | null;
  write_errors_uncorrected: number | null;
  power_on_hours: number | null;
  start_stop_cycles: number | null;
}

export interface MonitoringSnapshot {
  id?: number;
  timestamp_utc: string;
  hardware_uid: string | null;
  drive_letter: string | null;
  disk_number: number | null;
  availability_status: string | null;
  operational_status: string | null;
  health_status: string | null;
  total_bytes: number | null;
  free_bytes: number | null;
  used_bytes: number | null;
  used_pct: number | null;
  is_connected: boolean | number | null;
}

export interface DimensionResult {
  name: string;
  status: HealthStatus;
  summary: string;
  confirmed_facts: string[];
  possible_causes: string[];
  metrics: Record<string, unknown>;
}

export interface DriveHealthReport {
  hardware_uid: string;
  drive_label: string;
  overall_status: HealthStatus;
  headline_reason: string;
  evaluated_at_utc: string;
  dimensions: Record<string, DimensionResult>;
  confirmed_facts: string[];
  possible_causes: string[];
  recommendations: string[];
}

export interface WindowsEventItem {
  id: number;
  provider: string;
  record_id: number;
  event_id: number;
  level: string | null;
  time_created_utc: string;
  captured_utc: string;
  message: string | null;
  correlation_status: string | null;
  hardware_uid: string | null;
  drive_letter: string | null;
  disk_number: number | null;
  correlation_reason: string | null;
}

export interface EventsPageResponse {
  items: WindowsEventItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AlertItem {
  id?: number;
  alert_key: string;
  category: string;
  severity: string;
  title: string;
  message: string;
  hardware_uid: string | null;
  drive_letter: string | null;
  status: AlertStatus;
  first_seen_utc: string;
  last_seen_utc: string;
  occurrence_count: number;
  acknowledged_utc: string | null;
  resolved_utc: string | null;
}

export interface WorkerStatus {
  name: string;
  running: boolean;
  interval_sec: number;
  last_poll_utc: string | null;
  last_success_utc: string | null;
  last_error: string | null;
  error_count: number;
}

export interface SystemHealth {
  status: string;
  db_ok: boolean;
  db_detail?: string;
  schema_version?: number;
  uptime_sec?: number;
  service_running?: boolean;
  scheduler_running?: boolean;
  timestamp_utc: string;
}

export interface UsbHistoryItem {
  id: number;
  timestamp_utc: string;
  event_type: string;
  hardware_uid: string | null;
  pnp_device_id: string | null;
  vid: string | null;
  pid: string | null;
  drive_letter: string | null;
  description: string | null;
  unexpected_removal: boolean | number;
}

export interface ReportFile {
  filename: string;
  report_type?: "daily_csv" | "health_html" | string;
  size_bytes: number;
  modified_utc?: string;
  created_utc?: string;
  download_url?: string;
}

export interface AppSettings {
  target_drives: string[];
  intervals: {
    availability: number;
    disk: number;
    events: number;
    filesystem: number;
    smart: number;
    report_hour: number;
  };
  thresholds: {
    capacity: {
      warning_pct: number;
      critical_pct: number;
    };
    temperature: {
      warning_c: number;
      critical_c: number;
    };
    event_alert_thresholds: {
      window_minutes: number;
      warning_count: number;
      critical_count: number;
      reset_storm_count: number;
      critical_event_ids: number[];
    };
  };
  notifications: {
    enabled: boolean;
    toast_on_critical: boolean;
    toast_on_warning: boolean;
    sound_enabled: boolean;
    cooldown_seconds: number;
  };
  retention_days: number;
  theme?: string;
  logging?: {
    level: string;
    max_bytes?: number;
    backup_count?: number;
  };
}
