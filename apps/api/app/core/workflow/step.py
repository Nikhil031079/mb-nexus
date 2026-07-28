"""Workflow step types and configuration for MB Nexus.

Defines the building blocks of a workflow definition.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StepType(Enum):
    """Type of workflow step."""

    EXECUTION = "execution"
    APPROVAL = "approval"
    CONDITION = "condition"
    DELAY = "delay"
    SUBWORKFLOW = "subworkflow"


@dataclass(frozen=True)
class WorkflowStep:
    """A single step in a workflow definition.

    Attributes:
        id: Unique step identifier within the workflow.
        type: The type of step (EXECUTION, APPROVAL, CONDITION, DELAY, SUBWORKFLOW).
        name: Human-readable step name.
        configuration: Step-specific configuration dict.
        next_step: ID of the next step. None means this is the final step.
        timeout_seconds: Optional maximum time for this step. 0 = no timeout.
    """

    id: str = ""
    type: StepType = StepType.EXECUTION
    name: str = ""
    configuration: dict[str, Any] = field(default_factory=dict)
    next_step: str | None = None
    timeout_seconds: int = 0
