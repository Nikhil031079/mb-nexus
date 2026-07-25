"""Scheduler foundation for MB Nexus.

Provides job registration and scheduling infrastructure.
Does not implement business jobs; that belongs to modules.
"""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from app.core.exceptions import SchedulerError

logger = logging.getLogger(__name__)

JobFunc = Callable[[], Any]
AsyncJobFunc = Callable[[], Coroutine[Any, Any, None]]


class JobStatus(Enum):
    """Job execution status."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ScheduledJob:
    """A registered scheduled job."""

    name: str
    func: JobFunc | AsyncJobFunc
    interval_seconds: float
    is_async: bool = False
    enabled: bool = True
    last_run: datetime | None = None
    run_count: int = 0
    status: JobStatus = JobStatus.PENDING


class SchedulerManager:
    """Foundation scheduler for background jobs.

    Manages job registration and provides the interface for
    starting and stopping the scheduler loop. Does not implement
    specific business jobs; those are registered by modules.

    Example usage::

        scheduler = SchedulerManager()
        scheduler.register_job("cleanup", my_func, interval_seconds=3600)
        scheduler.start()
    """

    def __init__(self) -> None:
        self._jobs: dict[str, ScheduledJob] = {}
        self._running = False
        self._task: asyncio.Task[None] | None = None

    def register_job(
        self,
        name: str,
        func: JobFunc | AsyncJobFunc,
        interval_seconds: float = 60.0,
        enabled: bool = True,
    ) -> None:
        """Register a scheduled job.

        Args:
            name: Unique job name.
            func: Function to execute.
            interval_seconds: Seconds between executions.
            enabled: Whether the job starts enabled.

        Raises:
            SchedulerError: If a job with this name is already registered.
        """
        if name in self._jobs:
            raise SchedulerError(f"Job '{name}' is already registered")
        is_async = inspect.iscoroutinefunction(func)
        self._jobs[name] = ScheduledJob(
            name=name,
            func=func,
            interval_seconds=interval_seconds,
            is_async=is_async,
            enabled=enabled,
        )
        logger.debug("Registered job '%s' (interval: %.0fs, async: %s)", name, interval_seconds, is_async)

    def unregister_job(self, name: str) -> None:
        """Unregister a job by name.

        Args:
            name: The job name to remove.

        Raises:
            SchedulerError: If the job is not registered.
        """
        if name not in self._jobs:
            raise SchedulerError(f"Job '{name}' is not registered")
        del self._jobs[name]
        logger.debug("Unregistered job '%s'", name)

    def enable_job(self, name: str) -> None:
        """Enable a registered job."""
        if name not in self._jobs:
            raise SchedulerError(f"Job '{name}' is not registered")
        self._jobs[name].enabled = True

    def disable_job(self, name: str) -> None:
        """Disable a registered job."""
        if name not in self._jobs:
            raise SchedulerError(f"Job '{name}' is not registered")
        self._jobs[name].enabled = False

    def get_jobs(self) -> list[ScheduledJob]:
        """Get all registered jobs."""
        return list(self._jobs.values())

    def start(self) -> None:
        """Start the scheduler loop."""
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("Scheduler started with %d jobs", len(self._jobs))

    async def stop(self) -> None:
        """Stop the scheduler loop gracefully."""
        self._running = False
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        logger.info("Scheduler stopped")

    @property
    def is_running(self) -> bool:
        """Whether the scheduler is running."""
        return self._running

    async def _run_loop(self) -> None:
        """Main scheduler loop."""
        while self._running:
            now = datetime.now(UTC)
            for job in self._jobs.values():
                if not job.enabled:
                    continue
                if job.last_run is None or (now - job.last_run).total_seconds() >= job.interval_seconds:
                    await self._execute_job(job, now)
            await asyncio.sleep(1.0)

    async def _execute_job(self, job: ScheduledJob, now: datetime) -> None:
        """Execute a single job."""
        job.status = JobStatus.RUNNING
        try:
            if job.is_async:
                await job.func()
            else:
                job.func()
            job.status = JobStatus.COMPLETED
            job.last_run = now
            job.run_count += 1
            logger.debug("Job '%s' completed (run #%d)", job.name, job.run_count)
        except Exception:
            job.status = JobStatus.FAILED
            logger.exception("Job '%s' failed", job.name)
