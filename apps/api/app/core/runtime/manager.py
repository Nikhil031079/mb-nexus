"""Runtime Manager for MB Nexus.

Manages application runtime lifecycle, status tracking, and diagnostics.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from enum import Enum

from app.core.events.bus import Event, EventBus
from app.core.exceptions import RuntimeOperationError

logger = logging.getLogger(__name__)


class RuntimeStatus(Enum):
    """Runtime operational status."""

    CREATED = "created"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class RuntimeManager:
    """Manages application runtime lifecycle.

    Provides startup duration tracking, runtime status, and diagnostics.
    Integrates with the event bus for lifecycle events.

    Example usage::

        runtime = RuntimeManager(event_bus)
        await runtime.start()
        # ... application runs ...
        await runtime.stop()
    """

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self._event_bus = event_bus
        self._status = RuntimeStatus.CREATED
        self._start_time: datetime | None = None
        self._stop_time: datetime | None = None
        self._error: str | None = None

    @property
    def status(self) -> RuntimeStatus:
        """Current runtime status."""
        return self._status

    @property
    def start_time(self) -> datetime | None:
        """When the runtime was started."""
        return self._start_time

    @property
    def uptime_seconds(self) -> float:
        """How long the runtime has been running in seconds."""
        if self._start_time is None:
            return 0.0
        if self._status == RuntimeStatus.RUNNING:
            return (datetime.now(UTC) - self._start_time).total_seconds()
        if self._stop_time is not None:
            return (self._stop_time - self._start_time).total_seconds()
        return 0.0

    async def start(self) -> None:
        """Start the runtime.

        Raises:
            MBRuntimeError: If the runtime is already running.
        """
        if self._status in (RuntimeStatus.RUNNING, RuntimeStatus.STARTING):
            raise RuntimeOperationError(
                f"Runtime is already {self._status.value}"
            )
        self._status = RuntimeStatus.STARTING
        self._error = None
        self._start_time = datetime.now(UTC)
        logger.info("Runtime starting...")

        self._status = RuntimeStatus.RUNNING
        if self._event_bus:
            self._event_bus.publish(
                Event(
                    event_type="runtime.started",
                    source="runtime",
                    data={"start_time": self._start_time.isoformat()},
                )
            )
        logger.info("Runtime started")

    async def stop(self) -> None:
        """Stop the runtime gracefully.

        Raises:
            MBRuntimeError: If the runtime is not running.
        """
        if self._status not in (RuntimeStatus.RUNNING, RuntimeStatus.STARTING):
            raise RuntimeOperationError(
                f"Cannot stop runtime in state {self._status.value}"
            )
        self._status = RuntimeStatus.STOPPING
        logger.info("Runtime stopping...")

        self._stop_time = datetime.now(UTC)
        self._status = RuntimeStatus.STOPPED
        if self._event_bus:
            self._event_bus.publish(
                Event(
                    event_type="runtime.stopped",
                    source="runtime",
                    data={
                        "stop_time": self._stop_time.isoformat(),
                        "uptime_seconds": self.uptime_seconds,
                    },
                )
            )
        logger.info("Runtime stopped (uptime: %.1fs)", self.uptime_seconds)

    def set_error(self, message: str) -> None:
        """Set the runtime to error state.

        Args:
            message: Error description.
        """
        self._status = RuntimeStatus.ERROR
        self._error = message
        logger.error("Runtime error: %s", message)

    def get_diagnostics(self) -> dict[str, object]:
        """Get runtime diagnostics.

        Returns:
            Dictionary with status, uptime, start/stop times, and error info.
        """
        result: dict[str, object] = {
            "status": self._status.value,
            "uptime_seconds": self.uptime_seconds,
            "start_time": self._start_time.isoformat() if self._start_time else None,
            "stop_time": self._stop_time.isoformat() if self._stop_time else None,
        }
        if self._error:
            result["error"] = self._error
        return result
