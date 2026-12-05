# SSD-Monitor — 13-Layer Production Audit (`AUDIT-13`)

**Audit Date**: 2026-12-02  
**Target**: `c:\Users\Praveen\Downloads\Python Scripts\SSD-Monitor`  
**Stack**: Python 3.12+ FastAPI + SQLite (WAL) + PowerShell/WMI/SMART + React 19 + TypeScript + Vite + Tailwind + Windows Tray  
**Context**: Local single-user Windows 11 desktop/web utility bound to `127.0.0.1:8000` (no cloud hosting, multi-tenant auth, Redis, or LLM calls).

---

## 1. Scorecard Summary

| Layer | Status | Score | Applicability | Summary |
|---|---|---|---|---|
| **L01 Frontend Foundations** | `PARTIAL` | 70/100 | Applicable | Vitest 4/4 & `tsc --noEmit` pass; QA D-01 (`opacity: 0` on Back), D-03, D-04, U-04/U-05/U-07, and missing ESLint need fixes. |
| **L02 APIs & Backend Logic** | `PARTIAL` | 7/10 | Applicable (LLM N/A) | Pydantic v2 schemas & error middleware present; missing `max_length` caps, `list_drives` `"HEALTHY"` fallback, router logic coupling. |
| **L03 Database & Storage** | `PARTIAL` | 8/10 | Applicable (SQLite) | WAL + parameterized SQL; `prune_old_records(90)` never called, duplicate `resolve_benign_ntfs98_alerts` (3×), missing `hardware_uid` indexes. |
| **L04 Auth & Permissions** | `N/A` | N/A | Local-only `127.0.0.1` | Single-user local utility; `--host 0.0.0.0` needs `--allow-remote` guard; surface `is_elevated`; `allow_credentials=False`. |
| **L05 Hosting & Deployment** | `PARTIAL` | 5/10 | Local Windows lifecycle | **Critical QA D-02**: `stop_ssd_monitor.ps1` fails to stop running server; `start_ssd_monitor.ps1` records launcher PID; static cache headers missing. |
| **L06 Cloud & Compute** | `PARTIAL` | 72/100 | Local Windows compute | Worker isolation & timeouts good; `/refresh` & `/discovery` run sync multi-PowerShell on HTTP threads; `EventMonitor.poll()` spawns per-provider PS; `update_intervals()` unbounded. |
| **L07 CI/CD & Version Control** | `FAIL` | 1/4 | Applicable | Missing `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `ruff`/`mypy`/`pytest-cov`, ESLint `lint` script, and `.gitignore` coverage/report entries. |
| **L08 Security & RLS** | `PARTIAL` | 80/100 | Local security (RLS/LLM N/A) | SQLi/XSS/path-traversal strong; PowerShell `@"..."@` injection sink in `notification_service.py`; missing `X-Frame-Options`/security headers & `docs/SECURITY.md`. |
| **L09 Rate Limiting** | `N/A` | N/A | Local single-user | Redis/AI quotas N/A; `/refresh`, `/discovery`, and `/reports/generate` need single-flight concurrency locks/cooldowns. |
| **L10 Caching & CDN** | `PARTIAL` | 6/10 | Local cache headers | `/api/` has `no-store` (needs `private, no-store`); `/assets/*` & `index.html` lack `Cache-Control`; frontend polling lacks `AbortController` / `document.hidden` pause. |
| **L11 Load Balancing & Scaling** | `PARTIAL` | 7/10 | Internal concurrency | `SingleInstanceLock` + WAL present; `AlertManager._alerts` unsynchronized across threads; `run_once()` races with workers; `_push_ui` reads outside lock. |
| **L12 Error Tracking & Logs** | `FAIL` | 3/10 | Local observability | Rotating logs & `application_errors` exist; missing `X-Request-ID` middleware, JSON/structured correlation, redaction filter, `/ready` (503), React `ErrorBoundary`, `docs/ALERTS.md`. |
| **L13 Availability & Recovery** | `PARTIAL` | 55/10 | Local recovery | Daily backup & graceful shutdown exist; `prune_old_records` & backup rotation not wired; `backup_database()` skips `integrity_check`; missing `docs/RUNBOOK.md` & restore drill. |

---

## 2. Fix First (Critical & High Priority)

1. **[Critical / L05 / QA D-02]** `stop_ssd_monitor.ps1` fails to terminate running server & exits 0 while port 8000 stays occupied.
2. **[High / L05]** `start_ssd_monitor.ps1` records `.venv` launcher PID instead of listening child PID in `data/ssd_monitor.pid`.
3. **[High / L01 / QA D-01]** `.animate-fade-up` (`opacity: 0`) + mixed `pushState`/hash routing in `App.tsx` leaves Activity Log blank on browser Back.
4. **[High / L11 / L06 / L09]** Unsynchronized `AlertManager._alerts` across threads; `POST /api/v1/system/refresh` & `POST /api/v1/reports/generate` lack concurrency locks/coalescing.
5. **[High / L03 / L13]** `DatabaseManager.prune_old_records(90)` is never called by `SchedulerService`, and `backups/` has no rotation.
6. **[High / L02]** Free-text query/path params (`events.py`, `alerts.py`, `drives.py`, `telemetry.py`, `schemas.py`) lack `max_length` caps.
7. **[High / L12]** Missing `X-Request-ID` middleware, log redaction, `/api/v1/system/ready` (503), and `docs/ALERTS.md`.
8. **[High / L07]** Missing `.github/workflows/ci.yml`, `requirements-dev.txt`, and `frontend` `lint` script.

---

## 3. Suggested Plan
Execute the 4-phase improvement plan defined in `PRPs/ssd-monitor-improvement-prp.md`:
- **Phase 1**: Lifecycle scripts (`L05`), security hardening (`L08`, `L04`), thread-safety & concurrency locks (`L11`, `L06`, `L09`).
- **Phase 2**: Database retention/indexes/cleanup (`L03`, `L13`), API contracts & cache headers (`L02`, `L10`), observability & `/ready` (`L12`).
- **Phase 3**: Frontend QA fixes & `ErrorBoundary` (`L01`), CI/pre-commit (`L07`), and operational docs (`RUNBOOK.md`, `SECURITY.md`, `ALERTS.md`, `DEPLOY.md`).
- **Phase 4**: Full validation gates (`pytest`, `ruff`, `mypy`, `eslint`, `tsc`, `vitest`, `vite build`, lifecycle smoke test, `browser-qa`) and `docs/LAYER-SCORECARD.md`.
