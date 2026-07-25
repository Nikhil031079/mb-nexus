"""Worker Framework for MB Nexus.

Background worker engine with registration, lifecycle, and health monitoring.
No business workers are implemented here - that belongs to modules.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum

from app.core.events.bus import Event, EventBus
from app.core.exceptions import WorkerError

logger = logging.getLogger(__name__)


class WorkerStatus(Enum):
    """Worker operational status."""

    CREATED = "created"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


class Worker(ABC):
    """Base class for all background workers.

    Every worker must implement this interface.

    Example usage::

        class MyWorker(Worker):
            @property
            def name(self) -> str:
                return "my_worker"

            async def run(self) -> None:
                while self._running:
                    # do work
                    await asyncio.sleep(1)

            async def stop(self) -> None:
                self._running = False
    """

    def __init__(self) -> None:
        self._running = False

    @property
    @abstractmethod
    def name(self) -> str:
        """Worker name identifier."""

    @abstractmethod
    async def run(self) -> None:
        """Main worker loop. Called when the worker is started."""

    @abstractmethod
    async def stop(self) -> None:
        """Stop the worker. Should set _running = False."""


@dataclass
class WorkerEntry:
    """Internal tracking for a registered worker."""

    worker: Worker
    status: WorkerStatus = WorkerStatus.CREATED
    start_time: datetime | None = None
    stop_time: datetime | None = None
    error: str | None = None
    task: object = field(default=None, repr=False)


class WorkerManager:
    """Manages background worker registration and lifecycle.

    Example usage::

        manager = WorkerManager()
        manager.register(MyWorker())
        manager.start("my_worker")
        # ...
        manager.stop("my_worker")
    """

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self._workers: dict[str, WorkerEntry] = {}
        self._event_bus = event_bus

    def register(self, worker: Worker) -> None:
        """Register a worker.

        Args:
            worker: The worker instance to register.

        Raises:
            WorkerError: If a worker with this name is already registered.
        """
        name = worker.name
        if name in self._workers:
            raise WorkerError(f"Worker '{name}' is already registered")
        self._workers[name] = WorkerEntry(worker=worker)
        logger.info("Registered worker: %s", name)

    def unregister(self, name: str) -> None:
        """Unregister a worker.

        Raises:
            WorkerError: If the worker is not registered.
        """
        if name not in self._workers:
            raise WorkerError(f"Worker '{name}' is not registered")
        entry = self._workers[name]
        if entry.status == WorkerStatus.RUNNING:
            logger.warning("Unregistering running worker '%s' without stopping", name)
        del self._workers[name]
        logger.info("Unregistered worker: %s", name)

    async def start(self, name: str) -> None:
        """Start a worker.

        Raises:
            WorkerError: If the worker is not registered or already running.
        """
        if name not in self._workers:
            raise WorkerError(f"Worker '{name}' is not registered")
        entry = self._workers[name]
        if entry.status == WorkerStatus.RUNNING:
            raise WorkerError(f"Worker '{name}' is already running")

        entry.status = WorkerStatus.STARTING
        entry.start_time = datetime.now(UTC)
        entry.error = None
        logger.info("Starting worker: %s", name)

        import asyncio

        entry.task = asyncio.create_task(self._run_worker(name, entry))

        entry.status = WorkerStatus.RUNNING
        if self._event_bus:
            self._event_bus.publish(
                Event(
                    event_type="worker.started",
                    source="workers",
                    data={"worker": name},
                )
            )
        logger.info("Worker started: %s", name)

    async def stop(self, name: str) -> None:
        """Stop a worker gracefully.

        Raises:
            WorkerError: If the worker is not registered.
        """
        if name not in self._workers:
            raise WorkerError(f"Worker '{name}' is not registered")
        entry = self._workers[name]
        if entry.status not in (WorkerStatus.RUNNING, WorkerStatus.STARTING):
            return

        entry.status = WorkerStatus.STOPPING
        logger.info("Stopping worker: %s", name)

        try:
            await entry.worker.stop()
        except Exception as err:
            entry.error = str(err)
            entry.status = WorkerStatus.ERROR
            logger.exception("Error stopping worker: %s", name)
            return

        entry.stop_time = datetime.now(UTC)
        entry.status = WorkerStatus.STOPPED
        if self._event_bus:
            self._event_bus.publish(
                Event(
                    event_type="worker.stopped",
                    source="workers",
                    data={"worker": name},
                )
            )
        logger.info("Worker stopped: %s", name)

    async def stop_all(self) -> None:
        """Stop all running workers."""
        running = [
            name for name, entry in self._workers.items()
            if entry.status in (WorkerStatus.RUNNING, WorkerStatus.STARTING)
        ]
        for name in running:
            await self.stop(name)

    def get_status(self, name: str) -> WorkerStatus:
        """Get the status of a worker.

        Raises:
            WorkerError: If the worker is not registered.
        """
        if name not in self._workers:
            raise WorkerError(f"Worker '{name}' is not registered")
        return self._workers[name].status

    def list_workers(self) -> list[dict[str, object]]:
        """List all registered workers with their status."""
        result: list[dict[str, object]] = []
        for name, entry in self._workers.items():
            item: dict[str, object] = {
                "name": name,
                "status": entry.status.value,
            }
            if entry.start_time:
                item["start_time"] = entry.start_time.isoformat()
            if entry.error:
                item["error"] = entry.error
            result.append(item)
        return result

    async def _run_worker(self, name: str, entry: WorkerEntry) -> None:
        """Run a worker in a managed task."""
        try:
            entry.worker._running = True  # noqa: SLF001
            await entry.worker.run()
        except Exception as err:
            entry.status = WorkerStatus.ERROR
            entry.error = str(err)
            logger.exception("Worker '%s' failed", name)
            if self._event_bus:
                self._event_bus.publish(
                    Event(
                        event_type="worker.error",
                        source="workers",
                        data={"worker": name, "error": str(err)},
                    )
                )
        finally:
            entry.worker._running = False  # noqa: SLF001
