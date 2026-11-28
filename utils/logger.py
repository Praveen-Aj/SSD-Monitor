"""Rotating file logging setup with non-disableable essential error logging."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
from typing import Any

_ROOT_LOGGER_NAME = "ssd_monitor"
_ESSENTIAL_ERROR_HANDLER_NAME = "ssd_monitor_essential_error"
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(threadName)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class _MonitoringFilter(logging.Filter):
    """Allow records from core/monitoring loggers or marked with monitoring=True."""

    def filter(self, record: logging.LogRecord) -> bool:
        return (
            record.name.startswith(f"{_ROOT_LOGGER_NAME}.core")
            or record.name.startswith(f"{_ROOT_LOGGER_NAME}.monitor")
            or bool(getattr(record, "monitoring", False))
        )


def setup_logging(
    log_dir: str | Path = "logs",
    level: int | str = logging.INFO,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 5,
    console: bool = False,
) -> logging.Logger:
    """Configure rotating logs in application.log, monitoring.log, and error.log.

    Essential error logging to error.log is always enabled at ERROR level and
    cannot be disabled by passing a higher log level.
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    resolved_level = _parse_level(level)
    logger = logging.getLogger(_ROOT_LOGGER_NAME)
    # Keep root logger permissive enough that ERROR records always reach error.log.
    logger.setLevel(min(resolved_level, logging.ERROR))
    logger.propagate = False

    # Clear existing handlers to avoid duplicates on re-initialization.
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    app_handler = RotatingFileHandler(
        log_path / "application.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    app_handler.setLevel(resolved_level)
    app_handler.setFormatter(formatter)
    logger.addHandler(app_handler)

    mon_handler = RotatingFileHandler(
        log_path / "monitoring.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    mon_handler.setLevel(min(resolved_level, logging.INFO))
    mon_handler.setFormatter(formatter)
    mon_handler.addFilter(_MonitoringFilter())
    logger.addHandler(mon_handler)

    # Essential error handler: always ERROR, never disabled.
    err_handler = RotatingFileHandler(
        log_path / "error.log",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    err_handler.set_name(_ESSENTIAL_ERROR_HANDLER_NAME)
    err_handler.setLevel(logging.ERROR)
    err_handler.setFormatter(formatter)
    logger.addHandler(err_handler)

    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(resolved_level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a namespaced logger under ssd_monitor."""
    if not name:
        return logging.getLogger(_ROOT_LOGGER_NAME)
    if name.startswith(_ROOT_LOGGER_NAME):
        return logging.getLogger(name)
    return logging.getLogger(f"{_ROOT_LOGGER_NAME}.{name}")


def log_essential_error(message: str, *args: Any, exc_info: Any = None) -> None:
    """Log an essential error even if logging.disable() was called elsewhere."""
    logger = logging.getLogger(_ROOT_LOGGER_NAME)
    if logger.level > logging.ERROR:
        logger.setLevel(logging.ERROR)
    if logging.root.manager.disable >= logging.ERROR:
        logging.disable(logging.NOTSET)
    logger.error(message, *args, exc_info=exc_info)


def _parse_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    if isinstance(level, str):
        numeric = getattr(logging, level.strip().upper(), None)
        if isinstance(numeric, int):
            return numeric
    return logging.INFO
