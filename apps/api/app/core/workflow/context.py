"""Workflow execution context for MB Nexus.

Immutable snapshot of data needed to execute a workflow step.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.workflow.definition import WorkflowDefinition
from app.core.workflow.instance import WorkflowInstance
from app.core.workflow.step import WorkflowStep


@dataclass(frozen=True)
class WorkflowContext:
    """Immutable context for workflow step execution.

    Carries the definition, instance, current step, and configuration.
    """

    definition: WorkflowDefinition = field(default_factory=lambda: WorkflowDefinition())
    instance: WorkflowInstance = field(default_factory=lambda: WorkflowInstance())
    current_step: WorkflowStep = field(default_factory=lambda: WorkflowStep())
    configuration: dict[str, Any] = field(default_factory=dict)
    evaluated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
