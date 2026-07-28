"""Workflow instance model for MB Nexus.

Represents a running workflow — mutable state tracked across steps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


class WorkflowStatus(Enum):
    """Status of a workflow instance."""

    CREATED = "created"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class WorkflowInstance:
    """Represents a running workflow instance.

    Mutable fields: status, current_step, started_at, completed_at,
    metadata, step_results, error.

    Immutable fields: id, definition_id, intent_id, created_by.
    """

    id: str = ""
    definition_id: str = ""
    intent_id: str = ""
    status: WorkflowStatus = WorkflowStatus.CREATED
    current_step: str = ""
    created_by: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    started_at: datetime | None = None
    completed_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    step_results: list[dict[str, Any]] = field(default_factory=list)
    error: str = ""

    @property
    def is_created(self) -> bool:
        return self.status == WorkflowStatus.CREATED

    @property
    def is_running(self) -> bool:
        return self.status == WorkflowStatus.RUNNING

    @property
    def is_waiting(self) -> bool:
        return self.status == WorkflowStatus.WAITING

    @property
    def is_completed(self) -> bool:
        return self.status == WorkflowStatus.COMPLETED

    @property
    def is_failed(self) -> bool:
        return self.status == WorkflowStatus.FAILED

    @property
    def is_cancelled(self) -> bool:
        return self.status == WorkflowStatus.CANCELLED

    @property
    def is_terminal(self) -> bool:
        """True if the instance is in a final state."""
        return self.status in (
            WorkflowStatus.COMPLETED,
            WorkflowStatus.FAILED,
            WorkflowStatus.CANCELLED,
        )

    @property
    def is_active(self) -> bool:
        """True if the instance can still be progressed."""
        return self.status in (
            WorkflowStatus.CREATED,
            WorkflowStatus.RUNNING,
            WorkflowStatus.WAITING,
        )
