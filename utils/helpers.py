"""General-purpose helpers for timestamps, formatting, type coercion, and single-instance locking."""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import math
import socket
import sys
from typing import Any


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format with a trailing 'Z'."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_to_local_str(utc_iso: str | None, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """Convert a UTC ISO-8601 string into a formatted local-timezone string."""
    if not utc_iso or not isinstance(utc_iso, str):
        return ""
    text = utc_iso.strip()
    if not text:
        return ""
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().strftime(fmt)
    except (ValueError, OSError):
        return utc_iso


def format_bytes(num_bytes: int | float | None, precision: int = 2) -> str:
    """Format a byte count into a human-readable IEC/binary unit string."""
    if num_bytes is None:
        return "N/A"
    try:
        value = float(num_bytes)
    except (TypeError, ValueError):
        return "N/A"
    if math.isnan(value) or math.isinf(value):
        return "N/A"
    if value < 0:
        return f"-{format_bytes(abs(value), precision=precision)}"
    if value == 0:
        return "0 B"

    units = ("B", "KB", "MB", "GB", "TB", "PB")
    idx = 0
    while value >= 1024.0 and idx < len(units) - 1:
        value /= 1024.0
        idx += 1
    if idx == 0:
        return f"{int(value)} B"
    return f"{value:.{precision}f} {units[idx]}"


def safe_int(value: Any, default: int | None = None) -> int | None:
    """Safely convert a value to int, returning default on failure or None."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return default
        return int(value)
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "n/a", "nan", "unknown"}:
        return default
    try:
        return int(float(text))
    except (ValueError, OverflowError):
        return default


def safe_float(value: Any, default: float | None = None) -> float | None:
    """Safely convert a value to float, returning default on failure or None."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        fval = float(value)
        if math.isnan(fval) or math.isinf(fval):
            return default
        return fval
    text = str(value).strip()
    if not text or text.lower() in {"none", "null", "n/a", "nan", "unknown"}:
        return default
    try:
        fval = float(text)
        if math.isnan(fval) or math.isinf(fval):
            return default
        return fval
    except ValueError:
        return default


class SingleInstanceLock:
    """Ensure only one instance of SSD-Monitor runs at a time.

    Uses a Windows named mutex on Windows, with a localhost TCP socket lock fallback.
    """

    ERROR_ALREADY_EXISTS = 183

    def __init__(self, name: str = "Global\\SSDMonitorSingleInstanceLock", port: int = 47291) -> None:
        self.name = name
        self.port = port
        self._mutex_handle: Any = None
        self._socket: socket.socket | None = None
        self._acquired = False

    @property
    def is_acquired(self) -> bool:
        """Return True if this instance currently holds the lock."""
        return self._acquired

    def acquire(self) -> bool:
        """Attempt to acquire the single-instance lock. Returns True if acquired."""
        if self._acquired:
            return True

        if sys.platform == "win32":
            try:
                kernel32 = ctypes.windll.kernel32
                handle = kernel32.CreateMutexW(None, False, self.name)
                last_error = kernel32.GetLastError()
                if handle:
                    if last_error == self.ERROR_ALREADY_EXISTS:
                        kernel32.CloseHandle(handle)
                        return False
                    self._mutex_handle = handle
                    self._acquired = True
                    return True
            except Exception:
                pass

        # Fallback: localhost TCP socket lock
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", self.port))
            sock.listen(1)
            self._socket = sock
            self._acquired = True
            return True
        except OSError:
            sock.close()
            return False

    def release(self) -> None:
        """Release the lock if held by this instance."""
        if self._mutex_handle is not None and sys.platform == "win32":
            try:
                ctypes.windll.kernel32.CloseHandle(self._mutex_handle)
            except Exception:
                pass
            self._mutex_handle = None

        if self._socket is not None:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None

        self._acquired = False

    def __enter__(self) -> SingleInstanceLock:
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()
