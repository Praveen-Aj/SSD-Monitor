# Test Results & Verification Report

## Summary

All unit tests, integration tests, live read-only hardware discovery checks, and immediate report generation checks passed with exit code `0`.

| Check | Command | Result |
|---|---|---|
| Unit & Integration Suite | `python -m unittest discover -s tests -v` | **28 tests ran, 28 passed (OK)** in `0.367s` |
| Live Hardware & Provider Discovery | `python main.py --verify-discovery` | **Exit 0** — 3 devices (`C:`, `E:`, `F:`), 5 volumes, 8 valid providers |
| Immediate Report Generation | `python main.py --report-now` | **Exit 0** — CSV + HTML reports generated in `reports/` |

---

## Event Provider Investigation Findings

On this Windows 11 host:
- Querying `Get-WinEvent -FilterHashtable @{ProviderName='StorPort'}` or `ProviderName='Kernel-PnP'` fails with **exit code 1** because those exact provider names are **not registered**.
- `EventMonitor.discover_valid_providers()` probes candidate providers via `Get-WinEvent -ListProvider` and skips unregistered providers safely.
- **Registered providers observed on this host (8):**
  - `disk`
  - `UASPStor`
  - `Microsoft-Windows-StorPort`
  - `Ntfs`
  - `Microsoft-Windows-Ntfs`
  - `storahci`
  - `stornvme`
  - `Microsoft-Windows-Kernel-PnP`

---

## Live Hardware Discovery Results (`python main.py --verify-discovery`)

- **Disk 0 (`C:` — `Windows`, NTFS)**:
  - Model: `SAMSUNG MZVL81T0HFLB-00BH1`
  - Bus: `NVMe`
  - Hardware UID: `SERIAL:0025_38F3_51C3_1859.` (`HIGH` confidence)
  - PnP ID: `SCSI\DISK&VEN_NVME&PROD_SAMSUNG_MZVL81T0\5&249A4FD0&0&000000`
- **Disk 1 (`E:` — `Games SSD`, NTFS)**:
  - Model: `Cablet USB 3.1`
  - Bus: `USB` (VID `0BDA`, PID `9201`)
  - Hardware UID: `PNP:SCSI\DISK&VEN_CABLET&PROD_USB_3.1\7&1978EEA1&1&000000` (`MEDIUM` confidence)
- **Disk 2 (`F:` — `Hard Disk -  Movies`, NTFS)**:
  - Model: `cablet USB 3.0`
  - Bus: `USB` (VID `152D`, PID `0578`)
  - Hardware UID: `SERIAL:FD2025072800BD` (`HIGH` confidence)
- **Total volumes discovered**: `5` (`C:`, `E:`, `F:`, plus `SYSTEM` FAT32 and an unlettered NTFS recovery volume).

---

## Report Generation Output (`python main.py --report-now`)

- CSV Report: `C:\Users\Praveen\Downloads\Python Scripts\SSD-Monitor\reports\daily\ssd_daily_report_2026-11-28.csv`
- HTML Report: `C:\Users\Praveen\Downloads\Python Scripts\SSD-Monitor\reports\health\ssd_health_report_2026-11-28_181851.html`
- Protected drives `E:` and `F:` were never written to (enforced by `ReportGenerator._assert_safe_output_path` and verified in unit/integration tests).

---

## Scenario Coverage Matrix (20/20 Covered)

| # | Scenario | Test File & Method |
|---|---|---|
| 1 | `C:`/`E:`/`F:` detection | `tests/test_device_mapping.py::test_map_c_e_f_and_drive_letter_change` + live `--verify-discovery` |
| 2 | Physical disk ID resolution | `tests/test_device_mapping.py::test_resolve_hardware_uid_hierarchy` |
| 3 | Disk-number changes | `tests/test_device_mapping.py::test_disk_number_change_preserves_hardware_uid` |
| 4 | Drive-letter changes | `tests/test_device_mapping.py::test_map_c_e_f_and_drive_letter_change` |
| 5 | `E:` disconnection | `tests/test_integration.py::test_e_and_f_disconnection_and_reconnection_state_flow` |
| 6 | `F:` disconnection | `tests/test_integration.py::test_e_and_f_disconnection_and_reconnection_state_flow` |
| 7 | Reconnection | `tests/test_integration.py::test_e_and_f_disconnection_and_reconnection_state_flow` |
| 8 | `UASPStor` Event 129 parsing | `tests/test_event_monitor.py::test_uaspstor_129_confirmed_with_usb_instance_or_verified_port` |
| 9 | `Disk` Event 51 parsing | `tests/test_event_monitor.py::test_disk_51_and_153_parsing` |
| 10 | `Disk` Event 153 parsing | `tests/test_event_monitor.py::test_disk_51_and_153_parsing` |
| 11 | `NTFS` Event 50 & 140 parsing | `tests/test_event_monitor.py::test_ntfs_50_and_140_parsing` |
| 12 | Unmapped storage events (`RaidPort4`/`RaidPort9`) | `tests/test_event_monitor.py::test_uaspstor_129_unmapped_raidport_does_not_blame_e` |
| 13 | Duplicate event prevention | `tests/test_database.py::test_duplicate_event_prevention_and_watermarks`, `tests/test_event_monitor.py::test_poll_skips_missing_providers_and_prevents_duplicates` |
| 14 | Alert deduplication | `tests/test_database.py::test_alert_deduplication_and_lifecycle`, `tests/test_alert_manager.py::test_alert_deduplication_and_notification_once` |
| 15 | SMART unavailable / `NULL` handling | `tests/test_database.py::test_smart_null_vs_zero_preservation`, `tests/test_health_analyzer.py::test_smart_unavailable_null_handling` |
| 16 | Database recovery | `tests/test_database.py::test_database_backup_and_recovery` |
| 17 | Monitoring worker failure isolation | `tests/test_integration.py::test_worker_failure_isolation_and_ui_queue_responsiveness` |
| 18 | UI responsiveness / queue-based updates | `tests/test_integration.py::test_worker_failure_isolation_and_ui_queue_responsiveness` |
| 19 | Report generation (CSV & HTML) | `tests/test_integration.py::test_report_generation_csv_and_html_and_protected_drives` + live `--report-now` |
| 20 | Application restart and state recovery | `tests/test_integration.py::test_application_restart_and_state_recovery` |

---

## Observed `unittest` Output

```text
Ran 28 tests in 0.367s

OK
```
