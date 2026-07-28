"""Workflow domain events for MB Nexus.

Typed DomainEvents published by the WorkflowEngine.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.events.domain import DomainEvent


@dataclass(frozen=True)
class WorkflowStarted(DomainEvent):
    """Published when a workflow instance starts."""

    event_type: str = field(default="workflow.started", init=False)
    workflow_instance_id: str = ""
    definition_id: str = ""
    intent_id: str = ""


@dataclass(frozen=True)
class WorkflowPaused(DomainEvent):
    """Published when a workflow is paused (e.g. awaiting approval)."""

    event_type: str = field(default="workflow.paused", init=False)
    workflow_instance_id: str = ""
    current_step: str = ""
    reason: str = ""


@dataclass(frozen=True)
class WorkflowResumed(DomainEvent):
    """Published when a paused/waiting workflow is resumed."""

    event_type: str = field(default="workflow.resumed", init=False)
    workflow_instance_id: str = ""
    current_step: str = ""


@dataclass(frozen=True)
class WorkflowCompleted(DomainEvent):
    """Published when all workflow steps complete successfully."""

    event_type: str = field(default="workflow.completed", init=False)
    workflow_instance_id: str = ""
    definition_id: str = ""
    total_steps: int = 0


@dataclass(frozen=True)
class WorkflowFailed(DomainEvent):
    """Published when a workflow step fails."""

    event_type: str = field(default="workflow.failed", init=False)
    workflow_instance_id: str = ""
    current_step: str = ""
    error: str = ""


@dataclass(frozen=True)
class WorkflowCancelled(DomainEvent):
    """Published when a workflow is cancelled."""

    event_type: str = field(default="workflow.cancelled", init=False)
    workflow_instance_id: str = ""
    reason: str = ""
