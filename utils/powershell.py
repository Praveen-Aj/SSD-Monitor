"""Safe, non-interactive PowerShell execution wrapper for read-only Windows queries."""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class PSResult:
    """Structured result from a PowerShell invocation."""

    ok: bool
    stdout: str
    stderr: str
    returncode: int
    data: Any = None
    error: str | None = None


def run_powershell(
    script: str,
    timeout: int = 15,
    parse_json: bool = False,
) -> PSResult:
    """Execute a PowerShell script safely with UTF-8 output and optional JSON parsing.

    Never raises unhandled exceptions on timeout or subprocess failure.
    """
    if not script or not script.strip():
        return PSResult(
            ok=False,
            stdout="",
            stderr="",
            returncode=-1,
            data=None,
            error="Empty PowerShell script",
        )

    wrapped_script = (
        "$ErrorActionPreference = 'Continue'\n"
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
        f"{script}"
    )
    encoded_cmd = base64.b64encode(wrapped_script.encode("utf-16-le")).decode("ascii")

    cmd = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        encoded_cmd,
    ]

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = _coerce_text(exc.stdout)
        stderr = _coerce_text(exc.stderr)
        return PSResult(
            ok=False,
            stdout=stdout,
            stderr=stderr,
            returncode=-1,
            data=None,
            error=f"PowerShell command timed out after {timeout}s",
        )
    except OSError as exc:
        return PSResult(
            ok=False,
            stdout="",
            stderr="",
            returncode=-1,
            data=None,
            error=f"Failed to launch PowerShell: {exc}",
        )
    except Exception as exc:  # Defensive catch-all so callers never crash.
        return PSResult(
            ok=False,
            stdout="",
            stderr="",
            returncode=-1,
            data=None,
            error=f"Unexpected PowerShell error: {exc}",
        )

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    ok = proc.returncode == 0
    data: Any = None
    error: str | None = None if ok else (stderr.strip() or f"PowerShell exited with code {proc.returncode}")

    if parse_json and stdout.strip():
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError as exc:
            ok = False
            error = f"JSON parse error: {exc}"

    return PSResult(
        ok=ok,
        stdout=stdout,
        stderr=stderr,
        returncode=proc.returncode,
        data=data,
        error=error,
    )


def _coerce_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
