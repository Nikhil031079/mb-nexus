"""Workflow backend interface for MB Nexus.

Abstracts the workflow execution backend. Ships with an in-memory
implementation. Temporal integration is deferred to a future sprint.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from app.core.workflow.instance import WorkflowInstance, WorkflowStatus

logger = logging.getLogger(__name__)


class WorkflowBackend(ABC):
    """Abstract base class for workflow backends.

    A backend manages the lifecycle of workflow instances:
    start, resume, pause, cancel, and status queries.
    """

    @abstractmethod
    async def start_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Start a new workflow instance."""

    @abstractmethod
    async def resume_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Resume a paused or waiting workflow instance."""

    @abstractmethod
    async def pause_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Pause a running workflow instance."""

    @abstractmethod
    async def cancel_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Cancel a workflow instance."""

    @abstractmethod
    def get_status(self, instance_id: str) -> WorkflowStatus | None:
        """Get the current status of a workflow instance."""


class InMemoryWorkflowBackend(WorkflowBackend):
    """In-memory workflow backend for development and testing.

    Stores workflow instance states in a dict. Suitable for
    single-process operation only.
    """

    def __init__(self) -> None:
        self._instances: dict[str, WorkflowInstance] = {}

    async def start_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Start a workflow — transitions CREATED → RUNNING."""
        instance.status = WorkflowStatus.RUNNING
        instance.started_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
        self._instances[instance.id] = instance
        logger.debug("Backend started workflow '%s'", instance.id)
        return instance

    async def resume_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Resume a paused/waiting workflow — transitions to RUNNING."""
        instance.status = WorkflowStatus.RUNNING
        self._instances[instance.id] = instance
        logger.debug("Backend resumed workflow '%s'", instance.id)
        return instance

    async def pause_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Pause a running workflow — transitions to WAITING."""
        instance.status = WorkflowStatus.WAITING
        self._instances[instance.id] = instance
        logger.debug("Backend paused workflow '%s'", instance.id)
        return instance

    async def cancel_workflow(self, instance: WorkflowInstance) -> WorkflowInstance:
        """Cancel a workflow — transitions to CANCELLED."""
        instance.status = WorkflowStatus.CANCELLED
        instance.completed_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
        self._instances[instance.id] = instance
        logger.debug("Backend cancelled workflow '%s'", instance.id)
        return instance

    def get_status(self, instance_id: str) -> WorkflowStatus | None:
        """Get the status of a workflow instance."""
        inst = self._instances.get(instance_id)
        return inst.status if inst else None

    def get_instance(self, instance_id: str) -> WorkflowInstance | None:
        """Get a stored workflow instance."""
        return self._instances.get(instance_id)

    def count(self) -> int:
        """Number of tracked instances."""
        return len(self._instances)

    def clear(self) -> None:
        """Remove all tracked instances."""
        self._instances.clear()
