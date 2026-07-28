"""Workflow framework exceptions for MB Nexus."""

from __future__ import annotations


class WorkflowError(Exception):
    """Base exception for workflow framework errors."""


class WorkflowDefinitionNotFoundError(WorkflowError):
    """Requested workflow definition does not exist."""


class WorkflowDefinitionConflictError(WorkflowError):
    """A workflow definition with the same id is already registered."""


class WorkflowInstanceNotFoundError(WorkflowError):
    """Requested workflow instance does not exist."""


class WorkflowInvalidTransitionError(WorkflowError):
    """Invalid status transition for the workflow instance."""


class WorkflowStepError(WorkflowError):
    """A workflow step failed during execution."""


class WorkflowCancelledError(WorkflowError):
    """Operation rejected because the workflow is cancelled."""


class WorkflowAlreadyRunningError(WorkflowError):
    """Cannot start a workflow that is already running."""


class WorkflowBackendError(WorkflowError):
    """Workflow backend operation failed."""
