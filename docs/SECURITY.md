# Security Architecture & Threat Model

## Threat Model

SSD-Monitor is designed as a **local, single-user Windows 11 storage reliability workstation tool**:

- **Loopback-only binding by default**: Both `main.py` and `backend/app.py` bind to `127.0.0.1:8000` by default.
- **`--allow-remote` guard**: `main.py` explicitly rejects any non-loopback `--host` (anything outside `127.0.0.1`, `localhost`, `::1`) unless `--allow-remote` is explicitly supplied on the command line.
- **Restricted CORS**: `CORSMiddleware` in `backend/app.py` allows only local origins (`localhost` / `127.0.0.1` on ports `5173`, `3000`, and `8000`) with `allow_credentials=False`.
- **Strictly read-only storage posture**: SSD-Monitor never writes to `E:` or `F:`, never alters partitions, filesystems, or Windows Registry keys, and never executes repair commands (`chkdsk /f`, `format`, `diskpart`).

---

## Implemented Security Mitigations

### 1. Safe PowerShell Execution (`-EncodedCommand` + Non-Expanding Here-Strings)

- `utils/powershell.py` (`run_powershell`) encodes scripts as UTF-16LE Base64 and passes them via `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand <base64>` with `CREATE_NO_WINDOW`.
- Inline PowerShell invocations use single-quoted non-expanding here-strings (`@' ... '@`) so shell metacharacters, `$variables`, and quotes are never interpolated by the shell.

### 2. Parameterized SQLite & `LIKE` Escaping

- All database queries in `core/database.py` use parameterized `?` placeholders—no string-concatenated SQL values.
- Search filters (e.g., event message/provider search) escape `\`, `%`, and `_` and apply `LIKE ? ESCAPE '\'` so user-supplied search strings cannot trigger wildcard denial-of-service or pattern injection.

### 3. Path Traversal Guards & Drive Write Protection

- **Report downloads** (`backend/routes/reports.py`): Target file paths are resolved and checked with `target.is_relative_to(base_dir)` and `target.is_file()` before serving.
- **SPA static assets** (`backend/app.py`): Requested paths under `frontend/dist` are resolved and checked with `candidate.is_relative_to(dist_dir)` before returning `FileResponse`.
- **External drive protection**: All monitoring collectors (`core/device_manager.py`, `core/disk_monitor.py`, `core/smart_monitor.py`, `core/filesystem_monitor.py`, `core/event_monitor.py`, `core/usb_monitor.py`) perform read-only WMI/CIM, `Get-Volume`, and `Get-WinEvent` queries. Application state (`data/`, `logs/`, `backups/`, `reports/`) is written only to the project workspace on `C:`.

### 4. HTTP Security Headers & Request ID Sanitization

`backend/app.py` attaches the following headers to every HTTP response (including 500 error responses):

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`
- `Cache-Control: private, no-store` on all `/api/*` routes
- `X-Request-ID`: sanitized against `[^A-Za-z0-9_-]` and truncated to 64 characters (or generated as a UUID hex)

### 5. Log Redaction Filter

- `utils/logger.py` attaches `RequestContextAndRedactionFilter` to all file and console handlers (`app.log`, `monitoring.log`, `errors.log`).
- `_redact_text()` masks sensitive key/value pairs and `Bearer` tokens with `[REDACTED]` before log records are written to disk.

---

## Dependency Auditing

Run dependency vulnerability audits before releases or after updating packages:

```powershell
# Frontend dependencies (run from frontend/)
cd frontend
npm audit

# Python dependencies (requires pip-audit)
pip-audit -r requirements.txt
```
