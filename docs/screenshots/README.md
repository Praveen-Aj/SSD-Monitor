# SSD-Monitor UI/UX Screenshots

All screenshots below are genuine captures from the running production FastAPI + React/Vite application (`http://127.0.0.1:8000/`) in Google Chrome.

| File | Section | Viewport | Highlights |
|---|---|---|---|
| [01_overview_1440x900.png](01_overview_1440x900.png) | Overview / Dashboard | `1440x900` | Asymmetrical bento spotlighting `E: Cablet USB 3.1` (`39 C`) alongside `C:` (`43 C`) and `F:` (`31 C`), active incidents count (`8`), and `7/7` background monitoring workers. |
| [02_diagnostics_c_1440x900.png](02_diagnostics_c_1440x900.png) | Drive Diagnostics – `C:` | `1440x900` | `SAMSUNG MZVL81T0HFLB-00BH1` (`SERIAL:0025_38F3_51C3_1859.`), NVMe identity, `43.0 C` SMART counters, historical temperature/wear SVG charts, and 5-dimension health breakdown. |
| [03_diagnostics_e_1440x900.png](03_diagnostics_e_1440x900.png) | Drive Diagnostics – `E:` | `1440x900` | `Cablet USB 3.1` (`VID_0BDA&PID_9201`), `39.0 C`, `N/A` preserved for unsupported write/start-stop counters, and explainable `UASPStor 129` communication assessment. |
| [04_diagnostics_f_1440x900.png](04_diagnostics_f_1440x900.png) | Drive Diagnostics – `F:` | `1440x900` | `cablet USB 3.0` (`SERIAL:FD2025072800BD`, `VID_152D&PID_0578`), `31.0 C`, volume mapping (`Hard Disk - Movies`), and capacity/health breakdown. |
| [05_events_1440x900.png](05_events_1440x900.png) | Event Explorer | `1440x900` | Server-side paginated Windows storage events with formatted local timestamps, drive/provider/ID/severity/date/search/sort filters, and correlation badges. |
| [06_alerts_1440x900.png](06_alerts_1440x900.png) | Alerts / Incidents | `1440x900` | `RESOLVED` tab showing the 3 auto-resolved benign historical `Microsoft-Windows-Ntfs Event 98` alerts (`[AUTO-RESOLVED: Benign NTFS Event 98 volume healthy report]`) while genuine alerts remain `ACTIVE`. |
| [07_settings_reports_1440x900.png](07_settings_reports_1440x900.png) | Settings & Reports | `1440x900` | Backend & SQLite WAL health card, exported CSV/HTML report list with download links, and validated monitoring configuration form. |
| [08_overview_768x900.png](08_overview_768x900.png) | Overview / Dashboard (Responsive) | `768x900` | Clean 2x2 metric grid on the `E:` spotlight card, non-wrapping status badges, and single-line Floating Island navigation. |
