"""Structured logging configuration for MB Nexus.

Provides console and file logging with daily rotation,
correlation IDs, and structured output.
"""

from __future__ import annotations

import logging
import logging.handlers
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

CORRELATION_ID: ContextVar[str] = ContextVar("correlation_id", default="")


def get_correlation_id() -> str:
    """Get the current correlation ID."""
    cid = CORRELATION_ID.get()
    if not cid:
        cid = uuid.uuid4().hex[:12]
        CORRELATION_ID.set(cid)
    return cid


def set_correlation_id(correlation_id: str) -> None:
    """Set the current correlation ID."""
    CORRELATION_ID.set(correlation_id)


class CorrelationFilter(logging.Filter):
    """Adds correlation ID to all log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id()
        return True


class StructuredFormatter(logging.Formatter):
    """Structured log formatter with correlation IDs."""

    def __init__(self, include_correlation: bool = True) -> None:
        self._include_correlation = include_correlation
        fmt = "%(asctime)s | %(levelname)-8s | %(name)s"
        if include_correlation:
            fmt += " | %(correlation_id)s"
        fmt += " | %(message)s"
        super().__init__(fmt, datefmt="%Y-%m-%d %H:%M:%S")


def setup_logging(
    level: str = "info",
    log_dir: str | Path | None = None,
    console: bool = True,
    correlation_ids: bool = True,
) -> None:
    """Configure structured logging for the application.

    Args:
        level: Log level (debug, info, warning, error, critical).
        log_dir: Directory for file logs. None disables file logging.
        console: Whether to log to console.
        correlation_ids: Whether to include correlation IDs in logs.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    formatter = StructuredFormatter(include_correlation=correlation_ids)
    cor_filter = CorrelationFilter() if correlation_ids else None

    if console:
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        if cor_filter:
            console_handler.addFilter(cor_filter)
        root_logger.addHandler(console_handler)

    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        log_file = log_path / f"app-{today}.log"
        file_handler = logging.handlers.TimedRotatingFileHandler(
            filename=str(log_file),
            when="midnight",
            backupCount=30,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        if cor_filter:
            file_handler.addFilter(cor_filter)
        root_logger.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """Get a named logger.

    Args:
        name: Logger name, typically __name__.

    Returns:
        A configured logger instance.
    """
    return logging.getLogger(name)
