# Health Endpoints & Alerting Reference

## Health, Readiness, and Worker Endpoints

### `GET /api/v1/system/health`

Returns `SystemHealthResponse` (`200 OK`):

- `status`: `"ok"` when SQLite `PRAGMA integrity_check` passes, `"degraded"` otherwise.
- `db_ok` / `db_detail`: Boolean and detail string from `DatabaseManager.verify_integrity()`.
- `schema_version`: Highest applied migration version in `schema_migrations`.
- `uptime_sec`: Backend process uptime in seconds.
- `service_running`: `true` if at least one `MonitoringService` worker is running.
- `scheduler_running`: `true` if the `SchedulerService` background thread is alive.
- `is_elevated`: Whether the backend process is running with Windows Administrator privileges.
- `active_alerts`: Count of alerts currently in `ACTIVE` state.
- `connected_targets` / `total_targets` / `target_drives`: Count and list of configured target drives (`["C", "E", "F"]`).

### `GET /api/v1/system/ready`

Kubernetes-style readiness probe:

- **HTTP `200 OK`**: Returned when `db_ok == true` **and** all monitoring workers are running (`stopped_workers` is empty).
- **HTTP `503 Service Unavailable`**: Returned when the database integrity check fails or any monitoring worker is stopped (`ready: false`, `status: "not_ready"`, `stopped_workers: [...]`).

### `GET /api/v1/system/workers`

Returns `WorkersResponse` (`200 OK`) with per-worker status (`workers` list and `by_name` map), including `name`, `ok`, `running`, `interval_sec`, `last_poll_utc`, `last_success_utc`, `last_error`, `error_count`, and `duration_ms`.

---

## Alert Thresholds & Triggers

Thresholds are configured in `config.json` and evaluated by `AlertManager` (`core/alert_manager.py`).

### Capacity Thresholds

| Severity | Condition (`free_bytes / total_bytes * 100`) | Alert Key Pattern |
| :--- | :--- | :--- |
| `WARNING` | `<= 20.0%` free (`thresholds.capacity.warning_pct`) | `<hardware_uid>:CAPACITY:<letter>:WARNING` |
| `CRITICAL` | `<= 10.0%` free (`thresholds.capacity.critical_pct`) | `<hardware_uid>:CAPACITY:<letter>:CRITICAL` |

### Temperature Thresholds

Evaluated **only when `temperature_c` is not `NULL`** (missing/unsupported USB bridge sensors remain `N/A` and never trigger false thermal alerts):

| Severity | Condition | Alert Key Pattern |
| :--- | :--- | :--- |
| `WARNING` | `>= 55.0 °C` (`thresholds.temperature.warning_c`) | `<hardware_uid>:THERMAL:WARNING` |
| `CRITICAL` | `>= 70.0 °C` (`thresholds.temperature.critical_c`) | `<hardware_uid>:THERMAL:CRITICAL` |

### Windows Event Log & Reset Storm Triggers

Configured under `thresholds.event_alert_thresholds` in `config.json` (`window_minutes: 15`, `warning_count: 3`, `critical_count: 10`, `reset_storm_count: 3`, `critical_event_ids: [7, 15, 55, 98, 153, 157]`):

| Provider | Event ID(s) | Severity | Notes |
| :--- | :--- | :--- | :--- |
| `disk` | `7` | `CRITICAL` (`CONFIRMED`) / `WARNING` (unmapped) | Bad block / media error |
| `disk` | `157` | `DEGRADED` | Disk surprise removal |
| `disk` | `11`, `15`, `51`, `153` | `WARNING` | Controller, paging, or I/O retry errors |
| `UASPStor`, `StorPort` | `129` | `DEGRADED` (`CONFIRMED`) / `WARNING` (unmapped) | Bus/device reset |
| `Ntfs` / `Microsoft-Windows-Ntfs` | `55` | `CRITICAL` | File system structure corruption |
| `Ntfs` / `Microsoft-Windows-Ntfs` | `98` | `CRITICAL` (suppressed if healthy) | Benign `"is healthy"` / `"no action is needed"` messages are suppressed (`None`) |
| `Ntfs` / `Microsoft-Windows-Ntfs` | `50`, `140` | `DEGRADED` | Delayed write failed / volume dirty |

### USB & SMART Triggers

- **USB events**: `UNEXPECTED_REMOVAL` and `RE_ENUMERATION` raise `DEGRADED` alerts (`<hardware_uid>:USB:<event_type>`).
- **SMART telemetry**: Missing SMART counters are stored as SQL `NULL` and displayed as `N/A`—never coerced to `0`.

---

## Alert Lifecycle

1. **`ACTIVE`**: Created when a threshold or event condition triggers. Repeated occurrences with the same `alert_key` deduplicate into the existing record, incrementing `total_count` and updating `last_seen` and `time_window`.
2. **`ACKNOWLEDGED`**: Operator acknowledges the alert via the UI or `POST /api/v1/alerts/{alert_key}/acknowledge` while investigating.
3. **`RESOLVED`**: Automatically transitioned by `AlertManager.evaluate_drive()` when thermal or capacity readings return within normal bounds, or manually resolved via `POST /api/v1/alerts/{alert_key}/resolve`.
