"""Workflow framework for MB Nexus.

Generic workflow engine for coordinating long-running business processes.
"""

from __future__ import annotations

from app.core.workflow.backend import InMemoryWorkflowBackend, WorkflowBackend
from app.core.workflow.context import WorkflowContext
from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.engine import WorkflowEngine
from app.core.workflow.events import (
    WorkflowCancelled,
    WorkflowCompleted,
    WorkflowFailed,
    WorkflowPaused,
    WorkflowResumed,
    WorkflowStarted,
)
from app.core.workflow.exceptions import (
    WorkflowAlreadyRunningError,
    WorkflowBackendError,
    WorkflowCancelledError,
    WorkflowDefinitionConflictError,
    WorkflowDefinitionNotFoundError,
    WorkflowError,
    WorkflowInstanceNotFoundError,
    WorkflowInvalidTransitionError,
    WorkflowStepError,
)
from app.core.workflow.instance import WorkflowInstance, WorkflowStatus
from app.core.workflow.registry import WorkflowRegistry
from app.core.workflow.repository import WorkflowRepository
from app.core.workflow.step import StepType, WorkflowStep

__all__ = [
    "InMemoryWorkflowBackend",
    "StepType",
    "WorkflowBackend",
    "WorkflowBackendError",
    "WorkflowCancelled",
    "WorkflowCancelledError",
    "WorkflowCompleted",
    "WorkflowContext",
    "WorkflowDefinition",
    "WorkflowDefinitionConflictError",
    "WorkflowDefinitionNotFoundError",
    "WorkflowEngine",
    "WorkflowError",
    "WorkflowFailed",
    "WorkflowInstance",
    "WorkflowInstanceNotFoundError",
    "WorkflowInvalidTransitionError",
    "WorkflowPaused",
    "WorkflowRegistry",
    "WorkflowRepository",
    "WorkflowResumed",
    "WorkflowStarted",
    "WorkflowStatus",
    "WorkflowStep",
    "WorkflowStepError",
    "WorkflowAlreadyRunningError",
]
